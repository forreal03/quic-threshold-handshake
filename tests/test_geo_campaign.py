"""geo_campaign.py의 단위 시험. Docker 없이 명령과 예측값만 확인한다."""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXPERIMENTS = REPO / "experiments"
sys.path[:0] = [str(EXPERIMENTS), str(REPO / "analysis")]

import geo_campaign  # noqa: E402
import placement  # noqa: E402


def make_args(out: Path, experiment="E1", **overrides) -> Namespace:
    values = dict(
        experiment=experiment, rtt_csv=geo_campaign.DEFAULT_CSV, out=out, locations=None, impls="quic-go", configs=None,
        ts=None, replicas=None, key=None, n=None, repeats=None, losses=None, spares=None, concs=None, l=20.0, same=2.0,
        client="quic-go", server_cpus="4,5", client_cpus="6,7", signer_cpu_list="0,1,2,3", signer_cpus=1,
        python="python3", dry_run=True, no_quiet=True, keep_qlog=False, runner="docker", cert_kinds="p256,ed25519,rsa", rate=None, stop_at=None, signer_counts=None, subset_ts="2,3", schemes=None,
    )
    values.update(overrides)
    return Namespace(**values)


def option(argv: list[str], flag: str) -> str:
    return argv[argv.index(flag) + 1]


class Plan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def jobs(self, experiment="E1", **kw):
        return geo_campaign.build_plan(make_args(self.out, experiment, **kw))

    def find(self, jobs, config, location):
        return next(j for j in jobs if j.config == config and j.location == location)

    def test_e1_counts(self):
        jobs = self.jobs(impls="quic-go,quiche,s2n-quic,aioquic")
        # 구성 4가지 x 사용자 위치 9곳 x 구현체 4개
        self.assertEqual(len(jobs), 4 * 9 * 4)
        # 조건 수: plain 1, near 2(ed25519, rsa), split 2(frost, rsa), replicated 1
        self.assertEqual(sum(len(j.rows) for j in jobs), (1 + 2 + 2 + 1) * 9 * 4)

    def test_plain_uses_run_py_with_l_plus_distance(self):
        job = self.find(self.jobs(), "plain", "Southeast Asia")
        self.assertIn("experiments/run.py", job.argv)
        self.assertEqual(option(job.argv, "--rtts"), "242.5")
        self.assertEqual(option(job.argv, "--delays"), "0")
        self.assertEqual(option(job.argv, "--servers"), "quic-go")
        self.assertEqual(job.rows[0]["predicted_ms"], 242.5)

    def test_plain_at_key_region_is_l(self):
        job = self.find(self.jobs(), "plain", "Canada Central")
        self.assertEqual(option(job.argv, "--rtts"), "20")

    def test_near_uses_run_sign_with_key_distance(self):
        jobs = self.jobs()
        far = self.find(jobs, "near", "Southeast Asia")
        self.assertIn("experiments/run_sign.py", far.argv)
        self.assertEqual(option(far.argv, "--configs"), "plain-ed25519:1:1,plain-rsa:1:1")
        self.assertEqual(option(far.argv, "--rtts"), "222.5")
        self.assertEqual(option(far.argv, "--client-rtt"), "20")
        self.assertEqual(far.rows[0]["predicted_ms"], 242.5)
        home = self.find(jobs, "near", "Canada Central")
        self.assertEqual(option(home.argv, "--rtts"), "2")
        self.assertEqual(home.rows[0]["predicted_ms"], 22.0)

    def test_split_lists_nine_signer_rtts(self):
        job = self.find(self.jobs(), "split", "Germany West Central")
        spec = option(job.argv, "--rtts")
        values = [float(v) for v in spec.split("/")]
        self.assertEqual(len(values), 9)
        self.assertEqual(values[4], 2.0)  # 같은 지역 signer
        self.assertEqual(option(job.argv, "--configs"), "frost:3:9:pre,rsa:3:9")
        self.assertEqual(option(job.argv, "--policies"), "fastest")
        self.assertEqual(option(job.argv, "--transports"), "quic4")
        self.assertEqual(option(job.argv, "--client-rtt"), "20")
        self.assertEqual(job.rows[0]["predicted_ms"], 46.5)

    def test_replicated_k3(self):
        job = self.find(self.jobs(), "replicated", "Southeast Asia")
        self.assertEqual(option(job.argv, "--rtts"), "88")
        self.assertEqual(job.rows[0]["key_places"], "Canada Central+France Central+Korea Central")

    def test_replicated_k9_is_every_region(self):
        jobs = self.jobs(locations="Southeast Asia", replicas="9", configs="replicated", impls="quic-go", runner="local")
        self.assertEqual(len(jobs), 3)  # quic-go의 인증서 종류 셋
        for job in jobs:
            self.assertEqual(option(job.argv, "--rtts"), "20")
            self.assertEqual(job.rows[0]["k"], 9)
            self.assertEqual(job.rows[0]["predicted_ms"], 20.0)
            self.assertEqual(job.directory.parent.parent.name.startswith("replicated_k9_"), True)

    def test_signer_cpus_are_shared_on_small_hosts(self):
        job = self.find(self.jobs(), "split", "East US")
        self.assertEqual(option(job.argv, "--signer-cpu-list"), "0,1,2,3,0,1,2,3,0")
        self.assertEqual(geo_campaign.expand_cpus("0,1,2,3,8,10,11,12,13", 9), "0,1,2,3,8,10,11,12,13")
        self.assertEqual(geo_campaign.expand_cpus("5", 3), "5,5,5")
        with self.assertRaises(ValueError):
            geo_campaign.expand_cpus("", 3)

    def test_cell_names_match_the_runner(self):
        from run_sign import cell_name, parse_config
        job = self.find(self.jobs(), "split", "East US")
        frost = next(r for r in job.rows if r["scheme"] == "frost-pre")
        spec = option(job.argv, "--rtts")
        expected = cell_name(parse_config("frost:3:9:pre"), "fastest", "quic4", spec, 0.0)
        self.assertEqual(Path(frost["cell"]).name, expected)
        plain = self.find(self.jobs(), "plain", "East US").rows[0]
        self.assertEqual(Path(plain["cell"]).name, "quic-go_rtt38_loss0_d0_c1")

    def test_e2_sweeps_t_and_copies(self):
        jobs = self.jobs("E2", locations="East US", signer_counts="9")
        splits = sorted(option(j.argv, "--configs") for j in jobs if j.config == "split")
        self.assertEqual(splits, ["frost:2:9:pre,rsa:2:9", "frost:3:9:pre,rsa:3:9", "frost:4:9:pre,rsa:4:9",
                                  "frost:5:9:pre,rsa:5:9"])
        copies = sorted(option(j.argv, "--rtts") for j in jobs if j.config == "replicated")
        self.assertEqual(len(copies), 2)

    def test_e2_varies_the_number_of_signer_regions(self):
        jobs = [j for j in self.jobs("E2", locations="Southeast Asia") if j.config == "split"]
        configs = sorted(option(j.argv, "--configs").split(",")[0] for j in jobs)
        # n = 9는 t = 2~5, n = 3, 5, 7은 t = 2, 3만
        self.assertEqual(configs, sorted([f"frost:{t}:9:pre" for t in (2, 3, 4, 5)] +
                                         [f"frost:{t}:{n}:pre" for n in (3, 5, 7) for t in (2, 3)]))

    def test_subset_command_places_signers_in_the_chosen_regions(self):
        model = placement.Model(*placement.load_rtt(geo_campaign.DEFAULT_CSV))
        job = next(j for j in self.jobs("E2", locations="Southeast Asia", signer_counts="5")
                   if j.config == "split" and option(j.argv, "--configs").startswith("frost:3:5"))
        regions = model.best_subset(5, 3)
        rtts = [float(v) for v in option(job.argv, "--rtts").split("/")]
        self.assertEqual(len(rtts), 5)
        i = model.index("Southeast Asia")
        self.assertEqual(rtts, [model.distance(i, r) for r in regions])
        self.assertNotIn(2.0, rtts)  # Southeast Asia에는 signer가 없어 2 ms 항목이 없다
        self.assertEqual(option(job.argv, "--configs"), "frost:3:5:pre,rsa:3:5")
        self.assertEqual(option(job.argv, "--signer-cpu-list"), "0,1,2,3,0")
        row = job.rows[0]
        self.assertEqual(row["n"], 5)
        self.assertAlmostEqual(row["predicted_ms"], model.split_subset(3, regions)[i])
        self.assertTrue(job.directory.parent.parent.name.endswith("_n5"))
        self.assertTrue(row["key_places"].startswith("5곳: "))

    def test_n9_keeps_the_old_folder_name(self):
        job = next(j for j in self.jobs("E1", locations="East US") if j.config == "split")
        self.assertEqual(job.directory.parent.parent.name, "split_t3")
        self.assertEqual(job.rows[0]["n"], 9)

    def test_signer_counts_option_for_e1(self):
        jobs = [j for j in self.jobs("E1", locations="East US", signer_counts="5,9") if j.config == "split"]
        self.assertEqual(len(jobs), 2)
        self.assertEqual(sorted(option(j.argv, "--configs") for j in jobs),
                         ["frost:3:5:pre,rsa:3:5", "frost:3:9:pre,rsa:3:9"])

    def test_subset_ts_option(self):
        jobs = [j for j in self.jobs("E2", locations="East US", signer_counts="5", subset_ts="4")
                if j.config == "split"]
        self.assertEqual(sorted(option(j.argv, "--configs") for j in jobs), ["frost:4:5:pre,rsa:4:5"])

    def test_e3_losses_and_spare_signer(self):
        jobs = self.jobs("E3", repeats=1)
        job = self.find(jobs, "split", "Southeast Asia")
        self.assertEqual(option(job.argv, "--configs"), "frost:3:9:pre")
        self.assertEqual(option(job.argv, "--policies"), "fastest,hedge4")
        self.assertEqual(option(job.argv, "--losses"), "0,1,2")
        self.assertEqual(option(job.argv, "--n"), "1000")
        self.assertEqual(len(job.rows), 2 * 3)
        self.assertEqual({r["policy"] for r in job.rows}, {"fastest", "hedge4"})
        self.assertEqual({r["loss_pct"] for r in job.rows}, {0.0, 1.0, 2.0})

    def test_e3_repeats_use_separate_folders(self):
        jobs = self.jobs("E3", locations="Southeast Asia")
        self.assertEqual(len(jobs), 5)
        self.assertEqual(sorted(j.directory.name for j in jobs), [f"run{r}" for r in range(1, 6)])

    def test_e4_concurrency(self):
        jobs = self.jobs("E4", locations="Southeast Asia")
        split = [j for j in jobs if j.config == "split"]
        self.assertEqual(sorted(option(j.argv, "--conc") if "--conc" in j.argv else "1" for j in split), ["1", "10", "100"])
        big = next(j for j in split if "--conc" in j.argv and option(j.argv, "--conc") == "100")
        self.assertEqual(option(big.argv, "--n"), "2000")
        plain = next(j for j in jobs if j.config == "plain")
        self.assertEqual(option(plain.argv, "--concs"), "1,10,100")
        self.assertEqual(len(plain.rows), 3)

    def test_unknown_location_and_config(self):
        with self.assertRaises(KeyError):
            self.jobs(locations="Atlantis")
        with self.assertRaises(ValueError):
            self.jobs(configs="magic")

    def test_prediction_matches_placement(self):
        model = placement.Model(*placement.load_rtt(geo_campaign.DEFAULT_CSV))
        for job in self.jobs():
            if job.config == "split":
                self.assertAlmostEqual(job.rows[0]["predicted_ms"], model.split(3)[model.index(job.location)])


LOCAL = dict(runner="local", server_cpus=None, client_cpus=None, signer_cpu_list=None, signer_cpus=None)


class LocalRunner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def jobs(self, experiment="E1", **kw):
        return geo_campaign.build_plan(make_args(self.out, experiment, **{**LOCAL, **kw}))

    def test_commands_use_run_local(self):
        for job in self.jobs():
            if job.config in ("plain", "replicated"):
                self.assertEqual(job.argv[1:3], ["experiments/run_local.py", "inject"])
            else:
                self.assertEqual(job.argv[1:4], ["experiments/run_local.py", "sign", "handshake"])

    def test_cpu_options_only_when_given(self):
        for job in self.jobs(locations="East US"):
            for flag in ("--server-cpus", "--client-cpus", "--signer-cpu-list", "--signer-cpus"):
                self.assertNotIn(flag, job.argv)
        job = next(j for j in self.jobs(locations="East US", server_cpus="0,1", signer_cpu_list="2,3", signer_cpus=1)
                   if j.config == "split")
        self.assertEqual(option(job.argv, "--server-cpus"), "0,1")
        self.assertEqual(option(job.argv, "--signer-cpu-list"), "2,3,2,3,2,3,2,3,2")
        self.assertEqual(option(job.argv, "--signer-cpus"), "1")
        self.assertNotIn("--client-cpus", job.argv)

    def test_plain_is_measured_once_per_cert_kind(self):
        jobs = [j for j in self.jobs(locations="East US") if j.config == "plain"]
        self.assertEqual(sorted(option(j.argv, "--cert-kind") for j in jobs), ["ed25519", "p256", "rsa"])
        self.assertEqual(sorted(j.directory.parent.parent.name for j in jobs), ["plain_ed25519", "plain_p256", "plain_rsa"])
        self.assertEqual(sorted(j.rows[0]["scheme"] for j in jobs), ["ed25519", "p256", "rsa"])
        # 인증서 폴더도 종류별로 나뉜다. 한 폴더에 두 종류가 섞이면 먼저 만든 것을 다시 쓴다.
        self.assertEqual(len({option(j.argv, "--certs") for j in jobs}), 3)

    def test_replicated_is_measured_once_per_cert_kind(self):
        jobs = [j for j in self.jobs(locations="East US") if j.config == "replicated"]
        self.assertEqual(sorted(option(j.argv, "--cert-kind") for j in jobs), ["ed25519", "p256", "rsa"])

    def test_only_certificate_kinds_the_server_accepts(self):
        expected = {"quic-go": ["ed25519", "p256", "rsa"], "s2n-quic": ["p256", "rsa"], "aioquic": ["p256"],
                    "quiche": ["p256"]}
        for config in ("plain", "replicated"):
            for impl, kinds in expected.items():
                jobs = [j for j in self.jobs(locations="East US", impls=impl) if j.config == config]
                self.assertEqual(sorted(option(j.argv, "--cert-kind") for j in jobs), kinds, (config, impl))
        # 쪼갬과 근처 서버는 구현체와 상관없이 같다. 서명은 signer가 한다.
        for impl in expected:
            self.assertEqual(len([j for j in self.jobs(locations="East US", impls=impl) if j.config in ("near", "split")]), 2)

    def test_e1_condition_count_per_implementation(self):
        counts = {}
        for job in self.jobs(impls="quic-go,s2n-quic,aioquic,quiche"):
            counts[job.impl] = counts.get(job.impl, 0) + len(job.rows)
        # 일반 서버와 복사는 종류마다, 근처 서버와 쪼갬은 둘씩이다. 사용자 위치 9곳.
        self.assertEqual(counts, {"quic-go": 10 * 9, "s2n-quic": 8 * 9, "aioquic": 6 * 9, "quiche": 6 * 9})

    def test_cert_kinds_option(self):
        jobs = [j for j in self.jobs(locations="East US", cert_kinds="rsa") if j.config == "plain"]
        self.assertEqual([option(j.argv, "--cert-kind") for j in jobs], ["rsa"])
        jobs = [j for j in self.jobs(locations="East US", cert_kinds="ed25519", impls="aioquic") if j.config == "plain"]
        self.assertEqual(jobs, [])  # aioquic은 ed25519 인증서를 쓰지 못한다

    def test_docker_plain_is_p256_and_has_no_cert_kind(self):
        jobs = [j for j in geo_campaign.build_plan(make_args(self.out, locations="East US")) if j.config == "plain"]
        self.assertEqual(len(jobs), 1)
        self.assertNotIn("--cert-kind", jobs[0].argv)
        self.assertEqual(jobs[0].rows[0]["scheme"], "p256")
        self.assertEqual(jobs[0].directory.parent.parent.name, "plain")

    def test_docker_gets_cpu_defaults_when_missing(self):
        args = make_args(self.out, locations="East US", server_cpus=None, client_cpus=None, signer_cpu_list=None,
                         signer_cpus=None)
        job = next(j for j in geo_campaign.build_plan(args) if j.config == "split")
        self.assertEqual(option(job.argv, "--server-cpus"), "4,5")
        self.assertEqual(option(job.argv, "--signer-cpu-list"), "0,1,2,3,0,1,2,3,0")

    def test_default_out(self):
        import os
        old = os.environ.pop("QTH_GEO_OUT", None)
        try:
            os.environ["QTH_GEO_OUT"] = "/x/y"
            self.assertEqual(geo_campaign.default_out(), Path("/x/y"))
            del os.environ["QTH_GEO_OUT"]
            got = geo_campaign.default_out()
            self.assertTrue(got == geo_campaign.SERVER_OUT or got == geo_campaign.REPO.parent / "qth-geo-results")
            self.assertFalse(str(got).startswith(str(geo_campaign.REPO) + "/"))
        finally:
            if old is not None:
                os.environ["QTH_GEO_OUT"] = old


class E5(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.jobs = geo_campaign.build_plan(make_args(self.out, "E5"))

    def test_defaults(self):
        self.assertEqual({j.location for j in self.jobs}, {"Southeast Asia", "Germany West Central"})
        self.assertEqual({j.config for j in self.jobs}, {"near", "split"})

    def test_split_stops_the_nearest_signer(self):
        job = next(j for j in self.jobs if j.config == "split" and j.location == "Germany West Central")
        self.assertEqual(option(job.argv, "--events"), "15:stop:5")  # 같은 지역의 signer는 5번
        self.assertEqual(option(job.argv, "--rate"), "20")
        self.assertEqual(option(job.argv, "--n"), "800")
        self.assertEqual(option(job.argv, "--configs"), "frost:3:9:pre,rsa:3:9")
        self.assertEqual(option(job.argv, "--policies"), "fastest,hedge4,first")
        rtts = [float(v) for v in option(job.argv, "--rtts").split("/")]
        self.assertEqual(rtts.index(min(rtts)) + 1, 5)

    def test_split_prediction_after_stop(self):
        model = placement.Model(*placement.load_rtt(geo_campaign.DEFAULT_CSV))
        job = next(j for j in self.jobs if j.config == "split" and j.location == "Germany West Central")
        rows = {(r["scheme"], r["policy"]): r for r in job.rows}
        self.assertEqual(set(rows), {("frost-pre", "fastest"), ("frost-pre", "hedge4"), ("rsa", "fastest"), ("rsa", "first")})
        i = model.index("Germany West Central")
        counts = [1] * 9
        counts[i] = 0
        expected = model.split(3, counts)[i]
        self.assertEqual(expected, 20 + sorted(model.distance(i, j) for j in range(9) if j != i)[2])
        hedge = rows[("frost-pre", "hedge4")]
        self.assertAlmostEqual(float(hedge["predicted_after_ms"]), expected)
        self.assertAlmostEqual(hedge["predicted_ms"], 46.5)
        self.assertEqual(hedge["expect_after"], "성공")
        self.assertEqual(hedge["stop_at_s"], 15)
        self.assertEqual(hedge["stopped"], i + 1)
        # fastest는 멈춘 signer를 계속 골라 실패한다.
        self.assertEqual(rows[("frost-pre", "fastest")]["expect_after"], "실패")
        self.assertEqual(rows[("frost-pre", "fastest")]["predicted_after_ms"], "")

    def test_near_stops_the_key_server(self):
        job = next(j for j in self.jobs if j.config == "near" and j.location == "Southeast Asia")
        self.assertEqual(option(job.argv, "--events"), "15:stop:1")
        self.assertEqual(option(job.argv, "--configs"), "plain-ed25519:1:1,plain-rsa:1:1")
        self.assertTrue(all(r["expect_after"] == "실패" for r in job.rows))

    def test_stop_at_and_rate_options(self):
        jobs = geo_campaign.build_plan(make_args(self.out, "E5", stop_at=30.0, rate=10.0, locations="East US"))
        job = next(j for j in jobs if j.config == "split")
        self.assertEqual(option(job.argv, "--events"), "30:stop:1")
        self.assertEqual(option(job.argv, "--rate"), "10")

    def test_other_experiments_have_no_events(self):
        jobs = geo_campaign.build_plan(make_args(self.out, "E1", locations="East US"))
        self.assertTrue(all("--events" not in j.argv and "--rate" not in j.argv for j in jobs))

    def test_cell_names_match_the_runner(self):
        from run_sign import cell_name, parse_config
        job = next(j for j in self.jobs if j.config == "split")
        first = next(r for r in job.rows if r["policy"] == "first")
        expected = cell_name(parse_config("rsa:3:9"), "first", "quic4", option(job.argv, "--rtts"), 0.0)
        self.assertEqual(Path(first["cell"]).name, expected)


class Cli(unittest.TestCase):
    def test_dry_run_prints_commands_and_writes_predictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, str(EXPERIMENTS / "geo_campaign.py"), "E1", "--dry-run", "--out", tmp, "--impls", "quic-go",
                 "--locations", "Japan East"],
                capture_output=True, text=True, check=True,
            )
            lines = [l for l in result.stdout.splitlines() if not l.startswith("#")]
            self.assertEqual(len(lines), 4)
            self.assertTrue(all(l.startswith("python3 experiments/run") for l in lines))
            with (Path(tmp) / "E1" / "predictions.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 6)
            self.assertEqual({r["location"] for r in rows}, {"Japan East"})
            self.assertTrue((Path(tmp) / "E1" / "commands.sh").exists())


if __name__ == "__main__":
    unittest.main()


class RunJob(unittest.TestCase):
    """run_job의 재측정 상한. 측정 프로세스 대신 짧은 python을 돌리고 방해 판정은 바꿔 끼운다."""

    def setUp(self):
        import geo_quiet
        self.geo_quiet = geo_quiet
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.saved = (geo_quiet.wait_quiet, geo_quiet.Monitor)
        self.addCleanup(lambda: setattr(geo_quiet, "wait_quiet", self.saved[0]))
        self.addCleanup(lambda: setattr(geo_quiet, "Monitor", self.saved[1]))
        self.waits = []
        geo_quiet.wait_quiet = lambda log=print, max_wait_s=0, container_ids=None: self.waits.append(max_wait_s) or 0.0

    def fake_monitor(self, disturbed_attempts):
        """시도 번호가 disturbed_attempts에 있으면 방해받은 것으로 보고하는 Monitor."""
        quiet = self.geo_quiet
        calls = []

        class Fake:
            def __init__(self, roots, container_ids=None):
                calls.append(1)
                self.attempt = len(calls)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def report(self):
                bad = self.attempt in disturbed_attempts
                return quiet.Report(seconds=10, mean_cores=1.1 if bad else 0.2, max_cores=1.3, worst_window=1.2 if bad else 0.3,
                                    disturbed=bad, top="stress", series=[1.1] * 10 if bad else [0.2] * 10)
        quiet.Monitor = Fake

    def job(self):
        directory = self.out / "E1" / "replicated_k9_p256" / "quic-go" / "east-us"
        cell = directory / "quic-go_rtt20_loss0_d0_c1"
        script = f"import pathlib; c = pathlib.Path({str(cell)!r}); c.mkdir(parents=True, exist_ok=True); (c / 'meta.json').write_text('{{}}')"
        return geo_campaign.Job("E1", "replicated", "quic-go", "East US", directory, [sys.executable, "-c", script]), cell

    def args(self, **kw):
        return make_args(self.out, "E1", runner="local", no_quiet=False, **kw)

    def log(self):
        return [json.loads(line) for line in (self.out / "E1" / "campaign-log.jsonl").read_text().splitlines()]

    def test_last_disturbed_result_is_kept_and_marked(self):
        self.fake_monitor({1, 2, 3})
        job, cell = self.job()
        args = self.args(max_attempts=3, max_wait=7.0, accept_disturbed=True, sg_docker=False)
        (self.out / "E1").mkdir(parents=True, exist_ok=True)
        self.assertTrue(geo_campaign.run_job(args, job, self.out / "E1" / "campaign-log.jsonl"))
        self.assertEqual(self.waits, [7.0, 7.0, 7.0])
        # 앞의 두 시도는 disturbed1, disturbed2로 옮기고 마지막 결과는 제자리에 둔다.
        self.assertTrue((job.directory / "disturbed1" / cell.name / "meta.json").exists())
        self.assertTrue((job.directory / "disturbed2" / cell.name / "meta.json").exists())
        self.assertFalse((job.directory / "disturbed3").exists())
        mark = json.loads((job.directory / geo_campaign.DISTURBED_MARK).read_text())
        self.assertEqual((mark["attempt"], mark["others_mean_cores"], mark["top_process"]), (3, 1.1, "stress"))
        self.assertEqual([e["kept_disturbed"] for e in self.log()], [False, False, True])
        self.assertTrue(geo_campaign.job_done(args, job))

    def test_without_accept_the_job_fails_after_the_last_attempt(self):
        self.fake_monitor({1, 2, 3})
        job, cell = self.job()
        args = self.args(max_attempts=3, max_wait=1.0, accept_disturbed=False, sg_docker=False)
        (self.out / "E1").mkdir(parents=True, exist_ok=True)
        self.assertFalse(geo_campaign.run_job(args, job, self.out / "E1" / "campaign-log.jsonl"))
        self.assertFalse(cell.exists())
        self.assertEqual(len(self.log()), 3)

    def test_quiet_second_attempt_stops_retrying(self):
        self.fake_monitor({1})
        job, cell = self.job()
        args = self.args(max_attempts=3, max_wait=1.0, accept_disturbed=True, sg_docker=False)
        (self.out / "E1").mkdir(parents=True, exist_ok=True)
        self.assertTrue(geo_campaign.run_job(args, job, self.out / "E1" / "campaign-log.jsonl"))
        self.assertTrue((cell / "meta.json").exists())
        self.assertFalse((job.directory / geo_campaign.DISTURBED_MARK).exists())
        self.assertEqual(len(self.log()), 2)


class Supplements(Plan):
    def test_e1_with_a_spare_signer_measures_frost_hedge_only(self):
        jobs = [j for j in self.jobs(locations="East US", spares="1", configs="split")]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(option(jobs[0].argv, "--configs"), "frost:3:9:pre")
        self.assertEqual(option(jobs[0].argv, "--policies"), "hedge4")
        self.assertEqual(jobs[0].rows[0]["policy"], "hedge4")

    def test_e1_default_is_unchanged(self):
        job = self.jobs(locations="East US", configs="split")[0]
        self.assertEqual(option(job.argv, "--configs"), "frost:3:9:pre,rsa:3:9")
        self.assertEqual(option(job.argv, "--policies"), "fastest")

    def test_schemes_option_and_l(self):
        jobs = self.jobs(locations="Southeast Asia", configs="plain,split", schemes="frost", l=50.0)
        split = next(j for j in jobs if j.config == "split")
        self.assertEqual(option(split.argv, "--configs"), "frost:3:9:pre")
        self.assertEqual(option(split.argv, "--client-rtt"), "50")
        self.assertEqual(split.rows[0]["predicted_ms"], 50 + 72.0)
        plain = next(j for j in jobs if j.config == "plain")
        self.assertEqual(option(plain.argv, "--rtts"), "272.5")
