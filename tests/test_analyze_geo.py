"""analyze_geo.py의 단위 시험. 작은 가짜 결과 폴더를 만들어 읽는다."""

import csv
import gzip
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXPERIMENTS, ANALYSIS = REPO / "experiments", REPO / "analysis"
sys.path[:0] = [str(EXPERIMENTS), str(ANALYSIS), str(REPO / "tests")]

import analyze_geo  # noqa: E402
import geo_campaign  # noqa: E402
from test_geo_campaign import make_args  # noqa: E402


BASE = 1_800_000_000.0  # 가짜 client 시작 시각(초)


def write_cell(cell: Path, times: list[float], failures: int = 0, d_sign: float | None = None, gz: bool = False,
               events: str = "", interval: float = 0.1, fail_after: float | None = None) -> None:
    """실행기가 만드는 파일을 흉내 낸다. 예열 연결 하나와 측정 연결 len(times)+failures개.

    연결 i는 BASE + i * interval초에 시작한다. fail_after초 이후에 시작한 연결은 실패한다."""
    cell.mkdir(parents=True, exist_ok=True)
    (cell / "meta.json").write_text(json.dumps({"exit_code": 0, "client_started_unix": BASE, "events": events}))
    ns = lambda i: int((BASE + i * interval) * 1e9)  # noqa: E731
    records = [{"i": 0, "warmup": True, "ok": True, "t_hs_ms": 999.0, "start_unix_ns": ns(-1)}]
    for i, t in enumerate(times):
        late = fail_after is not None and i * interval >= fail_after
        records.append({"i": i + 1, "warmup": False, "ok": not late, "t_hs_ms": 5000.0 if late else t, "start_unix_ns": ns(i)})
    records += [{"i": 100 + i, "warmup": False, "ok": False, "t_hs_ms": 0.0, "start_unix_ns": ns(len(times) + i)}
                for i in range(failures)]
    text = "\n".join(json.dumps(r) for r in records) + "\n"
    if gz:
        (cell / "client.jsonl.gz").write_bytes(gzip.compress(text.encode()))
    else:
        (cell / "client.jsonl").write_text(text)
    if d_sign is not None:
        traces = [{"total_ns": int(d_sign * 1e6), "rounds": [], "start_unix_ns": ns(i)} for i in range(len(times))]
        traces.append({"error": "timeout"})
        (cell / "server-trace.jsonl.gz").write_bytes(gzip.compress(("\n".join(json.dumps(t) for t in traces) + "\n").encode()))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def make(self, experiment, offsets, failures=None, fail_after=None, **kw):
        """offsets[(config, scheme)]는 예측값에 더하는 값이다. 계산 예측값에 맞춘 가짜 결과를 쓴다.

        E5의 조건은 200개를 0.1초 간격으로 시작하고 stop_at_s에 멈춘다. fail_after(row)가 초를 주면
        그 시각 이후에 시작한 연결이 실패한다."""
        args = make_args(self.out, experiment, **kw)
        jobs = geo_campaign.build_plan(args)
        geo_campaign.write_files(args, jobs)
        for job in jobs:
            for row in job.rows:
                key = (row["config"], row["scheme"], row["policy"], row["loss_pct"], row["t"])
                offset = offsets(row) if callable(offsets) else offsets.get(key, offsets.get(key[:2], 0.0))
                if offset is None:
                    continue
                d = None if row["config"] in ("plain", "replicated") else 1.0
                cell = args.out / experiment / row["cell"]
                if row.get("stop_at_s"):
                    stop = float(row["stop_at_s"])
                    after = float(row["predicted_after_ms"]) if row["predicted_after_ms"] != "" else row["predicted_ms"]
                    times = [(row["predicted_ms"] if i * 0.1 < stop else after) + offset for i in range(200)]
                    write_cell(cell, times, d_sign=d, events=f"{stop:g}:stop:{row['stopped']}",
                               fail_after=fail_after(row) if fail_after else None)
                    continue
                times = [row["predicted_ms"] + offset + (i - 5) * 0.1 for i in range(10)]
                write_cell(cell, times, d_sign=d, gz=row["config"] == "split")
        return self.out / experiment


class Rows(Fixture):
    def test_reads_cells_and_computes_columns(self):
        folder = self.make("E1", {("plain", "p256"): 1.0, ("near", "plain-ed25519"): 1.0, ("near", "plain-rsa"): 1.0,
                                  ("split", "frost-pre"): 2.0, ("split", "rsa"): 3.0, ("replicated", "p256"): 1.0},
                           locations="Southeast Asia,Canada Central")
        rows = analyze_geo.load_rows([folder])
        self.assertEqual(len(rows), 12)
        plain = next(r for r in rows if r["config"] == "plain" and r["location"] == "Southeast Asia")
        self.assertEqual(plain["n"], 10)
        self.assertEqual(plain["ok_count"], 10)
        self.assertAlmostEqual(plain["predicted"], 242.5)
        # 표본은 predicted + 1 + (i-5)*0.1, i = 0..9. 중앙값은 5번째(i=4)다.
        self.assertAlmostEqual(plain["p50"], 242.5 + 1.0 - 0.1, places=6)
        self.assertAlmostEqual(plain["diff"], 0.9, places=6)
        self.assertIsNone(plain["d_sign_p50"])
        split = next(r for r in rows if r["scheme"] == "frost-pre" and r["location"] == "Southeast Asia")
        self.assertAlmostEqual(split["d_sign_p50"], 1.0)  # 오류 추적은 뺀다
        self.assertAlmostEqual(split["p99"], split["predicted"] + 2.0 + 0.4, places=6)

    def test_disturbed_marker_reaches_table_and_report(self):
        folder = self.make("E1", {}, locations="East US", configs="plain")
        with (folder / "predictions.csv").open() as f:
            cell = folder / next(csv.DictReader(f))["cell"]
        write_cell(cell, [40.0, 41.0, 42.0])
        row = analyze_geo.load_rows([folder])[0]
        self.assertEqual(analyze_geo.table_rows([row])[0][analyze_geo.COLUMNS.index("방해받음")], "")
        self.assertNotIn("방해받은 조건", analyze_geo.report([folder], [row]))
        (cell.parent / "DISTURBED.json").write_text(json.dumps(
            {"others_mean_cores": 1.1, "others_worst_window_cores": 1.3, "top_process": "stress", "attempt": 3}))
        row = analyze_geo.load_rows([folder])[0]
        self.assertEqual(analyze_geo.table_rows([row])[0][analyze_geo.COLUMNS.index("방해받음")], "예")
        text = analyze_geo.report([folder], [row])
        self.assertIn("방해받은 조건", text)
        self.assertIn("1.10", text)
        self.assertIn("stress", text)

    def test_failures_are_counted(self):
        folder = self.make("E1", {}, locations="East US", configs="plain")
        with (folder / "predictions.csv").open() as f:
            cell = folder / next(csv.DictReader(f))["cell"]
        write_cell(cell, [40.0, 41.0, 42.0], failures=2)
        row = analyze_geo.load_rows([folder])[0]
        self.assertEqual((row["n"], row["ok_count"]), (5, 3))
        self.assertAlmostEqual(row["p50"], 41.0)

    def test_missing_cell_is_not_measured(self):
        folder = self.make("E1", lambda row: None, locations="East US", configs="plain")
        row = analyze_geo.load_rows([folder])[0]
        self.assertEqual((row["n"], row["ok_count"]), (0, 0))
        self.assertIsNone(row["p50"])
        cells = analyze_geo.table_rows([row])[0]
        self.assertEqual(cells[analyze_geo.COLUMNS.index("연결 시간 중앙값(ms)")], "")
        self.assertEqual(cells[analyze_geo.COLUMNS.index("횟수")], "0")

    def test_repeats_are_pooled(self):
        folder = self.make("E3", {("split", "frost-pre", "fastest", 0.0, 3): 0.0, ("split", "frost-pre", "hedge4", 0.0, 3): 0.0},
                           locations="Southeast Asia", losses="0", repeats=2)
        rows = analyze_geo.load_rows([folder])
        self.assertEqual(len(rows), 2)  # 정책 두 가지
        self.assertTrue(all(r["n"] == 20 and r["cells"] == 2 for r in rows))

    def test_table_has_the_requested_columns(self):
        for name in ["구성", "구현체", "사용자 위치", "서명 방식", "t", "횟수", "성공 수", "연결 시간 중앙값(ms)",
                     "연결 시간 p95(ms)", "연결 시간 p99(ms)", "서명 지연 중앙값(ms)", "계산 예측값(ms)", "측정-예측(ms)"]:
            self.assertIn(name, analyze_geo.COLUMNS)


class Verdicts(Fixture):
    def e1(self, split_offset):
        return self.make("E1", {("plain", "p256"): 0.5, ("near", "plain-ed25519"): 0.5, ("near", "plain-rsa"): 0.5,
                                ("split", "frost-pre"): split_offset, ("split", "rsa"): split_offset,
                                ("replicated", "p256"): 0.5})

    def test_e1_holds_when_split_matches_the_model(self):
        folder = self.e1(1.0)
        rows = analyze_geo.load_rows([folder])
        groups = analyze_geo.summarize_groups(rows)
        plain = analyze_geo.pick(groups, config="plain")
        split = analyze_geo.pick(groups, label="쪼갬 t=3", scheme="frost-pre")
        self.assertAlmostEqual(plain["pred_mean"], 121.1, places=1)
        self.assertAlmostEqual(split["pred_mean"], 74.7, places=1)
        self.assertTrue(plain["complete"] and split["complete"])
        text = "\n".join(analyze_geo.judge_e1(groups, rows))
        self.assertIn("성립", text)
        self.assertNotIn("성립하지 않는다", text)
        self.assertIn("9/9", text)  # 계산값과 5 ms 안

    def test_e1_fails_when_split_is_slow(self):
        folder = self.e1(60.0)  # 쪼갬이 계산보다 60 ms 느리다
        rows = analyze_geo.load_rows([folder])
        text = "\n".join(analyze_geo.judge_e1(analyze_geo.summarize_groups(rows), rows))
        self.assertIn("성립하지 않는다", text)
        self.assertIn("철회", text)

    def test_e1_incomplete(self):
        folder = self.make("E1", lambda row: None if row["location"] == "Japan East" else 0.5)
        rows = analyze_geo.load_rows([folder])
        text = "\n".join(analyze_geo.judge_e1(analyze_geo.summarize_groups(rows), rows))
        self.assertIn("판정할 수 없다", text)

    def test_subset_of_locations_is_not_judged(self):
        folder = self.make("E1", lambda row: 0.5, locations="East US,Southeast Asia,Canada Central")
        rows = analyze_geo.load_rows([folder])
        groups = analyze_geo.summarize_groups(rows, total_locations=9)
        text = "\n".join(analyze_geo.judge_e1(groups, rows))
        self.assertIn("판정할 수 없다", text)
        self.assertIn("전체를 판정할 수 없다", text)

    def test_e2(self):
        folder = self.make("E2", lambda row: 0.5 if row["config"] != "split" else 1.0)
        rows = analyze_geo.load_rows([folder])
        text = "\n".join(analyze_geo.judge_e2(analyze_geo.summarize_groups(rows)))
        # 가짜 결과는 일반 서버에 0.5 ms, 쪼갬에 1 ms를 더했다. 계산상 차이 -1.9%가 -1.5%가 된다.
        self.assertIn("-1.5%", text)
        self.assertNotIn("성립하지 않는다", text)
        self.assertIn("모든 조건에서 성립", text)

    def test_e3(self):
        def offset(row):
            if row["policy"] == "fastest":
                return 5.0 * row["loss_pct"]
            return 1.0
        folder = self.make("E3", offset, locations="Southeast Asia", repeats=1)
        rows = analyze_geo.load_rows([folder])
        text = "\n".join(analyze_geo.judge_e3(rows))
        self.assertIn("손실 1%: 1/1곳에서 줄었다", text)
        self.assertIn("손실 2%: 1/1곳에서 줄었다", text)
        self.assertIn("모든 조건에서 성립", text)

    def test_e3_fails_when_spare_does_not_help(self):
        folder = self.make("E3", lambda row: 1.0, locations="Southeast Asia", repeats=1)
        rows = analyze_geo.load_rows([folder])
        text = "\n".join(analyze_geo.judge_e3(rows))
        self.assertIn("성립하지 않는다", text)


class Decomposition(Fixture):
    def test_parts_add_up_to_the_connection_time(self):
        folder = self.make("E1", {("plain", "p256"): 0.5, ("near", "plain-ed25519"): 0.5, ("near", "plain-rsa"): 0.5,
                                  ("split", "frost-pre"): 1.0, ("split", "rsa"): 1.0, ("replicated", "p256"): 0.5})
        groups = analyze_geo.summarize_groups(analyze_geo.load_rows([folder]), 9)
        for g in groups:
            self.assertAlmostEqual(g["client_mean"] + g["sign_mean"] + g["rest_mean"], g["mean"], places=6)
        plain = analyze_geo.pick(groups, config="plain")
        self.assertFalse(plain["has_sign"])
        self.assertEqual(plain["sign_mean"], 0.0)
        self.assertAlmostEqual(plain["client_mean"], plain["pred_mean"])  # client 왕복이 L + d
        self.assertAlmostEqual(plain["rest_mean"], 0.4, places=6)
        split = analyze_geo.pick(groups, label="쪼갬 t=3", scheme="frost-pre")
        self.assertAlmostEqual(split["client_mean"], 20.0)
        self.assertAlmostEqual(split["sign_mean"], 1.0)
        # 가짜 서명 지연이 1 ms라서 나머지가 크고 c는 음수다. c = 서명 지연 - (예측 - L)
        self.assertAlmostEqual(split["c_mean"], 1.0 - (split["pred_mean"] - 20.0), places=6)
        near = analyze_geo.pick(groups, config="near", scheme="plain-rsa")
        self.assertIsNone(near["c_mean"])

    def test_rest_can_be_negative(self):
        # 서명 지연 중앙값이 연결 시간 중앙값에서 client 왕복을 뺀 값보다 크면 나머지가 음수다.
        member = {"client_rtt_ms": "20", "d_sign_p50": 60.0, "p50": 75.0, "predicted": 70.0, "period": "",
                  "config": "split"}
        parts = analyze_geo.decompose([member])
        self.assertAlmostEqual(parts["rest_mean"], -5.0)
        self.assertAlmostEqual(parts["c_mean"], 60.0 - (70.0 - 20.0))
        group = {"measured": 1, "locations": 1, "period": "", "exp": "E1", "label": "쪼갬 t=3", "impl": "quic-go",
                 "scheme": "frost-pre", "policy": "fastest", "loss": 0.0, "conc": 1, "mean": 75.0, **parts}
        self.assertIn("-5.0", "\n".join(analyze_geo.decomposition_table([group])))
        self.assertIn("음수가 될 수 있다", "\n".join(analyze_geo.decomposition_table([group])))

    def test_report_has_the_table(self):
        folder = self.make("E1", {})
        text = analyze_geo.report([folder], analyze_geo.load_rows([folder]), 9)
        self.assertIn("## 시간 분해", text)
        self.assertIn("| 실험 | 구성 | 구현체 | 서명 방식 | 정책 | 손실(%) | 동시 연결 | 측정한 위치 | client 왕복 |", text)


class SignerCounts(Fixture):
    def test_label_names_n_unless_full(self):
        self.assertEqual(analyze_geo.config_label({"config": "split", "t": "3", "n": "9"}), "쪼갬 t=3")
        self.assertEqual(analyze_geo.config_label({"config": "split", "t": "3", "n": "5"}), "쪼갬 t=3 n=5")
        self.assertEqual(analyze_geo.config_label({"config": "split", "t": "3"}), "쪼갬 t=3")

    def test_table_by_n(self):
        folder = self.make("E2", lambda row: 0.5 if row["config"] != "split" else 1.0)
        rows = analyze_geo.load_rows([folder])
        groups = analyze_geo.summarize_groups(rows, 9)
        lines = analyze_geo.signer_count_table(groups)
        frost = [l for l in lines if l.startswith("| quic-go | frost-pre |")]
        self.assertEqual(len(frost), 10)  # n=9는 t=2~5, n=3,5,7은 t=2,3
        cells = [[c.strip() for c in l.strip("|").split("|")] for l in frost]
        self.assertEqual([(c[2], c[3]) for c in cells][:3], [("2", "3"), ("2", "5"), ("2", "7")])
        n3 = next(c for c in cells if (c[2], c[3]) == ("2", "3"))
        self.assertEqual(n3[7], "123.1")  # 계산 평균
        self.assertEqual(n3[6], "243.4")  # 측정 최댓값: 242.5 + 1 - 0.1(중앙값이 한 칸 아래)
        self.assertEqual(n3[4], "9/9")

    def test_other_n_do_not_mix_with_full_n(self):
        folder = self.make("E2", {}, signer_counts="5,9", locations="East US,Southeast Asia")
        groups = analyze_geo.summarize_groups(analyze_geo.load_rows([folder]))
        labels = {g["label"] for g in groups if g["config"] == "split"}
        self.assertIn("쪼갬 t=3", labels)
        self.assertIn("쪼갬 t=3 n=5", labels)


LOCAL = dict(runner="local", server_cpus=None, client_cpus=None, signer_cpu_list=None, signer_cpus=None)


class LocalSchemes(Fixture):
    def test_baseline_is_the_same_signature_scheme(self):
        folder = self.make("E1", {("plain", "ed25519"): 0.5, ("plain", "rsa"): 3.0, ("near", "plain-ed25519"): 0.5,
                                  ("near", "plain-rsa"): 3.0, ("split", "frost-pre"): 1.0, ("split", "rsa"): 4.0,
                                  ("replicated", "ed25519"): 0.5, ("replicated", "rsa"): 3.0}, **LOCAL)
        rows = analyze_geo.load_rows([folder])
        schemes = {r["scheme"] for r in rows if r["config"] == "plain"}
        self.assertEqual(schemes, {"ed25519", "p256", "rsa"})
        groups = analyze_geo.summarize_groups(rows, 9)
        frost = analyze_geo.pick(groups, label="쪼갬 t=3", scheme="frost-pre")
        base, name = analyze_geo.baseline(groups, "E1", "quic-go", "frost-pre")
        self.assertEqual((base["scheme"], name), ("ed25519", "ed25519"))
        base, name = analyze_geo.baseline(groups, "E1", "quic-go", "rsa")
        self.assertEqual((base["scheme"], name), ("rsa", "rsa"))
        self.assertAlmostEqual(base["mean"], base["pred_mean"] + 3.0 - 0.1, places=6)
        text = "\n".join(analyze_geo.judge_e1(groups, rows))
        self.assertIn("| quic-go | frost-pre | ed25519 |", text)
        self.assertIn("| quic-go | rsa | rsa |", text)
        self.assertNotIn("서명 방식이 다르다", text)
        self.assertTrue(frost["complete"])

    def test_docker_baseline_is_p256_and_says_so(self):
        folder = self.make("E1", {})
        rows = analyze_geo.load_rows([folder])
        groups = analyze_geo.summarize_groups(rows, 9)
        text = "\n".join(analyze_geo.judge_e1(groups, rows))
        self.assertIn("p256 (서명 방식이 다르다)", text)

    def test_plain_cell_with_a_different_name_is_found(self):
        args = make_args(self.out, "E1", configs="plain", locations="East US", **LOCAL, cert_kinds="rsa")
        jobs = geo_campaign.build_plan(args)
        geo_campaign.write_files(args, jobs)
        row = jobs[0].rows[0]
        cell = self.out / "E1" / Path(row["cell"]).parent / (Path(row["cell"]).name + "_rsa")
        write_cell(cell, [40.0, 41.0, 42.0])
        self.assertEqual(analyze_geo.load_rows([self.out / "E1"])[0]["ok_count"], 3)


class E5Rows(Fixture):
    def e5(self, fail_after, **kw):
        folder = self.make("E5", {}, fail_after=fail_after, locations="Germany West Central", **kw)
        return folder, analyze_geo.load_rows([folder])

    def by(self, rows, config, scheme, policy, period):
        return next(r for r in rows if r["config"] == config and r["scheme"] == scheme and r["policy"] == policy
                    and r["period"] == period)

    def test_before_and_after_are_split_at_the_stop_time(self):
        _, rows = self.e5(lambda row: 15.0 if row["policy"] == "fastest" or row["config"] == "near" else None)
        before = self.by(rows, "split", "frost-pre", "hedge4", analyze_geo.BEFORE)
        after = self.by(rows, "split", "frost-pre", "hedge4", analyze_geo.AFTER)
        # 0.1초 간격 200개, 15초에 멈춘다. 14~15초에 시작한 10개는 경계라서 뺀다.
        self.assertEqual((before["n"], after["n"]), (140, 50))
        self.assertEqual((before["ok_count"], after["ok_count"]), (140, 50))
        self.assertAlmostEqual(before["p50"], 46.5)
        self.assertAlmostEqual(after["p50"], after["predicted"])
        self.assertAlmostEqual(after["diff"], 0.0)
        failed = self.by(rows, "split", "frost-pre", "fastest", analyze_geo.AFTER)
        self.assertEqual((failed["n"], failed["ok_count"]), (50, 0))
        self.assertIsNone(failed["p50"])
        self.assertIsNone(failed["predicted"])
        self.assertEqual(failed["expect_after"], "실패")

    def test_table_has_a_period_column(self):
        _, rows = self.e5(None)
        column = analyze_geo.COLUMNS.index("구간")
        self.assertEqual({r[column] for r in analyze_geo.table_rows(rows)}, {analyze_geo.BEFORE, analyze_geo.AFTER})

    def test_e5_holds_when_spare_policies_survive(self):
        _, rows = self.e5(lambda row: 15.0 if row["policy"] == "fastest" or row["config"] == "near" else None)
        text = "\n".join(analyze_geo.judge_e5(rows))
        self.assertIn("E5 결론: 모든 조건에서 성립했다.", text)
        self.assertIn("100.0%", text)
        self.assertIn("판정 대상이 아니다", text)  # fastest와 근처 서버

    def test_e5_fails_when_a_spare_policy_loses_connections(self):
        _, rows = self.e5(lambda row: 15.0 if row["policy"] != "first" else 17.0)
        text = "\n".join(analyze_geo.judge_e5(rows))
        self.assertIn("성립하지 않는다", text)
        self.assertIn("철회", text)

    def test_cli_report_has_e5_and_group_rows(self):
        folder, _ = self.e5(None)
        result = subprocess.run([sys.executable, str(ANALYSIS / "analyze_geo.py"), str(folder)], capture_output=True,
                                text=True, check=True)
        self.assertIn("## E5", result.stdout)
        self.assertIn("멈춘 뒤", result.stdout)


class Cli(Fixture):
    def test_cli_writes_table_and_report(self):
        folder = self.make("E1", {("plain", "p256"): 0.5, ("split", "frost-pre"): 1.0, ("split", "rsa"): 1.0}, locations="East US",
                           configs="plain,split")
        result = subprocess.run([sys.executable, str(ANALYSIS / "analyze_geo.py"), str(folder)], capture_output=True, text=True,
                                check=True)
        self.assertIn("# 다지역 배치 실험 결과", result.stdout)
        with (folder / "table.csv").open(newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows[0], analyze_geo.COLUMNS)
        self.assertEqual(len(rows), 1 + 3)
        self.assertTrue((folder / "report.md").exists())

    def test_cli_rejects_folder_without_predictions(self):
        result = subprocess.run([sys.executable, str(ANALYSIS / "analyze_geo.py"), str(self.out)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
