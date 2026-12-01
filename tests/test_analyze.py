"""analyze.py의 백분위수를 고정한다. 결과 문서의 중앙값, p95, p99가 이 정의(nearest-rank)로 계산되었다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "analysis"))

import analyze  # noqa: E402


class PercentileTest(unittest.TestCase):
    def test_nearest_rank(self):
        values = [5.0, 1.0, 4.0, 2.0, 3.0]
        self.assertEqual(analyze.percentile(values, 50), 3.0)
        self.assertEqual(analyze.percentile(values, 0), 1.0)
        self.assertEqual(analyze.percentile(values, 100), 5.0)

    def test_even_count_takes_the_lower_middle(self):
        # 사이 값을 보간하지 않는다(statistics.median이면 2.5).
        self.assertEqual(analyze.percentile([1.0, 2.0, 3.0, 4.0], 50), 2.0)

    def test_p99_of_two_hundred(self):
        values = list(range(1, 201))
        self.assertEqual(analyze.percentile(values, 99), 198)
        self.assertEqual(analyze.percentile(values, 95), 190)


if __name__ == "__main__":
    unittest.main()
