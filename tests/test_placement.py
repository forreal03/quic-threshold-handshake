"""placement.py의 단위 시험. Azure 자료에서 계획서의 계산값이 나오는지 본다."""

import io
import sys
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HARNESS))

import placement  # noqa: E402

AZURE = HARNESS.parent / "data" / "geo" / "rtt_azure.csv"


def r1(x: float) -> float:
    return round(x, 1)


class AzureValues(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = placement.Model(*placement.load_rtt(AZURE))
        cls.names = cls.model.names

    def stats(self, times):
        return r1(placement.mean(times)), r1(max(times))

    def test_best_key_is_canada_central(self):
        self.assertEqual(self.names[self.model.best_key()], "Canada Central")

    def test_plain(self):
        self.assertEqual(self.stats(self.model.plain(self.model.best_key())), (121.1, 242.5))

    def test_near(self):
        self.assertEqual(self.stats(self.model.near(self.model.best_key())), (121.3, 242.5))

    def test_split(self):
        expected = {2: (50.1, 88.0), 3: (74.7, 92.0), 4: (118.8, 182.0), 5: (138.7, 202.0)}
        for t, value in expected.items():
            with self.subTest(t=t):
                self.assertEqual(self.stats(self.model.split(t)), value)

    def test_split_t3_per_location(self):
        expected = {
            "East US": 92.0, "West US 2": 92.0, "Canada Central": 84.0, "North Europe": 46.5,
            "Germany West Central": 46.5, "France Central": 39.5, "Japan East": 92.0,
            "Korea Central": 88.0, "Southeast Asia": 92.0,
        }
        times = self.model.split(3)
        self.assertEqual({n: r1(v) for n, v in zip(self.names, times)}, expected)

    def test_replicas_one_per_continent(self):
        keys = self.model.best_replicas(3)
        self.assertEqual([self.names[k] for k in keys], ["Canada Central", "France Central", "Korea Central"])
        self.assertEqual(self.stats(self.model.replicate(keys)), (43.4, 88.0))

    def test_replicas_beyond_continents_use_best_subset(self):
        # 대륙이 셋이라 k > 3이면 대륙 제약 없이 지역 부분집합에서 고른다.
        nine = self.model.best_replicas(9)
        self.assertEqual(nine, tuple(range(9)))
        self.assertTrue(all(v == 20.0 for v in self.model.replicate(nine)))
        for k in (4, 5, 7):
            with self.subTest(k=k):
                keys = self.model.best_replicas(k)
                self.assertEqual(len(keys), k)
                # 복사를 늘리면 평균이 늘지 않는다.
                self.assertLessEqual(self.stats(self.model.replicate(keys))[0],
                                     self.stats(self.model.replicate(self.model.best_replicas(3)))[0])
        with self.assertRaises(ValueError):
            self.model.best_replicas(10)
        with self.assertRaises(ValueError):
            self.model.best_replicas(0)

    def test_replicas_of_one_is_best_key(self):
        self.assertEqual(self.model.best_replicas(1), (self.model.best_key(),))

    def test_user_at_key_region(self):
        canada = self.names.index("Canada Central")
        self.assertEqual(self.model.plain(canada)[canada], 20.0)
        self.assertEqual(self.model.near(canada)[canada], 22.0)

    def test_same_region_distance_enters_split_list(self):
        # 지역마다 한 조각이면 t=1은 같은 지역의 2 ms다.
        self.assertTrue(all(v == 22.0 for v in self.model.split(1)))


class Sweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = placement.Model(*placement.load_rtt(AZURE))

    def test_feasible(self):
        self.assertTrue(placement.feasible((1,) * 9, 2))
        self.assertFalse(placement.feasible((2, 1, 1, 1, 1, 1, 1, 1, 0), 2))  # 한 지역이 t개를 가짐
        self.assertFalse(placement.feasible((2, 2, 0), 3))  # 한 지역이 멈추면 2개만 남음
        self.assertTrue(placement.feasible((2, 2, 2), 3))

    def test_compositions_count(self):
        self.assertEqual(sum(1 for _ in placement.compositions(4, 3)), 15)  # C(6,2)

    def test_sweep_matches_one_per_region_for_t2(self):
        rows = placement.sweep(self.model, 9, [2])
        self.assertEqual(rows[0]["배치 수"], 1)
        self.assertEqual(r1(rows[0]["평균"]), 50.1)

    def test_sweep_never_worse_than_one_per_region(self):
        for row in placement.sweep(self.model, 9, [3, 4, 5]):
            self.assertLessEqual(row["평균"], row["지역마다 한 조각"] + 1e-9)
            self.assertTrue(placement.feasible(row["배치"], row["t"]))

    def test_sweep_agrees_with_split_for_given_counts(self):
        row = placement.sweep(self.model, 9, [3])[0]
        self.assertAlmostEqual(placement.mean(self.model.split(3, list(row["배치"]))), row["평균"])

    def test_outputs(self):
        rows = placement.sweep(self.model, 9, [2, 3])
        buf = io.StringIO()
        placement.sweep_csv(self.model, rows, buf)
        self.assertEqual(buf.getvalue().splitlines()[0].split(",")[:3], ["t", "n", "placements"])
        self.assertIn("| t |", placement.sweep_markdown(self.model, rows))

    def test_infeasible_t(self):
        self.assertEqual(placement.sweep(self.model, 3, [3])[0]["배치 수"], 0)


class Subsets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = placement.Model(*placement.load_rtt(AZURE))

    def test_all_regions_equals_one_per_region(self):
        for t in (2, 3):
            self.assertEqual(self.model.best_subset(9, t), tuple(range(9)))
            self.assertEqual(self.model.split_subset(t, tuple(range(9))), self.model.split(t))

    def test_table_values(self):
        rows = {(r["n"], r["t"]): r for r in placement.subset_rows(self.model, [3, 5, 7, 9], [2, 3])}
        self.assertEqual(len(rows), 8)
        expected = {(3, 2): (123.1, 242.5), (3, 3): (138.8, 259.5), (5, 2): (69.5, 120.5), (5, 3): (128.3, 204.5),
                    (7, 2): (51.3, 92.0), (7, 3): (85.0, 144.0), (9, 2): (50.1, 88.0), (9, 3): (74.7, 92.0)}
        for key, value in expected.items():
            self.assertEqual((r1(rows[key]["평균"]), r1(rows[key]["최댓값"])), value, key)

    def test_chosen_subset_is_optimal_by_brute_force(self):
        import itertools
        n, t = 4, 2
        best = min(placement.mean(self.model.split_subset(t, c)) for c in itertools.combinations(range(9), n))
        chosen = self.model.best_subset(n, t)
        self.assertAlmostEqual(placement.mean(self.model.split_subset(t, chosen)), best)
        self.assertEqual(len(chosen), n)

    def test_no_same_region_entry_without_a_signer(self):
        # East US에 signer가 없으면 East US 사용자의 가장 가까운 signer는 2 ms가 아니다.
        times = self.model.split_subset(1, (1, 2))
        self.assertEqual(times[0], 20 + 18)  # Canada Central까지 18 ms
        self.assertEqual(times[2], 22.0)

    def test_infeasible(self):
        with self.assertRaises(ValueError):
            self.model.best_subset(2, 3)

    def test_outputs(self):
        rows = placement.subset_rows(self.model, [3], [2, 3])
        buf = io.StringIO()
        placement.subset_csv(self.model, rows, buf)
        self.assertEqual(buf.getvalue().splitlines()[0].split(",")[:3], ["n", "t", "regions"])
        self.assertIn("| n | t |", placement.subset_markdown(self.model, rows))
        self.assertEqual(len(placement.subset_rows(self.model, [3], [4])), 0)  # t > n은 건너뛴다


class RequestShares(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = placement.Model(*placement.load_rtt(AZURE))

    def test_each_handshake_asks_t_signers(self):
        for t in (2, 3, 4, 5):
            self.assertEqual(sum(self.model.request_shares(t)), 9 * t)

    def test_t2_values(self):
        counts = self.model.request_shares(2)
        self.assertEqual(counts, [2, 1, 3, 1, 2, 3, 2, 3, 1])
        rows = placement.load_rows_table(self.model, [2, 3])
        self.assertEqual((rows[0]["최대"], rows[0]["최소"]), (3, 1))
        self.assertEqual(placement.ratio_text(rows[0]), "3.0")

    def test_t3_is_even(self):
        self.assertEqual(self.model.request_shares(3), [3] * 9)

    def test_every_signer_gets_some_request(self):
        for t in (2, 3, 4, 5):
            counts = self.model.request_shares(t)
            self.assertGreaterEqual(min(counts), 1)

    def test_outputs(self):
        rows = placement.load_rows_table(self.model, [2, 3, 4, 5])
        buf = io.StringIO()
        placement.load_csv(self.model, rows, buf)
        self.assertEqual(len(buf.getvalue().splitlines()), 5)
        self.assertIn("가장 많이 받는", placement.load_markdown(self.model, rows))
        self.assertEqual(placement.ratio_text({"최대": 3, "최소": 0}).split()[0], "무한대")


class Loader(unittest.TestCase):
    def test_reject_mismatched_order(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "bad.csv"
            path.write_text("region,A,B\nB,0,1\nA,1,0\n")
            with self.assertRaises(ValueError):
                placement.load_rtt(path)


if __name__ == "__main__":
    unittest.main()
