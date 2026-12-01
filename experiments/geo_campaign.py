#!/usr/bin/env python3
"""다지역 배치 실험의 측정 명령을 만든다. 기존 실행기를 그대로 부른다.

사용자 위치 하나, 구현체 하나, 구성 하나가 명령 하나다. 명령은 run.py나
run_sign.py handshake를 부른다. 측정 조건은 placement.py의 계산 모델에서
나온다. 조건마다 계산 예측값을 predictions.csv에 적는다.

구성과 실행기는 다음과 같다.

  plain       일반 서버. run.py. client 왕복을 L + d(i,K)로 준다.
  near        근처 서버 + 키 서버 한 대. run_sign.py, plain-ed25519와 plain-rsa.
  split       쪼갬. run_sign.py, frost(미리 계산)와 rsa. signer 9대.
  replicated  일반 서버를 k곳에 복사. run.py. client 왕복을 L + min d(i,k)로 준다.

실험마다 기본 구성이 있다.

  E1  plain, near, split(t=3), replicated(k=3)
  E2  plain, split(t=2~5), replicated(k=2,3). E1과 같은 방법에 t와 복사 곳 수를 바꾼다.
      signer를 둔 지역 수 n도 바꾼다(--signer-counts, 기본값 3,5,7,9). n이 9보다 작으면 placement.py가
      고른 지역(크기 n인 부분집합 중 평균이 가장 작은 것)에만 signer를 두고, t는 --subset-ts(기본값 2,3)만 쓴다.
  E3  split의 frost만. 링크 손실 --losses, 여유 signer 0대(fastest)와 1대(hedge t+1)
  E4  plain, split. 동시 연결 --concs
  E5  near, split. 측정 도중 signer를 멈춘다. 쪼갬은 사용자에게 가장 가까운 signer를,
      근처 서버 + 키 서버는 키 서버를 멈춘다. --stop-at초 뒤, --rate로 연결을 시작한다.
      정책은 fastest와 여유 signer를 쓰는 정책(frost는 hedge t+1, rsa는 first)이다.

--runner로 실행기를 고른다.

  docker  run.py와 run_sign.py handshake. CPU 옵션의 기본값은 코어 8개 장비에 맞춘다.
  local   run_local.py inject와 run_local.py sign handshake. Docker가 필요 없다.
          CPU 옵션은 사용자가 준 것만 명령에 넣고, 나머지는 실행기의 기본값에 맡긴다.
          일반 서버(plain, replicated)는 인증서 종류별로(--cert-kinds) 따로 측정한다. 구현체가 받는
          종류만 만든다(CERT_SUPPORT).
          docker의 run.py는 P-256 인증서만 만들므로 서명 방식이 p256이다.

방해(남의 CPU 사용)가 있으면 방해받은 결과를 disturbed<시도>/로 옮기고 다시 측정한다. 기준은 geo_quiet.py에 있고
이 도구는 바꾸지 않는다. 다음 옵션은 기다림과 재측정의 상한이다.

  --max-wait S         조건을 시작하기 전에 한가해지기를 기다리는 시간의 상한(초). 기본값 6시간.
  --max-attempts N     조건마다 시도 횟수의 상한. 기본값 6. 재측정은 N - 1번이다.
  --accept-disturbed   마지막 시도도 방해받았으면 그 결과를 지우지 않고 제자리에 둔다. 조건 폴더에
                       DISTURBED.json(남의 CPU 사용의 크기)을 적어 표시한다. 없으면 실패로 센다.
                       sign-tuning 브랜치의 tuning_campaign.py와 같은 이름과 자리(작업 폴더)다.

--dry-run이면 실행하지 않고 명령만 출력한다. predictions.csv와 commands.sh는 쓴다.
결과 폴더 구조는 OUT/<실험>/<구성>/<구현체>/<사용자 위치>/(run<r>/)이고, 그 안에
실행기가 조건마다 폴더를 만든다.
"""

import argparse
import csv
import gzip
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

EXPERIMENTS = Path(__file__).resolve().parent
REPO = EXPERIMENTS.parent
sys.path.insert(0, str(EXPERIMENTS))
sys.path.insert(0, str(REPO / "analysis"))

import geo_quiet  # noqa: E402
import placement  # noqa: E402
from run_sign import cell_name, parse_config  # noqa: E402

DEFAULT_CSV = REPO / "data" / "geo" / "rtt_azure.csv"
# 기본 결과 폴더는 저장소 밖이다. 환경 변수 QTH_GEO_OUT으로 바꿀 수 있다.
SERVER_OUT = Path("/mnt/data8tb/jypark/qth/results/geo")


def default_out() -> Path:
    """QTH_GEO_OUT, 없으면 이 서버의 결과 폴더(있을 때), 없으면 저장소 옆 폴더. 저장소 안은 쓰지 않는다."""
    if os.environ.get("QTH_GEO_OUT"):
        return Path(os.environ["QTH_GEO_OUT"])
    return SERVER_OUT if SERVER_OUT.is_dir() else REPO.parent / "qth-geo-results"


DEFAULT_OUT = default_out()
IMPLS = "quic-go,quiche,s2n-quic,aioquic"
SIGNERS = 9
# 서명 방식 이름은 결과 표에 그대로 나온다. run.py의 일반 서버는 P-256 인증서만 쓴다.
PLAIN_SCHEME = "p256"
DOCKER_CPU_DEFAULTS = dict(server_cpus="4,5", client_cpus="6,7", signer_cpu_list="0,1,2,3", signer_cpus=1)

# 실험별 기본값. 명령줄에서 바꿀 수 있다.
EXPERIMENTS = {
    "E1": dict(configs="plain,near,split,replicated", ts="3", replicas="3", locations="all", n=200, repeats=1,
               losses="0", spares="0", concs="1", rate=0, stop_at=15),
    "E2": dict(configs="plain,split,replicated", ts="2,3,4,5", replicas="2,3", locations="all", n=200, repeats=1,
               losses="0", spares="0", concs="1", rate=0, stop_at=15, signer_counts="3,5,7,9"),
    "E3": dict(configs="split", ts="3", replicas="3", locations="Southeast Asia,Germany West Central", n=1000,
               repeats=5, losses="0,1,2", spares="0,1", concs="1", rate=0, stop_at=15),
    "E4": dict(configs="plain,split", ts="3", replicas="3", locations="Southeast Asia,Germany West Central", n=200,
               repeats=1, losses="0", spares="0", concs="1,10,100", rate=0, stop_at=15),
    # 이전 단계의 signer 사건 실험과 같이 초당 20개, 15초에 멈춘다. 연결 800개면 40초 걸린다.
    "E5": dict(configs="near,split", ts="3", replicas="3", locations="Southeast Asia,Germany West Central", n=800,
               repeats=1, losses="0", spares="0,1", concs="1", rate=20, stop_at=15),
}


@dataclass
class Job:
    """실행기를 한 번 부르는 명령과, 그 명령이 만드는 조건마다의 예측값."""
    exp: str
    config: str
    impl: str
    location: str
    directory: Path
    argv: list[str]
    rows: list[dict] = field(default_factory=list)
    note: str = ""


def slug(name: str) -> str:
    return name.lower().replace(" ", "-")


def g(value: float) -> str:
    """실행기에 넘기는 숫자. 92.0은 92로 쓴다."""
    return f"{value:g}"


def plain_cell(impl: str, rtt: float, conc: int) -> str:
    """run.py가 만드는 조건 폴더 이름. loss와 delay는 0이다."""
    return f"{impl}_rtt{rtt:g}_loss0_d0_c{conc}"


def expand_cpus(cpu_list: str, count: int) -> str:
    """signer가 CPU 목록보다 많으면 목록을 되풀이해 CPU를 나눠 쓰게 한다.

    run_sign.py는 signer i에게 목록의 i번째 항목을 준다. 같은 번호가 여러 번
    나와도 받아들인다. 그래서 8코어 장비에서도 signer 9대가 뜬다.
    """
    cpus = [c for c in cpu_list.split(",") if c]
    if not cpus:
        raise ValueError("signer CPU 목록이 비어 있다")
    return ",".join(cpus[i % len(cpus)] for i in range(count))


def pick_locations(model: placement.Model, spec: str) -> list[int]:
    if spec == "all":
        return list(range(model.n))
    return [model.index(v.strip()) for v in spec.split(",") if v.strip()]


def runner(args) -> str:
    return getattr(args, "runner", "docker")


def plain_command(args) -> list[str]:
    if runner(args) == "local":
        return [args.python, "experiments/run_local.py", "inject"]
    return [args.python, "experiments/run.py"]


def sign_command(args) -> list[str]:
    if runner(args) == "local":
        return [args.python, "experiments/run_local.py", "sign", "handshake"]
    return [args.python, "experiments/run_sign.py", "handshake"]


def cpu_flags(args, signers: int = 0) -> list[str]:
    """CPU 옵션. docker는 항상 넣고, local은 사용자가 준 것만 넣는다.

    signers가 0이 아니면 signer 옵션도 넣는다. signer 목록이 signer 수보다 짧으면 되풀이한다."""
    flags = []
    if args.server_cpus:
        flags += ["--server-cpus", args.server_cpus]
    if args.client_cpus:
        flags += ["--client-cpus", args.client_cpus]
    if signers:
        if args.signer_cpu_list:
            flags += ["--signer-cpu-list", expand_cpus(args.signer_cpu_list, signers * (args.signer_cpus or 1))]
        if args.signer_cpus:
            flags += ["--signer-cpus", str(args.signer_cpus)]
    return flags


# 키를 가진 서버가 쓸 수 있는 인증서 종류. 서버 코드의 제약이다(docs/local-environment.md 8절).
CERT_SUPPORT = {
    "quic-go": ["p256", "ed25519", "rsa"],
    "s2n-quic": ["p256", "rsa"],
    "aioquic": ["p256"],
    "quiche": ["p256"],
}


def cert_kinds(args, impl: str) -> list[str | None]:
    """일반 서버의 인증서 종류. docker는 P-256 하나(None)다. local은 --cert-kinds 가운데
    구현체가 받는 종류만 쓴다. 안 되는 조합은 만들지 않는다."""
    if runner(args) == "docker":
        return [None]
    wanted = [k for k in args.cert_kinds.split(",") if k]
    return [k for k in CERT_SUPPORT.get(impl, ["p256"]) if k in wanted]


def plain_job(args, model, exp, config, impl, i, rtt, concs, rep, directory, times, key_places, k, kind=None):
    """일반 서버를 띄운다. rtt는 client와 서버 사이 왕복이다. kind는 local의 인증서 종류다."""
    certs = args.out / "certs" / (kind or "")
    argv = [*plain_command(args), "--out", str(directory), "--servers", impl, "--delays", "0",
            "--rtts", g(rtt), "--n", str(args.n), "--client", args.client, "--certs", str(certs)]
    if kind:
        argv += ["--cert-kind", kind]
    argv += cpu_flags(args)
    if concs != [1]:
        argv += ["--concs", ",".join(str(c) for c in concs)]
    job = Job(exp, config, impl, model.names[i], directory, argv)
    for conc in concs:
        job.rows.append(dict(
            exp=exp, cell=str((directory / plain_cell(impl, rtt, conc)).relative_to(args.out / exp)), config=config,
            impl=impl, location=model.names[i], scheme=kind or PLAIN_SCHEME, t="", k=k, key_places=key_places,
            policy="", loss_pct=0, conc=conc, rep=rep, client_rtt_ms=rtt, signer_rtts_ms="", predicted_ms=times[i],
        ))
    return job


def policy_applies(policy: str, scheme: str) -> bool:
    """run_sign.py와 같은 규칙. hedge는 frost에만, first는 rsa에만 쓴다."""
    return not (policy.startswith("hedge") and scheme != "frost" or policy.startswith("first") and scheme != "rsa")


def signer_job(args, model, exp, config, impl, i, configs, policies, rtt_spec, losses, conc, rep, directory,
               predicted, key_places, t, n_signers, stop=None):
    """run_sign.py handshake. configs는 (표시 이름, 설정 문자열) 목록이다.

    stop은 E5에서 쓰는 (멈출 signer 번호, 멈춘 뒤 예측값)이다. 예측값이 None이면 연결이 실패해야 한다."""
    n = effective_n(args, conc)
    argv = [
        *sign_command(args), "--out", str(directory),
        "--server", impl, "--client", args.client, "--n", str(n),
        "--configs", ",".join(token for _, token in configs),
        "--policies", ",".join(policies), "--transports", "quic4",
        "--rtts", rtt_spec, "--client-rtt", g(model.l),
        "--keys", str(args.out / "keys"), *cpu_flags(args, n_signers),
    ]
    if losses != [0.0]:
        argv += ["--losses", ",".join(g(v) for v in losses)]
    if conc != 1:
        argv += ["--conc", str(conc)]
    if args.rate_used:
        argv += ["--rate", g(args.rate_used)]
    if stop:
        argv += ["--events", f"{g(args.stop_at_used)}:stop:{stop[0]}"]
    job = Job(exp, config, impl, model.names[i], directory, argv)
    for scheme, token in configs:
        parsed = parse_config(token)
        for policy in policies:
            if not policy_applies(policy, parsed["scheme"]):
                continue
            for loss in losses:
                name = cell_name(parsed, policy, "quic4", rtt_spec, loss)
                row = dict(
                    exp=exp, cell=str((directory / name).relative_to(args.out / exp)), config=config, impl=impl,
                    location=model.names[i], scheme=scheme, t=t, n=n_signers if config == "split" else "", k="",
                    key_places=key_places, policy=policy,
                    loss_pct=loss, conc=conc, rep=rep, client_rtt_ms=model.l, signer_rtts_ms=rtt_spec,
                    predicted_ms=predicted,
                )
                if stop:
                    after = stop[1] if policy != "fastest" else None
                    row.update(stop_at_s=args.stop_at_used, stopped=stop[0],
                               predicted_after_ms="" if after is None else f"{after:.3f}",
                               expect_after="성공" if after is not None else "실패")
                job.rows.append(row)
    return job


def effective_n(args, conc: int) -> int:
    """동시 연결이 많으면 파도가 몇 번은 돌도록 횟수를 늘린다(이전 단계의 10과 100 조건과 같다)."""
    return args.n if conc == 1 else max(args.n, min(50 * conc, 2000))


def build_plan(args) -> list[Job]:
    model = placement.Model(*placement.load_rtt(args.rtt_csv), l_ms=args.l, same_ms=args.same)
    defaults = EXPERIMENTS[args.experiment]
    pick = lambda name: getattr(args, name) if getattr(args, name) is not None else defaults[name]  # noqa: E731
    if runner(args) == "docker":
        for name, value in DOCKER_CPU_DEFAULTS.items():
            if getattr(args, name) is None:
                setattr(args, name, value)
    configs = pick("configs").split(",")
    ts = [int(v) for v in pick("ts").split(",")]
    replicas = [int(v) for v in pick("replicas").split(",")]
    locations = pick_locations(model, pick("locations"))
    losses = [float(v) for v in pick("losses").split(",")]
    spares = [int(v) for v in pick("spares").split(",")]
    concs = [int(v) for v in pick("concs").split(",")]
    args.n = pick("n")
    args.rate_used = pick("rate")
    args.stop_at_used = pick("stop_at")
    repeats = pick("repeats")
    signer_counts = [int(v) for v in (args.signer_counts or defaults.get("signer_counts", str(SIGNERS))).split(",")]
    subset_ts = [int(v) for v in args.subset_ts.split(",")]
    key = model.best_key() if args.key is None else model.index(args.key)
    exp = args.experiment
    impls = args.impls.split(",")
    jobs: list[Job] = []

    for config in configs:
        if config not in ("plain", "near", "split", "replicated"):
            raise ValueError(f"알 수 없는 구성: {config}")
    for config in configs:
        # 구성마다 변하는 값: split은 t, replicated는 복사 곳 수.
        if config == "split":
            # n = SIGNERS는 모든 t에, 그보다 작은 n은 subset_ts의 t에만 쓴다(t <= n일 때).
            variants = [(t, n) for n in signer_counts for t in ts if t <= n and (n == SIGNERS or t in subset_ts)]
        else:
            variants = replicas if config == "replicated" else [None]
        # local의 일반 서버는 구현체가 받는 인증서 종류마다 따로 측정한다.
        for variant in variants:
            for impl in impls:
                kinds = cert_kinds(args, impl) if config in ("plain", "replicated") else [None]
                for kind in kinds:
                    for i in locations:
                        for rep in range(1, repeats + 1):
                            label = {"plain": "plain", "near": "near",
                                     "split": f"split_t{variant[0]}" + (f"_n{variant[1]}" if variant[1] != SIGNERS else "")
                                     if config == "split" else "",
                                     "replicated": f"replicated_k{variant}"}[config]
                            if kind:
                                label += f"_{kind}"
                            directory = args.out / exp / label / impl / slug(model.names[i])
                            if repeats > 1:
                                directory = directory / f"run{rep}"
                            if config == "plain":
                                times = model.plain(key)
                                jobs.append(plain_job(args, model, exp, config, impl, i, times[i], concs, rep,
                                                      directory, times, model.names[key], "", kind))
                            elif config == "replicated":
                                keys = model.best_replicas(variant)
                                times = model.replicate(keys)
                                jobs.append(plain_job(args, model, exp, config, impl, i, times[i], concs, rep,
                                                      directory, times, "+".join(model.names[k] for k in keys), variant,
                                                      kind))
                            elif config == "near":
                                d = model.distance(i, key)
                                # E5는 키 서버(signer 1)를 멈춘다. 멈춘 뒤에는 연결이 실패해야 한다.
                                stop = (1, None) if exp == "E5" else None
                                for conc in concs:
                                    dirc = directory / f"conc{conc}" if len(concs) > 1 else directory
                                    jobs.append(signer_job(
                                        args, model, exp, config, impl, i,
                                        [("plain-ed25519", "plain-ed25519:1:1"), ("plain-rsa", "plain-rsa:1:1")],
                                        ["fastest"], g(d), [0.0], conc, rep, dirc, model.near(key)[i],
                                        model.names[key], "", 1, stop,
                                    ))
                            else:
                                t, n_sig = variant
                                regions = tuple(range(SIGNERS)) if n_sig == SIGNERS else model.best_subset(n_sig, t)
                                rtt_spec = "/".join(g(model.distance(i, j)) for j in regions)
                                predicted = model.split_subset(t, regions)[i]
                                # 여유 signer 수마다 정책이 다르다. 0대는 fastest, s대는 frost hedge(t+s), rsa first.
                                policies = ["fastest" if s == 0 else f"hedge{t + s}" for s in spares]
                                tokens = [("frost-pre", f"frost:{t}:{n_sig}:pre")]
                                if exp == "E5":
                                    tokens.append(("rsa", f"rsa:{t}:{n_sig}"))
                                    if any(s for s in spares):
                                        policies.append("first")
                                elif exp != "E3":
                                    if spares == [0]:
                                        tokens.append(("rsa", f"rsa:{t}:{n_sig}"))
                                        policies = ["fastest"]
                                    # 여유 signer를 준 E1은 frost만 잰다. threshold RSA의 여유 정책(first)은 E5에서만 쓴다.
                                if args.schemes:
                                    wanted = args.schemes.split(",")
                                    tokens = [tk for tk in tokens if tk[1].split(":")[0] in wanted]
                                stop = None
                                if exp == "E5":
                                    # 사용자에게 가장 가까운 signer를 멈춘다. 멈춘 뒤 t번째로 가까운 곳을 예측한다.
                                    near_k = min(range(len(regions)), key=lambda k: (model.distance(i, regions[k]), k))
                                    left = tuple(r for k, r in enumerate(regions) if k != near_k)
                                    stop = (near_k + 1, model.split_subset(t, left)[i])
                                places = f"{n_sig}곳" if n_sig == SIGNERS else f"{n_sig}곳: " + "+".join(model.names[r] for r in regions)
                                for conc in concs:
                                    dirc = directory / f"conc{conc}" if len(concs) > 1 else directory
                                    jobs.append(signer_job(
                                        args, model, exp, config, impl, i, tokens, policies, rtt_spec, losses, conc,
                                        rep, dirc, predicted, places, t, n_sig, stop,
                                    ))
    # plain과 replicated는 conc 목록을 한 명령에 담으므로, concs가 여러 개여도 명령은 하나다.
    return jobs


FIELDS = ["exp", "cell", "config", "impl", "location", "scheme", "t", "n", "k", "key_places", "policy", "loss_pct", "conc",
          "rep", "client_rtt_ms", "signer_rtts_ms", "predicted_ms", "stop_at_s", "stopped", "predicted_after_ms",
          "expect_after"]


def write_files(args, jobs: list[Job]) -> tuple[Path, Path]:
    """predictions.csv와 commands.sh를 쓴다. 같은 폴더에 구현체나 위치를 나눠 여러 번 돌리므로
    predictions.csv는 이미 있는 조건을 지우지 않고 합친다(조건 폴더 경로 cell이 열쇠다)."""
    folder = args.out / args.experiment
    folder.mkdir(parents=True, exist_ok=True)
    predictions = folder / "predictions.csv"
    merged: dict[str, dict] = {}
    if predictions.exists():
        with predictions.open(newline="") as f:
            merged = {row["cell"]: row for row in csv.DictReader(f)}
    for job in jobs:
        for row in job.rows:
            merged[row["cell"]] = {**row, "predicted_ms": f"{row['predicted_ms']:.3f}"}
    with predictions.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(merged.values())
    commands = folder / "commands.sh"
    lines = ["#!/usr/bin/env bash", "# geo_campaign.py가 만든 명령이다. 저장소 루트에서 실행한다.", "set -u"]
    for job in jobs:
        lines.append(f"# {job.config} {job.impl} {job.location}")
        lines.append(shlex.join(job.argv))
    commands.write_text("\n".join(lines) + "\n")
    return predictions, commands


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("experiment", choices=sorted(EXPERIMENTS), help="실험 번호")
    parser.add_argument("--rtt-csv", type=Path, default=DEFAULT_CSV, help="지역 간 왕복 시간 CSV")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="결과를 둘 폴더. 기본값은 저장소 밖이다")
    parser.add_argument("--locations", help="사용자 위치 목록(이름이나 번호, 쉼표로 구분) 또는 all")
    parser.add_argument("--impls", default=IMPLS, help="구현체 목록")
    parser.add_argument("--configs", help="plain, near, split, replicated 중에서 쉼표로 구분")
    parser.add_argument("--ts", help="쪼갬의 t 목록")
    parser.add_argument("--signer-counts", dest="signer_counts",
                        help="signer를 둔 지역 수 목록(예: 3,5,7,9). E2의 기본값은 3,5,7,9, 나머지는 9")
    parser.add_argument("--subset-ts", dest="subset_ts", default="2,3", help="n이 9보다 작을 때 쓰는 t 목록")
    parser.add_argument("--replicas", help="일반 서버를 복사할 곳 수 목록(대륙마다 하나씩)")
    parser.add_argument("--key", help="키 위치. 없으면 평균이 가장 작은 곳")
    parser.add_argument("--n", type=int, help="조건마다 측정할 연결 수")
    parser.add_argument("--repeats", type=int, help="같은 조건을 되풀이하는 횟수. 되풀이마다 폴더가 나뉜다")
    parser.add_argument("--losses", help="signer 링크 손실(%%) 목록")
    parser.add_argument("--spares", help="여유 signer 수 목록. 0은 fastest, s는 hedge(t+s)")
    parser.add_argument("--concs", help="동시 연결 수 목록")
    parser.add_argument("--l", type=float, default=placement.DEFAULT_L, help="사용자에서 가장 가까운 지역까지의 왕복(ms)")
    parser.add_argument("--same", type=float, default=placement.DEFAULT_SAME, help="같은 지역 signer까지의 왕복(ms)")
    parser.add_argument("--client", default="quic-go", help="client 구현체(run.py의 --client)")
    parser.add_argument("--runner", choices=["docker", "local"], default="docker",
                        help="docker는 run.py와 run_sign.py, local은 run_local.py")
    parser.add_argument("--cert-kinds", default="p256,ed25519,rsa",
                        help="local에서 일반 서버를 측정할 인증서 종류 목록. 구현체가 받는 종류만 쓴다. "
                             "quic-go는 p256·ed25519·rsa, s2n-quic은 p256·rsa, aioquic과 quiche는 p256이다. "
                             "docker는 P-256 하나다")
    parser.add_argument("--rate", type=float, help="초당 시작하는 연결 수. E5의 기본값은 20이다")
    parser.add_argument("--stop-at", type=float, dest="stop_at", help="E5에서 signer를 멈추는 시각(측정 시작 뒤 초). 기본값 15")
    parser.add_argument("--server-cpus", help="서버(coordinator)에 줄 CPU. docker 기본값 4,5. local은 주지 않으면 실행기에 맡긴다")
    parser.add_argument("--client-cpus", help="client에 줄 CPU. docker 기본값 6,7. 동시 연결이 많으면 늘린다")
    parser.add_argument("--signer-cpu-list",
                        help="signer에 줄 CPU 목록. signer보다 짧으면 되풀이해 CPU를 나눠 쓴다. docker 기본값 0,1,2,3")
    parser.add_argument("--signer-cpus", type=int, help="signer 한 대가 쓰는 CPU 수. docker 기본값 1")
    parser.add_argument("--python", default="python3", help="실행기를 부를 인터프리터")
    parser.add_argument("--dry-run", action="store_true", help="실행하지 않고 명령만 출력한다")
    parser.add_argument("--no-quiet", action="store_true",
                        help="한가한지 기다리지 않고 방해도 세지 않는다. 시험용이다")
    parser.add_argument("--sg-docker", action="store_true",
                        help="명령을 `sg docker -c`로 감싸 돌린다. docker 그룹이 현재 셸에 반영되지 않았을 때 쓴다")
    parser.add_argument("--schemes", help="쪼갬에서 잴 서명 방식(frost, rsa 중 쉼표로 구분). 없으면 실험의 기본값")
    parser.add_argument("--keep-qlog", action="store_true", help="qlog를 지우지 않는다")
    parser.add_argument("--max-wait", type=float, default=MAX_WAIT_S, dest="max_wait",
                        help="조건을 시작하기 전에 한가해지기를 기다리는 시간의 상한(초). 기본값 6시간")
    parser.add_argument("--max-attempts", type=int, default=MAX_ATTEMPTS, dest="max_attempts",
                        help="조건마다 시도 횟수의 상한. 재측정은 이 값에서 1을 뺀 횟수다. 기본값 6")
    parser.add_argument("--accept-disturbed", action="store_true", dest="accept_disturbed",
                        help="마지막 시도도 방해받았으면 그 결과를 제자리에 두고 작업 폴더에 DISTURBED.json으로 표시한다")
    args = parser.parse_args()
    args.out = args.out.resolve()

    jobs = build_plan(args)
    predictions, commands = write_files(args, jobs)
    for job in jobs:
        print(f"# {job.exp} {job.config} {job.impl} {job.location}")
        print(shlex.join(job.argv))
    cells = sum(len(job.rows) for job in jobs)
    print(f"# 명령 {len(jobs)}개, 조건 {cells}개. 예측값: {predictions}, 명령 모음: {commands}", file=sys.stderr)
    if args.dry_run:
        return

    failed = run_all(args, jobs)
    for job in failed:
        print(f"실패: {job.config} {job.impl} {job.location}", file=sys.stderr)
    sys.exit(1 if failed else 0)


MAX_ATTEMPTS = 6
MAX_WAIT_S = 6 * 3600
# 재측정 상한에 닿고도 방해받은 작업에 붙이는 표시 파일. tuning_campaign.py와 같은 이름이다.
DISTURBED_MARK = "DISTURBED.json"


def job_done(args, job: Job) -> bool:
    """이 명령이 만들 조건이 모두 끝났는지(meta.json이 있는지)."""
    return all((args.out / job.exp / row["cell"] / "meta.json").exists() for row in job.rows)


def cell_dirs(job: Job) -> list[Path]:
    """명령이 만든 조건 폴더. 방해받아 옮긴 폴더(disturbed*)는 뺀다."""
    if not job.directory.is_dir():
        return []
    return sorted(d for d in job.directory.iterdir() if (d / "meta.json").exists())


def shrink(cell: Path, keep_qlog: bool) -> None:
    """큰 파일을 줄인다. qlog는 연결마다 파일이 하나씩 생기고 분석에 쓰지 않으므로 지운다.
    연결 기록과 서명 기록은 gzip으로 압축한다(analyze.py의 read_lines가 .gz를 읽는다)."""
    if not keep_qlog:
        for name in ("qlog", "signer-qlog"):
            shutil.rmtree(cell / name, ignore_errors=True)
    for name in ("client.jsonl", "server-trace.jsonl", "sign.jsonl"):
        path = cell / name
        if path.exists():
            with path.open("rb") as src, gzip.open(str(path) + ".gz", "wb") as dst:
                shutil.copyfileobj(src, dst)
            path.unlink()


def run_job(args, job: Job, log_path: Path) -> bool:
    """명령 하나를 돌린다. local에서는 한가한 때까지 기다리고, 방해받았으면 결과를 따로 두고 다시 돌린다.

    돌려놓은 횟수와 방해받은 횟수를 log_path(jsonl)에 적는다. 성공하면 True.
    --accept-disturbed이면 마지막 시도도 방해받았을 때 그 결과를 제자리에 두고 작업 폴더에 DISTURBED.json으로 표시한 뒤
    True를 돌려준다."""
    job.directory.mkdir(parents=True, exist_ok=True)
    quiet = not args.no_quiet
    max_attempts = getattr(args, "max_attempts", MAX_ATTEMPTS)
    max_wait = getattr(args, "max_wait", MAX_WAIT_S)
    accept = getattr(args, "accept_disturbed", False)
    for attempt in range(1, max_attempts + 1):
        ids = geo_quiet.qth_container_ids if runner(args) == "docker" else None
        waited = geo_quiet.wait_quiet(lambda m: print(m, flush=True), max_wait_s=max_wait, container_ids=ids) if quiet else 0.0
        started = time.time()
        with (job.directory / "run.log").open("ab") as log:
            log.write(f"# 시도 {attempt}, {time.ctime(started)}\n".encode())
            log.flush()
            argv = job.argv
            if getattr(args, "sg_docker", False):
                # 새 그룹(docker)이 이미 떠 있는 셸에 반영되지 않았을 때, 명령 전체를 그 그룹으로 돌린다.
                argv = ["sg", "docker", "-c", shlex.join(job.argv)]
            proc = subprocess.Popen(argv, cwd=REPO, stdout=log, stderr=subprocess.STDOUT)
            with geo_quiet.Monitor({proc.pid}, container_ids=ids) as monitor:
                code = proc.wait()
        report = monitor.report()
        cells = cell_dirs(job)
        for cell in cells:
            shrink(cell, args.keep_qlog)
        disturbed = bool(quiet and report.disturbed)
        kept = bool(code == 0 and disturbed and accept and attempt == max_attempts)
        entry = {"exp": job.exp, "config": job.config, "impl": job.impl, "location": job.location, "attempt": attempt,
                 "returncode": code, "waited_s": round(waited, 1), "started": started, "seconds": round(time.time() - started, 1),
                 **report.as_dict(), "kept_disturbed": kept, "cells": [c.name for c in cells]}
        with log_path.open("a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        flag = " 방해받음" if disturbed else ""
        print(f"# {job.config} {job.impl} {job.location} 시도 {attempt} 종료 {code}, {entry['seconds']}초, "
              f"남의 CPU 평균 {report.mean_cores:.2f}코어 최대 5초 평균 {report.worst_window:.2f}{flag}", flush=True)
        if code:
            return False
        if not disturbed:
            return True
        if kept:
            # 재측정 횟수를 다 썼다. 마지막 결과를 쓰되 방해받았다고 표시한다.
            mark = {**report.as_dict(), "attempt": attempt, "max_attempts": max_attempts,
                    "series_cores": [round(v, 3) for v in report.series],
                    "note": "방해받은 결과다. 깨끗한 값과 섞어 평균하지 않는다."}
            (job.directory / DISTURBED_MARK).write_text(json.dumps(mark, ensure_ascii=False, indent=2) + "\n")
            return True
        # 방해받은 결과는 지우지 않는다. disturbed<시도>/ 아래로 옮기고 다시 돌린다.
        spare = job.directory / f"disturbed{attempt}"
        spare.mkdir(exist_ok=True)
        for cell in cells:
            shutil.move(str(cell), str(spare / cell.name))
    return False


def run_all(args, jobs: list[Job]) -> list[Job]:
    log_path = args.out / args.experiment / "campaign-log.jsonl"
    failed = []
    for job in jobs:
        if job_done(args, job):
            continue
        # 실행기가 끝난 조건(meta.json이 있는 폴더)은 건너뛰므로 다시 실행해도 된다.
        if not run_job(args, job, log_path):
            failed.append(job)
    return failed


if __name__ == "__main__":
    main()
