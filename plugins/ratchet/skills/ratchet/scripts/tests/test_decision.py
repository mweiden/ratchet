import unittest

from . import _path  # noqa: F401

from decision import classify, evaluate_stop, is_improvement, threshold_met


class TestImprovement(unittest.TestCase):
    def test_no_baseline(self):
        self.assertTrue(is_improvement(0.0, None, "max", 0.0))
        self.assertTrue(is_improvement(0.0, None, "min", 0.0))

    def test_max_strict(self):
        self.assertTrue(is_improvement(1.1, 1.0, "max", 0.0))
        self.assertFalse(is_improvement(1.0, 1.0, "max", 0.0))
        self.assertFalse(is_improvement(0.9, 1.0, "max", 0.0))

    def test_min_strict(self):
        self.assertTrue(is_improvement(0.9, 1.0, "min", 0.0))
        self.assertFalse(is_improvement(1.0, 1.0, "min", 0.0))
        self.assertFalse(is_improvement(1.1, 1.0, "min", 0.0))

    def test_min_improvement_threshold_max(self):
        self.assertFalse(is_improvement(1.05, 1.0, "max", 0.1))
        self.assertTrue(is_improvement(1.2, 1.0, "max", 0.1))

    def test_min_improvement_threshold_min(self):
        self.assertFalse(is_improvement(0.95, 1.0, "min", 0.1))
        self.assertTrue(is_improvement(0.8, 1.0, "min", 0.1))


class TestClassify(unittest.TestCase):
    def test_first_iteration_is_improve(self):
        self.assertEqual(classify(0.5, None, "max", 0.0), "improve")

    def test_max_regress(self):
        self.assertEqual(classify(0.4, 0.5, "max", 0.0), "regress")

    def test_max_no_change(self):
        self.assertEqual(classify(0.5, 0.5, "max", 0.0), "no-change")

    def test_max_within_min_improvement_is_no_change(self):
        self.assertEqual(classify(0.51, 0.5, "max", 0.05), "no-change")

    def test_min_regress(self):
        self.assertEqual(classify(0.6, 0.5, "min", 0.0), "regress")

    def test_min_no_change(self):
        self.assertEqual(classify(0.5, 0.5, "min", 0.0), "no-change")


class TestThreshold(unittest.TestCase):
    def test_no_threshold(self):
        self.assertFalse(threshold_met(1.0, None, "max"))

    def test_max(self):
        self.assertTrue(threshold_met(1.0, 0.9, "max"))
        self.assertFalse(threshold_met(0.8, 0.9, "max"))

    def test_min(self):
        self.assertTrue(threshold_met(0.5, 1.0, "min"))
        self.assertFalse(threshold_met(1.5, 1.0, "min"))


class TestEvaluateStop(unittest.TestCase):
    def _eval(self, **overrides):
        base = dict(
            iteration=1,
            iterations_cap=20,
            best_score=0.5,
            threshold=None,
            direction="max",
            consecutive_crashes=0,
            max_consecutive_crashes=3,
            consecutive_no_improvement=0,
            patience=0,
        )
        base.update(overrides)
        return evaluate_stop(**base)

    def test_keep_going(self):
        v = self._eval()
        self.assertFalse(v.should_stop)
        self.assertIsNone(v.stop_reason)

    def test_threshold_met_max(self):
        v = self._eval(best_score=0.95, threshold=0.9, direction="max")
        self.assertTrue(v.should_stop)
        self.assertEqual(v.stop_reason, "threshold-met")

    def test_threshold_met_min(self):
        v = self._eval(best_score=0.05, threshold=0.1, direction="min")
        self.assertTrue(v.should_stop)
        self.assertEqual(v.stop_reason, "threshold-met")

    def test_threshold_not_met_under_target(self):
        v = self._eval(best_score=0.5, threshold=0.9, direction="max")
        self.assertFalse(v.should_stop)

    def test_crash_budget_exhausted(self):
        v = self._eval(consecutive_crashes=3, max_consecutive_crashes=3)
        self.assertTrue(v.should_stop)
        self.assertEqual(v.stop_reason, "crash-budget-exceeded")

    def test_patience_exhausted(self):
        v = self._eval(patience=5, consecutive_no_improvement=5)
        self.assertTrue(v.should_stop)
        self.assertEqual(v.stop_reason, "patience-exhausted")

    def test_patience_zero_disabled(self):
        v = self._eval(patience=0, consecutive_no_improvement=999)
        self.assertFalse(v.should_stop)

    def test_max_iterations(self):
        v = self._eval(iteration=20, iterations_cap=20)
        self.assertTrue(v.should_stop)
        self.assertEqual(v.stop_reason, "max-iterations")

    def test_threshold_priority(self):
        v = self._eval(
            iteration=20,
            iterations_cap=20,
            best_score=0.95,
            threshold=0.9,
            direction="max",
        )
        self.assertEqual(v.stop_reason, "threshold-met")


if __name__ == "__main__":
    unittest.main()
