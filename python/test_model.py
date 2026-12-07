"""Regression checks for the scientific invariants (python -m unittest discover -s python)."""
import unittest
from pathlib import Path
from copy import deepcopy
from hhcrsp import solve, load_instance, validate
ROOT=Path(__file__).resolve().parents[1]


class ScientificChecks(unittest.TestCase):
    def fixture(self):
        return dict(k=2,d=[[0,2],[2,0]],pairs=[(0,1,10,20)],ops=[
            dict(patient=1,service=0,e=0,l=1,duration=[3,3],eligible=[0,1]),
            dict(patient=1,service=1,e=0,l=1,duration=[3,3],eligible=[0,1])])
    def test_soft_deadlines_and_distinct_caregivers(self):
        ins=self.fixture(); ans=solve(ins,limit=5)
        self.assertTrue(ans['validated']); self.assertGreater(ans['metrics'][1],0)
        self.assertNotEqual(ans['schedule'][0][0],ans['schedule'][1][0])
    def test_cross_epoch_dependency(self):
        ins=self.fixture(); ans=solve(ins,active=[1],available=[8,8],completed={0:(0,2)},limit=5)
        self.assertTrue(ans['validated']); self.assertEqual(ans['schedule'][1][0],1)
        self.assertGreaterEqual(ans['schedule'][1][1]+1e-5,12)
        self.assertLessEqual(ans['schedule'][1][1],22+1e-5)
    def test_missed_hard_lag_infeasible(self):
        ans=solve(self.fixture(),active=[1],available=[30,30],completed={0:(0,2)},limit=5)
        self.assertFalse(ans['validated']); self.assertEqual(ans['status'],2)
    def test_frozen_schedule(self):
        fixed={0:(0,7),1:(1,18)}; ans=solve(self.fixture(),fixed=fixed,limit=5)
        self.assertTrue(ans['validated'])
        for i,(_,t) in fixed.items(): self.assertAlmostEqual(ans['schedule'][i][1],t)
    def test_validator_rejects_wrong_coverage(self):
        ins=self.fixture(); ans=solve(ins,limit=5); bad=deepcopy(ans)
        bad['routes'][0].append(bad['routes'][1][0])
        with self.assertRaises(AssertionError): validate(ins,bad)
    def test_zero_tardiness_weight_reports_actual_lateness(self):
        ans=solve(self.fixture(),weights=(1,0,0,0,0,0),limit=5)
        actual=sum(max(0,t-1) for v,t in ans['schedule'].values())
        self.assertAlmostEqual(ans['metrics'][1],actual)
    def test_published_A1(self):
        ins=load_instance(ROOT/'data'/'InstanzCPLEX_HCSRP_10_1.txt'); ans=solve(ins,limit=20)
        self.assertTrue(ans['validated']); self.assertAlmostEqual(round(sum(ans['metrics'][:3])/3,1),218.2)
    def test_chebyshev_allows_negative_achievement(self):
        ans=solve(self.fixture(),weights=(1,1,1,1,1,1),mode='chebyshev',
                  aspiration=[1000]*6,reservation=[2000]*6,limit=5)
        self.assertTrue(ans['validated']); self.assertLess(ans['objective'],0)

    def test_incumbent_bound_preserves_optimum_and_late_starts(self):
        ins=self.fixture(); original=solve(ins,limit=5)
        bounded=solve(ins,limit=5,baseline_cutoff=original['objective'])
        self.assertTrue(bounded['validated'])
        self.assertAlmostEqual(bounded['objective'],original['objective'],places=5)
        self.assertGreater(bounded['metrics'][1],0)

    def test_impossible_objective_cutoff_is_rejected_by_model(self):
        ans=solve(self.fixture(),limit=5,baseline_cutoff=1)
        self.assertFalse(ans['validated']); self.assertEqual(ans['status'],2)

    def test_baseline_cutoff_cannot_be_used_with_other_objectives(self):
        with self.assertRaises(ValueError):
            solve(self.fixture(),weights=(1,0,0,0,0,0),baseline_cutoff=100)


if __name__=='__main__': unittest.main()
