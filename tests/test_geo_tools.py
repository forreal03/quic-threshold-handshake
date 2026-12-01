"""geo_campaign.py의 파일 처리, compare_envs.py, export_geo.py, 인증서 종류 표의 단위 시험."""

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
import compare_envs  # noqa: E402
import geo_campaign  # noqa: E402
from test_analyze_geo import LOCAL, Fixture  # noqa: E402
from test_geo_campaign import make_args  # noqa: E402


class WriteFiles(unittest.TestCase):
    def test_predictions_are_merged_across_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            first = make_args(out, "E1", impls="quic-go", locations="East US", configs="plain")
            geo_campaign.write_files(first, geo_campaign.build_plan(first))
            second = make_args(out, "E1", impls="quiche", locations="East US", configs="plain")
            geo_campaign.write_files(second, geo_campaign.build_plan(second))
            with (out / "E1" / "predictions.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual({r["impl"] for r in rows}, {"quic-go", "quiche"})
            # 같은 명령을 다시 만들어도 줄이 늘지 않는다.
            geo_campaign.write_files(second, geo_campaign.build_plan(second))
            with (out / "E1" / "predictions.csv").open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), len(rows))


class Shrink(unittest.TestCase):
    def test_qlog_is_removed_and_records_are_compressed(self):
        with tempfile.TemporaryDirectory() as tmp:
            cell = Path(tmp)
            (cell / "qlog").mkdir()
            (cell / "qlog" / "a.sqlog").write_text("x" * 1000)
            (cell / "client.jsonl").write_text('{"a": 1}\n')
            (cell / "server-trace.jsonl").write_text('{"b": 2}\n')
            geo_campaign.shrink(cell, keep_qlog=False)
            self.assertFalse((cell / "qlog").exists())
            self.assertFalse((cell / "client.jsonl").exists())
            self.assertEqual(gzip.decompress((cell / "client.jsonl.gz").read_bytes()), b'{"a": 1}\n')
            self.assertTrue((cell / "server-trace.jsonl.gz").exists())

    def test_keep_qlog(self):
        with tempfile.TemporaryDirectory() as tmp:
            cell = Path(tmp)
            (cell / "qlog").mkdir()
            geo_campaign.shrink(cell, keep_qlog=True)
            self.assertTrue((cell / "qlog").exists())


class CertKinds(Fixture):
    def test_table_compares_kinds_of_one_implementation(self):
        folder = self.make("E1", {("plain", "p256"): 0.0, ("plain", "ed25519"): 0.1, ("plain", "rsa"): 0.7}, **LOCAL,
                           configs="plain", impls="quic-go,aioquic", locations="East US,Canada Central")
        rows = analyze_geo.load_rows([folder])
        text = "\n".join(analyze_geo.cert_kind_table(rows))
        self.assertIn("| quic-go | p256, ed25519, rsa |", text)
        self.assertNotIn("aioquic", text.split("위치별 값이다.")[0])  # 종류가 하나뿐이면 비교하지 않는다
        self.assertIn("0.70", text)  # 위치별 최대-최소 차이

    def test_report_folder_name_has_no_absolute_path(self):
        folder = self.make("E1", {}, configs="plain", locations="East US")
        text = analyze_geo.report([folder], analyze_geo.load_rows([folder]), 9)
        self.assertIn("`E1`", text)
        self.assertNotIn(str(folder.parent), text)


class CompareEnvs(unittest.TestCase):
    def table(self, path, median, period=""):
        header = analyze_geo.COLUMNS
        row = dict.fromkeys(header, "")
        row.update({"실험": "E1", "구성": "일반 서버", "구현체": "quic-go", "사용자 위치": "East US", "서명 방식": "p256",
                    "구간": period, "횟수": "200", "성공 수": "200", "연결 시간 중앙값(ms)": median, "계산 예측값(ms)": "38.0"})
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=header)
            writer.writeheader()
            writer.writerow(row)

    def test_difference_is_docker_minus_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.csv", Path(tmp) / "b.csv"
            self.table(a, "39.8")
            self.table(b, "39.5")
            result = compare_envs.compare(compare_envs.read(a), compare_envs.read(b))
            self.assertEqual(len(result), 1)
            self.assertAlmostEqual(result[0]["차이"], -0.3)
            text = compare_envs.markdown(result)
            self.assertIn("-0.30", text)
            self.assertIn("1.5 ms를 넘는 조건은 0개", text)

    def test_conditions_in_one_environment_only_are_skipped(self):
        self.assertEqual(compare_envs.compare({("a",): {}}, {("b",): {}}), [])


class Export(unittest.TestCase):
    def test_copies_small_files_and_data_under_the_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "E9"
            cell = src / "plain" / "quic-go" / "east-us" / "cell"
            (cell / "netproxy").mkdir(parents=True)
            (cell / "meta.json").write_text("{}")
            (cell / "client.jsonl.gz").write_bytes(gzip.compress(b"x"))
            (cell / "client.log").write_text("log")
            (cell / "netproxy" / "client.json").write_text("{}")
            (src / "table.csv").write_text("a\n")
            dest = Path(tmp) / "repo"
            out = subprocess.run([sys.executable, str(EXPERIMENTS / "export_geo.py"), str(src), str(dest)], capture_output=True,
                                 text=True, check=True).stdout
            self.assertIn("with data: True", out)
            copied = {p.name for p in (dest / "E9").rglob("*") if p.is_file()}
            self.assertEqual(copied, {"meta.json", "client.jsonl.gz", "client.json", "table.csv", "README.md"})

    def test_data_is_left_out_over_the_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "E9"
            cell = src / "c"
            cell.mkdir(parents=True)
            (cell / "meta.json").write_text("{}")
            (cell / "client.jsonl.gz").write_bytes(b"0" * 2_000_000)
            dest = Path(tmp) / "repo"
            out = subprocess.run([sys.executable, str(EXPERIMENTS / "export_geo.py"), str(src), str(dest), "--max-mb", "1"],
                                 capture_output=True, text=True, check=True).stdout
            self.assertIn("with data: False", out)
            self.assertFalse((dest / "E9" / "c" / "client.jsonl.gz").exists())
            self.assertIn("넣지 않았다", (dest / "E9" / "README.md").read_text())


if __name__ == "__main__":
    unittest.main()
