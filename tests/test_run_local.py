"""run_local.py의 CPU 표기, 옵션의 기본값, 결과 meta를 시험한다. 프로그램은 띄우지 않는다."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))

import run_local  # noqa: E402


class CPUSpecTest(unittest.TestCase):
    def test_lists_and_ranges(self):
        self.assertEqual(run_local.parse_cpus("0,1,2"), [0, 1, 2])
        self.assertEqual(run_local.parse_cpus("0-3"), [0, 1, 2, 3])
        self.assertEqual(run_local.parse_cpus("8,10-12"), [8, 10, 11, 12])
        self.assertEqual(run_local.parse_cpus(""), [])


class DefaultsTest(unittest.TestCase):
    """서명 다듬기 옵션은 주지 않으면 꺼져 있고, meta에도 남지 않는다."""

    def parse(self, *argv):
        return run_local.build_parser().parse_args(["sign", "handshake", "--out", "/tmp/unused", "--configs", "rsa:2:3", *argv])

    def test_tuning_options_are_off(self):
        args = self.parse()
        self.assertEqual(args.signer_flags, "")
        self.assertEqual(args.coordinator_flags, "")
        self.assertFalse(args.signer_cpu_out)

    def test_meta_keeps_flags_only_when_given(self):
        config = {"scheme": "rsa", "t": 2, "n": 3}
        args = self.parse()
        meta = run_local.local_meta(args, config, "fastest", "quic", [5.0] * 3, 0.0)
        self.assertNotIn("signer_flags", meta)
        self.assertNotIn("coordinator_flags", meta)
        args = self.parse("--signer-flags=-rsa-blinding=false", "--coordinator-flags=-avoid-misses 2")
        meta = run_local.local_meta(args, config, "fastest", "quic", [5.0] * 3, 0.0)
        self.assertEqual(meta["signer_flags"], "-rsa-blinding=false")
        self.assertEqual(meta["coordinator_flags"], "-avoid-misses 2")


class SignerCPUTest(unittest.TestCase):
    def test_collects_what_signers_wrote(self):
        with tempfile.TemporaryDirectory() as tmp:
            cell = Path(tmp)
            meta = {}
            run_local.collect_signer_cpu(cell, meta)  # no signers folder
            self.assertNotIn("signer_cpu", meta)
            (cell / "signers").mkdir()
            for i in (1, 2):
                (cell / "signers" / f"signer-{i}.cpu.json").write_text(json.dumps({"user_ns": i, "sys_ns": 0, "requests": 10}))
            run_local.collect_signer_cpu(cell, meta)
            self.assertEqual(sorted(meta["signer_cpu"]), ["signer-1", "signer-2"])
            self.assertEqual(meta["signer_cpu"]["signer-2"]["user_ns"], 2)


if __name__ == "__main__":
    unittest.main()
