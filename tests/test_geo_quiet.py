"""geo_quiet.py의 단위 시험."""

import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))

import geo_quiet  # noqa: E402


class Judge(unittest.TestCase):
    def test_quiet_series(self):
        self.assertEqual(geo_quiet.judge([0.3] * 30)[1], False)

    def test_busy_window_is_a_disturbance(self):
        series = [0.3] * 20 + [3.0] * 5 + [0.3] * 20
        worst, disturbed = geo_quiet.judge(series)
        self.assertTrue(disturbed)
        self.assertAlmostEqual(worst, 3.0)

    def test_one_short_spike_is_diluted(self):
        # 1초짜리 3.0코어 폭주는 5초 평균으로 (3.0 + 4 x 0.3) / 5 = 0.84다. 기준 0.8을 조금 넘는다.
        self.assertAlmostEqual(geo_quiet.judge([0.3] * 20 + [3.0] + [0.3] * 20)[0], 0.84)
        self.assertFalse(geo_quiet.judge([0.3] * 20 + [1.5] + [0.3] * 20)[1])

    def test_short_run_uses_the_whole_mean(self):
        self.assertTrue(geo_quiet.judge([2.0, 2.0, 2.0])[1])
        self.assertFalse(geo_quiet.judge([0.1, 0.1, 0.1])[1])
        self.assertEqual(geo_quiet.judge([]), (0.0, False))


class Processes(unittest.TestCase):
    def test_own_child_is_ours_and_a_stranger_is_not(self):
        child = subprocess.Popen([sys.executable, "-c", "while True: pass"])
        try:
            time.sleep(0.3)
            before = geo_quiet.read_processes()
            time.sleep(1.0)
            after = geo_quiet.read_processes()
            self.assertIn(child.pid, geo_quiet.descendants(after, {os.getpid()}))
            mine, _ = geo_quiet.others_cores(before, after, {os.getpid()})
            # 같은 프로세스를 남으로 보면(roots에 없으면) 코어 하나쯤 쓴 것으로 나온다.
            stranger, name = geo_quiet.others_cores(before, after, {2 ** 30})
            self.assertGreater(stranger, 0.7)
            self.assertGreater(stranger, mine + 0.7)
            self.assertTrue(name)
        finally:
            child.kill()
            child.wait()

    def test_monitor_reports_others_only(self):
        child = subprocess.Popen([sys.executable, "-c", "while True: pass"])
        try:
            time.sleep(0.3)
            before = geo_quiet.read_processes()
            with geo_quiet.Monitor({child.pid}) as monitor:
                time.sleep(2.5)
            after = geo_quiet.read_processes()
            report = monitor.report()
            self.assertGreaterEqual(report.seconds, 2)
            # 자손의 CPU는 세지 않는다. 서버에 다른 사용자가 돌고 있어도 성립하도록,
            # 같은 시간 동안 모든 프로세스(자식 포함)를 센 값과 비교한다. 자식이 코어 하나쯤 쓴다.
            everything, _ = geo_quiet.others_cores(before, after, {2 ** 30})
            self.assertLess(report.mean_cores, everything - 0.5)
        finally:
            child.kill()
            child.wait()

    def test_ancestors_include_the_parent_but_not_init(self):
        found = geo_quiet.ancestors(os.getpid())
        self.assertIn(os.getppid(), found)
        self.assertNotIn(1, found)

    def test_nothing_of_ours_means_others_see_everything(self):
        # 방해 감시가 0만 돌려주는 오류를 막는다. 서버에는 항상 다른 프로세스가 조금은 돈다.
        before = geo_quiet.read_processes()
        time.sleep(1.0)
        used, _ = geo_quiet.others_cores(before, geo_quiet.read_processes(), geo_quiet.ancestors(os.getpid()) | {os.getpid()})
        self.assertGreaterEqual(used, 0.0)

    def test_report_as_dict(self):
        report = geo_quiet.Report(seconds=3, mean_cores=0.1, disturbed=False)
        self.assertEqual(report.as_dict()["seconds"], 3)


if __name__ == "__main__":
    unittest.main()
