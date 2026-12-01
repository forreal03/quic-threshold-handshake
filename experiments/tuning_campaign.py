#!/usr/bin/env python3
"""서명 다듬기 측정. run_local.py가 E1, E3, E5와 같은 조건을 돌게 한다.

조건(signer 왕복 시간, client 왕복 시간, 전송, 횟수, 손실, 멈춤 사건)은 geo_campaign.py의 --dry-run이
내는 명령에서 가져온다. 이 파일은 geo_campaign.py를 고치지 않고, 방해 감시(geo_quiet.py)를 가져다 쓴다.
기준은 같다. 측정 전에 남의 CPU 사용이 한가해질 때까지 기다리고, 측정 중에 연속 5초 평균이
0.8코어를 넘으면 방해받았다고 보고 그 결과를 따로 두고 다시 돌린다.

측정 묶음:
  rsa     threshold RSA 여섯 조합. E1의 쪼갬 조건, 조건마다 200회.
  frost   FROST 세 정책(fastest, hedge4, hedge4d1.5)을 손실 0·1·2%로. E3의 조건, 1,000회씩 되풀이.
  avoid   멈춘 signer 피하기를 켠 것과 끈 것. E5의 조건: 측정 시작 15초 뒤에 가장 가까운 signer를 멈춘다.
  decomp  signer 왕복 0 ms에서 서명 한 번의 시간 분해(sign bench).

/mnt/data8tb/jypark/qth/MEASURING 파일이 있으면 다른 측정이 도는 중이므로 없어질 때까지 기다린다.
자기 측정이 도는 동안에는 같은 파일을 만들어 두고 끝나면 지운다.

예:
  python3 experiments/tuning_campaign.py rsa --out /mnt/data8tb/jypark/qth/results/tuning --dry-run
"""

import argparse
import atexit
import gzip
import hashlib
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import geo_quiet

EXPERIMENTS = Path(__file__).resolve().parent
REPO = EXPERIMENTS.parent
QTH = Path(os.environ.get("QTH_ROOT", "/mnt/data8tb/jypark/qth"))
MARKER = QTH / "MEASURING"
BIN_DEFAULT = QTH / "bin-tuning"
LOCATIONS = ["Southeast Asia", "Germany West Central", "Canada Central"]
# 방해받은 작업을 다시 측정하는 횟수의 상한이다. 시도는 처음 한 번에 이 횟수를 더한 만큼이다.
# 상한에 닿으면 마지막 결과를 지우지 않고 DISTURBED.json을 붙여 남긴다.
MAX_REMEASURE = 2
DISTURBED_MARK = "DISTURBED.json"
# 다른 측정이 이 시간보다 오래 MEASURING 파일을 두면 기다리지 않고 멈춘다.
MAX_MARKER_WAIT_S = 5 * 3600

# 블라인딩 켬·끔과 거듭제곱 엔진 셋(go, openssl 상수 시간, openssl-vartime)의 여섯 조합. signer에 주는 옵션이다.
RSA_COMBOS = {
    "base": "",
    "noblind": "-rsa-blinding=false",
    "openssl": "-rsa-exp openssl",
    "openssl-noblind": "-rsa-exp openssl -rsa-blinding=false",
    "vartime": "-rsa-exp openssl-vartime",
    "vartime-noblind": "-rsa-exp openssl-vartime -rsa-blinding=false",
}
AVOID_FLAGS = "-avoid-misses 2 -avoid-delay-factor 3.0"
DELAYED_HEDGE = "hedge4d1.5"


def slug(name: str) -> str:
    return name.lower().replace(" ", "-")


# ---------------------------------------------------------------- 조건 가져오기

def dry_run(exp: str, location: str, scratch: Path) -> list[list[str]]:
    """geo_campaign.py가 내는 명령들. 실행하지 않는다."""
    out = subprocess.run(
        [sys.executable, str(EXPERIMENTS / "geo_campaign.py"), exp, "--runner", "local", "--impls", "quic-go",
         "--locations", location, "--out", str(scratch / exp), "--dry-run"],
        cwd=REPO, text=True, capture_output=True, check=True,
    ).stdout
    return [shlex.split(line) for line in out.splitlines() if line.startswith("python3 ")]


def flags_of(argv: list[str]) -> dict[str, str]:
    flags, i = {}, 0
    while i < len(argv):
        if argv[i].startswith("--"):
            if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                flags[argv[i]] = argv[i + 1]
                i += 1
            else:
                flags[argv[i]] = ""
        i += 1
    return flags


def split_conditions(exp: str, location: str, scratch: Path) -> dict[str, str]:
    """E1, E3, E5에서 쪼갬(FROST와 RSA를 함께 돌리는 명령)의 조건."""
    for argv in dry_run(exp, location, scratch):
        flags = flags_of(argv)
        if "sign" in argv and flags.get("--configs", "").startswith("frost:3:9:pre") and "handshake" in argv:
            return flags
    raise SystemExit(f"{exp} {location}: 쪼갬 명령을 찾지 못했다")


# ---------------------------------------------------------------- 명령 만들기

@dataclass
class Job:
    name: str
    out: Path
    argv: list[str]
    cells: int
    env: dict[str, str] = field(default_factory=dict)


def handshake_job(name: str, out: Path, cond: dict[str, str], configs: str, policies: str, n: int, *, losses: str = "",
                  rate: str = "", events: str = "", signer_flags: str = "", coordinator_flags: str = "",
                  cells: int = 1, env: dict[str, str] | None = None, cpu_out: bool = True) -> Job:
    argv = [
        sys.executable, "experiments/run_local.py", "sign", "handshake", "--out", str(out), "--server", "quic-go",
        "--client", "quic-go", "--n", str(n), "--configs", configs, "--policies", policies,
        "--transports", cond["--transports"], "--rtts", cond["--rtts"], "--client-rtt", cond["--client-rtt"],
    ]
    if cpu_out:
        argv.append("--signer-cpu-out")
    if losses:
        argv += ["--losses", losses]
    if rate:
        argv += ["--rate", rate]
    if events:
        argv += ["--events", events]
    if signer_flags:
        argv += [f"--signer-flags={signer_flags}"]
    if coordinator_flags:
        argv += [f"--coordinator-flags={coordinator_flags}"]
    return Job(name, out, argv, cells, env or {})


def bench_job(name: str, out: Path, cond: dict[str, str], config: str, policy: str, n: int, signer_flags: str) -> Job:
    argv = [
        sys.executable, "experiments/run_local.py", "sign", "bench", "--out", str(out), "--n", str(n), "--configs", config,
        "--policies", policy, "--transports", cond["--transports"], "--rtts", "0", "--signer-cpu-out",
    ]
    if signer_flags:
        argv += [f"--signer-flags={signer_flags}"]
    return Job(name, out, argv, 1)


def plan(args, scratch: Path) -> list[Job]:
    jobs: list[Job] = []
    locations = args.locations
    e1 = {loc: split_conditions("E1", loc, scratch) for loc in locations}
    if "rsa" in args.parts:
        for loc in locations:
            for combo, flags in RSA_COMBOS.items():
                out = args.out / "rsa" / combo / slug(loc)
                jobs.append(handshake_job(f"rsa {combo} {loc}", out, e1[loc], "rsa:3:9", "fastest", 200, signer_flags=flags))
            # 다듬기 전의 프로그램(bin/)으로 한 번 더 측정한다. 옵션을 주지 않으면 같은 결과가 나오는지 본다.
            jobs.append(handshake_job(
                f"rsa old-bin {loc}", args.out / "rsa" / "old-bin" / slug(loc), e1[loc], "rsa:3:9", "fastest", 200,
                env={"QTH_BIN": str(args.old_bin)}, cpu_out=False))  # 다듬기 전의 qth-signer에는 -cpu-out이 없다
    if "frost" in args.parts:
        e3 = {loc: split_conditions("E3", loc, scratch) for loc in locations}
        for run in range(1, args.runs + 1):
            for loc in locations:
                cond = e3[loc]
                jobs.append(handshake_job(
                    f"frost run{run} {loc}", args.out / "frost" / f"run{run}" / slug(loc), cond, "frost:3:9:pre",
                    f"fastest,hedge4,{DELAYED_HEDGE}", int(cond["--n"]), losses=cond["--losses"], cells=9))
    if "avoid" in args.parts:
        e5 = {loc: split_conditions("E5", loc, scratch) for loc in locations}
        for run in range(1, args.avoid_runs + 1):
            for loc in locations:
                cond = e5[loc]
                common = dict(rate=cond["--rate"], events=cond["--events"])
                n = int(cond["--n"])
                jobs.append(handshake_job(
                    f"avoid off run{run} {loc}", args.out / "avoid" / "off" / f"run{run}" / slug(loc), cond,
                    "frost:3:9:pre,rsa:3:9", f"fastest,hedge4,{DELAYED_HEDGE},first", n, cells=5, **common))
                jobs.append(handshake_job(
                    f"avoid on run{run} {loc}", args.out / "avoid" / "on" / f"run{run}" / slug(loc), cond,
                    "frost:3:9:pre,rsa:3:9", f"fastest,{DELAYED_HEDGE}", n, cells=3, coordinator_flags=AVOID_FLAGS,
                    **common))
    if "decomp" in args.parts:
        cond = e1[locations[0]]
        for name, flags in tuple(RSA_COMBOS.items()):
            jobs.append(bench_job(f"decomp rsa {name}", args.out / "decomp" / f"rsa-{name}", cond, "rsa:3:9", "fastest", 500, flags))
        jobs.append(bench_job("decomp frost", args.out / "decomp" / "frost", cond, "frost:3:9:pre", "fastest", 500, ""))
    return jobs


# ---------------------------------------------------------------- 표식 파일

class Marker:
    """MEASURING 파일. 다른 측정이 쓰고 있으면 없어질 때까지 기다린다."""

    def __init__(self) -> None:
        self.held = False

    def acquire(self) -> None:
        started = time.time()
        while True:
            try:
                fd = os.open(MARKER, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o664)
            except FileExistsError:
                waited = time.time() - started
                if waited > MAX_MARKER_WAIT_S:
                    raise SystemExit(f"{MARKER}이 {waited / 3600:.1f}시간째 남아 있다. 기다리지 않고 멈춘다.")
                if int(waited) % 600 < 30:
                    print(f"# {MARKER} 있음: {MARKER.read_text().strip()[:60]!r} ({waited / 60:.0f}분째 기다림)", flush=True)
                time.sleep(30)
                continue
            with os.fdopen(fd, "w") as f:
                f.write(f"sign-tuning (experiments/tuning_campaign.py, pid {os.getpid()}). 끝나면 지운다.\n")
            self.held = True
            atexit.register(self.release)
            return

    def release(self) -> None:
        if self.held:
            try:
                MARKER.unlink()
            except FileNotFoundError:
                pass
            self.held = False


# ---------------------------------------------------------------- 실행

def shrink(cell: Path) -> None:
    """qlog를 지우고 연결 기록과 서명 기록을 gzip으로 줄인다(geo_campaign.py와 같다)."""
    for name in ("qlog", "signer-qlog"):
        shutil.rmtree(cell / name, ignore_errors=True)
    for name in ("client.jsonl", "server-trace.jsonl", "sign.jsonl"):
        path = cell / name
        if path.exists():
            with path.open("rb") as src, gzip.open(str(path) + ".gz", "wb") as dst:
                shutil.copyfileobj(src, dst)
            path.unlink()


def cells_of(out: Path) -> list[Path]:
    return sorted(d for d in out.glob("*") if (d / "meta.json").exists()) if out.is_dir() else []


def earlier_attempts(out: Path) -> int:
    """이 작업에서 이미 방해받아 따로 둔 시도의 수. 다시 실행해도 상한을 지키려고 센다."""
    return len(list(out.glob("disturbed*"))) if out.is_dir() else 0


def run_job(args, job: Job, log_path: Path, children: list) -> bool:
    job.out.mkdir(parents=True, exist_ok=True)
    quiet = not args.no_quiet
    first = earlier_attempts(job.out) + 1
    last = 1 + args.max_remeasure
    for attempt in range(first, max(first, last) + 1):
        waited = geo_quiet.wait_quiet(lambda m: print(m, flush=True)) if quiet else 0.0
        started = time.time()
        env = {**os.environ, "QTH_BIN": str(args.bin), **job.env}
        with (job.out / "run.log").open("ab") as log:
            log.write(f"# 시도 {attempt}, {time.ctime(started)}\n".encode())
            log.flush()
            proc = subprocess.Popen(job.argv, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            children.append(proc)
            with geo_quiet.Monitor({proc.pid}) as monitor:
                code = proc.wait()
            children.remove(proc)
        report = monitor.report()
        cells = cells_of(job.out)
        for cell in cells:
            shrink(cell)
        entry = {"job": job.name, "out": str(job.out), "attempt": attempt, "returncode": code, "waited_s": round(waited, 1),
                 "started": started, "seconds": round(time.time() - started, 1), **report.as_dict(),
                 "cells": [c.name for c in cells], "argv": job.argv[1:], "bin": str(env["QTH_BIN"])}
        with log_path.open("a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        flag = " 방해받음" if report.disturbed and quiet else ""
        print(f"# {job.name} 시도 {attempt} 종료 {code}, {entry['seconds']}초, 남의 CPU 평균 {report.mean_cores:.2f}코어 "
              f"최대 5초 평균 {report.worst_window:.2f}{flag}", flush=True)
        if code:
            return False
        if not (quiet and report.disturbed):
            return True
        if attempt >= last:
            # 상한에 닿았다. 마지막 결과를 지우지 않고 방해받았다는 표시를 붙여 남긴다.
            (job.out / DISTURBED_MARK).write_text(json.dumps({
                "attempt": attempt, "max_remeasure": args.max_remeasure, **report.as_dict(),
                "note": "방해받은 결과다. 깨끗한 값과 섞어 평균하지 않는다."}, ensure_ascii=False, indent=2) + "\n")
            print(f"# {job.name} 재측정 상한에 닿았다. 마지막 결과를 방해받음으로 표시해 남긴다.", flush=True)
            return True
        # 방해받은 결과는 지우지 않는다. disturbed<시도>/ 아래로 옮기고 다시 돌린다.
        spare = job.out / f"disturbed{attempt}"
        spare.mkdir(exist_ok=True)
        for cell in cells:
            shutil.move(str(cell), str(spare / cell.name))
    return False


def sha256(path: Path) -> str:
    return hashlib.sha256(path.resolve().read_bytes()).hexdigest()


def write_meta(args, jobs: list[Job]) -> None:
    git = lambda *a: subprocess.run(["git", *a], cwd=REPO, text=True, capture_output=True).stdout.strip()  # noqa: E731
    programs = sorted(p.name for p in args.bin.iterdir() if p.name.startswith("qth-") or p.name == "serve-with-coordd")
    meta = {
        "started_unix": time.time(), "argv": sys.argv[1:], "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain", "--untracked-files=no")), "bin": str(args.bin),
        "old_bin": str(args.old_bin), "loadavg": os.getloadavg(), "parts": args.parts, "locations": args.locations,
        "runs": args.runs, "avoid_runs": args.avoid_runs, "jobs": [j.name for j in jobs],
        "binaries": {p: sha256(args.bin / p) for p in programs if (args.bin / p).is_file()},
        "quiet": {"quiet_cores": geo_quiet.QUIET_CORES, "quiet_seconds": geo_quiet.QUIET_SECONDS,
                  "window_s": geo_quiet.WINDOW, "disturb_cores": geo_quiet.DISTURB_CORES, "max_remeasure": args.max_remeasure},
        "rsa_combos": RSA_COMBOS, "avoid_flags": AVOID_FLAGS, "delayed_hedge": DELAYED_HEDGE,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "meta.json"
    if path.exists():
        meta["earlier"] = json.loads(path.read_text())
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("parts", nargs="+", choices=["rsa", "frost", "avoid", "decomp", "all"])
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--bin", type=Path, default=BIN_DEFAULT, help="다듬은 프로그램이 있는 폴더")
    p.add_argument("--old-bin", type=Path, default=QTH / "bin", help="다듬기 전의 프로그램. 읽기만 한다")
    p.add_argument("--locations", nargs="+", default=LOCATIONS)
    p.add_argument("--runs", type=int, default=3, help="frost 되풀이 횟수")
    p.add_argument("--avoid-runs", type=int, default=2, help="avoid 되풀이 횟수")
    p.add_argument("--max-remeasure", type=int, default=MAX_REMEASURE, help="방해받은 작업을 다시 측정하는 횟수의 상한")
    p.add_argument("--dry-run", action="store_true", help="명령만 찍는다")
    p.add_argument("--no-quiet", action="store_true", help="한가해질 때까지 기다리지 않고 방해도 보지 않는다")
    p.add_argument("--no-marker", action="store_true", help="MEASURING 파일을 만들지 않는다 (dry-run에서는 늘 만들지 않는다)")
    args = p.parse_args()
    args.out = args.out.resolve()
    args.parts = ["rsa", "frost", "avoid", "decomp"] if "all" in args.parts else args.parts
    scratch = QTH / "tmp" / "tuning-dry"
    scratch.mkdir(parents=True, exist_ok=True)
    jobs = plan(args, scratch)
    if args.dry_run:
        for job in jobs:
            env = {"QTH_BIN": str(args.bin), **job.env}
            print(f"# {job.name}\n" + " ".join(f"{k}={v}" for k, v in env.items()) + " " + " ".join(shlex.quote(a) for a in job.argv))
        print(f"# 명령 {len(jobs)}개, 조건 {sum(j.cells for j in jobs)}개")
        return
    marker = Marker()
    children: list[subprocess.Popen] = []

    def stop(signum, _frame):
        for proc in children:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        marker.release()
        sys.exit(128 + signum)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    if not args.no_marker:
        marker.acquire()
    write_meta(args, jobs)
    log_path = args.out / "campaign-log.jsonl"
    failed = []
    for job in jobs:
        # 끝난 조건(meta.json이 있는 폴더)이 모두 있으면 건너뛴다. 다시 실행해도 된다.
        if len(cells_of(job.out)) >= job.cells:
            continue
        if not run_job(args, job, log_path, children):
            failed.append(job)
    marker.release()
    for job in failed:
        print(f"실패: {job.name}", file=sys.stderr)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
