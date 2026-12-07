"""Failure recovery and information boundaries in the larger rolling example."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import rolling_example
from hhcrsp import load_instance, validate


class RollingExampleChecks(unittest.TestCase):
    def test_initial_priority_leaves_remaining_budget_for_replanning(self):
        self.assertEqual(rolling_example.solver_budget(3600, 3, 3300), 3300)
        self.assertEqual(rolling_example.solver_budget(300, 2), 149)
        self.assertEqual(rolling_example.solver_budget(250, 1), 249)
        self.assertEqual(rolling_example.solver_budget(.5, 1), 0)
        self.assertEqual(rolling_example.solver_budget(10, 3, 3300), 9)
        with self.assertRaises(ValueError):
            rolling_example.run(3600, initial_seconds=3600)

    def test_arrivals_are_single_services_revealed_before_opening(self):
        ins = load_instance(rolling_example.ROOT/'data/InstanzCPLEX_HCSRP_25_1.txt')
        release = rolling_example.release_times(ins)
        self.assertEqual(sum(t == 180 for t in release.values()), 2)
        self.assertEqual(sum(t == 300 for t in release.values()), 2)
        for i, t in release.items():
            if t:
                self.assertLessEqual(t, ins['ops'][i]['e'])
                self.assertFalse(any(i in pair[:2] for pair in ins['pairs']))

    def test_no_solver_incumbent_preserves_feasible_service_and_commitments(self):
        failure = dict(validated=False, status=1, seconds=0, message='No incumbent in test')
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(rolling_example, 'solve', return_value=failure):
                result = rolling_example.run(30, Path(folder)/'result.json')
        self.assertTrue(result['complete'])
        self.assertEqual(len(result['final']['schedule']), 33)
        ins = load_instance(rolling_example.ROOT/'data/InstanzCPLEX_HCSRP_25_1.txt')
        validate(ins, result['final'])
        for call in result['calls']:
            self.assertEqual(call['selected'], 'fallback')
            self.assertEqual(set(call['revealed']), set(call['complete_plan']['schedule']))
            for i, assignment in call['committed'].items():
                self.assertEqual(tuple(assignment), tuple(call['complete_plan']['schedule'][i]))
            for i, (_, start) in call['complete_plan']['schedule'].items():
                self.assertGreaterEqual(start+2e-4, result['release'][i])


if __name__ == '__main__':
    unittest.main()
