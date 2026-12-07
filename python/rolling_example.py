"""A budgeted rolling-horizon B1 example with five caregivers and 25 patients.

Run: python python/rolling_example.py --seconds 3600 --initial-seconds 3300
The total wall-clock budget covers all three optimization calls and state updates.
The immutable benchmark is extended only by deterministic request-release times.
"""
import argparse
import copy
import hashlib
import itertools
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy

from hhcrsp import load_instance, solve, validate, dump
from experiments import familiarity

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = (1/3, 1/3, 1/3, 25, 12, .05)
EPOCHS = (0, 180, 300)


def release_times(ins):
    """Reveal two single-service patients before their windows at each later epoch."""
    singles = [p for p in sorted({o['patient'] for o in ins['ops']})
               if sum(o['patient'] == p for o in ins['ops']) == 1]
    remaining = set(singles)
    release = {i: 0 for i in range(len(ins['ops']))}
    for epoch in EPOCHS[1:]:
        eligible = [i for i, o in enumerate(ins['ops'])
                    if o['patient'] in remaining and o['e'] >= epoch]
        eligible.sort(key=lambda i: (ins['ops'][i]['e'], ins['ops'][i]['patient']))
        if len(eligible) < 2:
            raise ValueError('This example requires two eligible single-service arrivals per epoch.')
        for i in eligible[:2]:
            release[i] = epoch
            remaining.remove(ins['ops'][i]['patient'])
    return release


def extend_feasible(ins, routes, schedule, origins, available, missing, history):
    """Append whole patient bundles, keeping every existing assignment and time.

    This constructive fallback uses only revealed requests. It is not a solver
    warm start. At later epochs all new requests have a single operation, so
    appending cannot alter the timing of an already planned dependency pair.
    """
    routes = copy.deepcopy(routes)
    schedule = {int(i): tuple(x) for i, x in schedule.items()}
    ops, d, k = ins['ops'], ins['d'], ins['k']
    locations, clocks = list(origins), list(available)
    for v, route in enumerate(routes):
        if route:
            i = route[-1]
            locations[v] = ops[i]['patient']
            clocks[v] = schedule[i][1] + ops[i]['duration'][v]
    pairs = {(a, b): (lo, hi) for a, b, lo, hi in ins['pairs']}
    patients = sorted({ops[i]['patient'] for i in missing},
                      key=lambda p: (min(ops[i]['l'] for i in missing if ops[i]['patient'] == p), p))
    for patient in patients:
        bundle = sorted(i for i in missing if ops[i]['patient'] == patient)
        choices = []
        for staff in itertools.product(*(ops[i]['eligible'] for i in bundle)):
            if len(set(staff)) != len(staff):
                continue
            starts = [max(clocks[v] + d[locations[v]][patient], ops[i]['e'])
                      for i, v in zip(bundle, staff)]
            if len(bundle) == 2:
                lo, hi = pairs[tuple(bundle)]
                starts[0] = max(starts[0], starts[1] - hi)
                starts[1] = max(starts[1], starts[0] + lo)
            late = [max(0, t - ops[i]['l']) for i, t in zip(bundle, starts)]
            added_distance = sum(d[locations[v]][patient] + d[patient][0] - d[locations[v]][0]
                                 for v in staff)
            score = (added_distance + sum(late) + max(late, default=0))/3
            score += 25 * sum(1 - history.get((patient, v), 0) for v in staff)
            choices.append((score, staff, starts))
        if not choices:
            raise ValueError(f'No eligible distinct-caregiver assignment for patient {patient}')
        _, staff, starts = min(choices, key=lambda x: (x[0], x[1], x[2]))
        for i, v, t in zip(bundle, staff, starts):
            routes[v].append(i)
            schedule[i] = (v, float(t))
            locations[v] = patient
            clocks[v] = t + ops[i]['duration'][v]
    return dict(routes=routes, schedule=schedule, origins=list(origins), available=list(available))


def solver_budget(remaining, epochs_left, initial_seconds=None):
    """Reserve bookkeeping time and, optionally, prioritize the first call."""
    if initial_seconds is not None:
        return max(0., min(initial_seconds, remaining - 1.))
    return max(0., remaining / epochs_left - 1.)


def run(total_seconds=1800, output=None, initial_seconds=None, solver_log=False):
    if not np.isfinite(total_seconds) or total_seconds <= 0:
        raise ValueError('The total budget must be positive and finite.')
    if initial_seconds is not None and (not np.isfinite(initial_seconds)
                                       or not 0 < initial_seconds < total_seconds):
        raise ValueError('The initial allocation must be positive and below the total budget.')
    input_path = ROOT / 'data/InstanzCPLEX_HCSRP_25_1.txt'
    ins = load_instance(input_path)
    release = release_times(ins)
    history = familiarity(ins, 11)
    origins, available = [0]*ins['k'], [0.]*ins['k']
    committed, prefixes = {}, [[] for _ in range(ins['k'])]
    plan = None
    calls = []
    destination = output or ROOT / f'results/B1_rolling_{total_seconds:g}s.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = dict(instance_name=ins['name'], input_file='data/InstanzCPLEX_HCSRP_25_1.txt',
                  input_sha256=hashlib.sha256(input_path.read_bytes()).hexdigest(), release=release,
                  familiarity=[dict(patient=p, caregiver=v, value=x) for (p, v), x in history.items()],
                  metadata=dict(total_budget_seconds=total_seconds, initial_allocation_seconds=initial_seconds,
                                epochs=list(EPOCHS), seed=11,
                                weights=WEIGHTS, freeze_minutes=0, python=platform.python_version(),
                                scipy=scipy.__version__, numpy=np.__version__, platform=platform.platform(),
                                timestamp_utc=datetime.now(timezone.utc).isoformat(),
                                fallback='Greedy whole-patient append, retaining announced suffixes.',
                                execution='Just-in-time departure. Wait at last patient until next epoch; return to depot after final epoch.'),
                  calls=calls, complete=False)
    start = time.perf_counter()
    for number, epoch in enumerate(EPOCHS):
        new_commitments = []
        if plan is not None:
            suffixes = []
            suffix_schedule = dict(plan['schedule'])
            for v, route in enumerate(plan['routes']):
                loc, finish = origins[v], available[v]
                count = 0
                for i in route:
                    departure = max(finish, plan['schedule'][i][1] - ins['d'][loc][ins['ops'][i]['patient']])
                    if departure >= epoch - 1e-7:
                        break
                    committed[i] = plan['schedule'][i]
                    new_commitments.append(i)
                    prefixes[v].append(i)
                    suffix_schedule.pop(i)
                    loc = ins['ops'][i]['patient']
                    finish = plan['schedule'][i][1] + ins['ops'][i]['duration'][v]
                    count += 1
                origins[v], available[v] = loc, max(epoch, finish)
                suffixes.append(route[count:])
        else:
            suffixes, suffix_schedule = [[] for _ in range(ins['k'])], {}
        active = [i for i in release if release[i] <= epoch and i not in committed]
        previous = dict(suffix_schedule)
        missing = [i for i in active if i not in previous]
        fallback = extend_feasible(ins, suffixes, suffix_schedule, origins, available, missing, history)
        fallback['metrics'] = validate(ins, fallback, active=active, completed=committed,
                                       history=history, previous=previous)
        fallback.update(validated=True, objective=float(np.dot(WEIGHTS, fallback['metrics'])))
        remaining = max(0., total_seconds - (time.perf_counter() - start))
        limit = solver_budget(remaining, len(EPOCHS)-number, initial_seconds if number == 0 else None)
        print(f'Epoch {epoch}: {len(active)} residual operations, {len(committed)} committed. '
              f'Solver limit {limit:.2f} s. Validated fallback {fallback["objective"]:.3f}.', flush=True)
        checkpoint = dict(epoch=epoch, active=active, revealed=sorted(i for i in release if release[i] <= epoch),
                          new_requests=missing, committed=copy.deepcopy(committed),
                          newly_committed=new_commitments, origins=list(origins), available=list(available),
                          previous=previous, requested_limit_seconds=limit, fallback=fallback,
                          fallback_objective=fallback['objective'])
        result['pending_call'] = checkpoint
        dump(destination, result)
        if limit > .01:
            candidate = solve(ins, active=active, origins=origins, available=available, history=history,
                              previous=previous, completed=committed, weights=WEIGHTS, limit=limit,
                              solver_log=solver_log)
        else:
            candidate = dict(status=1, validated=False, seconds=0, message='Total budget exhausted')
        use_candidate = candidate['validated'] and candidate['objective'] <= fallback['objective'] + 1e-6
        plan = copy.deepcopy(candidate if use_candidate else fallback)
        plan['schedule'] = {int(i): tuple(x) for i, x in plan['schedule'].items()}
        measured = validate(ins, plan, active=active, completed=committed, history=history, previous=previous)
        np.testing.assert_allclose(measured, plan['metrics'], atol=2e-4, rtol=0)
        objective = float(np.dot(WEIGHTS, measured))
        bound = candidate.get('lower_bound')
        gap = max(0., (objective-bound)/abs(objective)) if bound is not None and objective else None
        complete_plan = dict(routes=[prefixes[v]+plan['routes'][v] for v in range(ins['k'])],
                             schedule={**committed, **plan['schedule']}, origins=[0]*ins['k'], available=[0.]*ins['k'])
        complete_plan['metrics'] = validate(ins, complete_plan, active=checkpoint['revealed'], history=history)
        for i, (_, t) in complete_plan['schedule'].items():
            assert t + 2e-4 >= release[i]
        complete_plan['validated'] = True
        checkpoint.update(candidate=candidate, selected='optimizer' if use_candidate else 'fallback',
                          selected_objective=objective, lower_bound=bound, selected_gap=gap,
                          solution=plan, complete_plan=complete_plan,
                          wall_elapsed_seconds=time.perf_counter()-start)
        calls.append(checkpoint)
        result.pop('pending_call', None)
        dump(destination, result)
        print(f'Epoch {epoch}: selected {checkpoint["selected"]}, objective {objective:.3f}, '
              f'gap {gap}, elapsed {checkpoint["wall_elapsed_seconds"]:.2f} s.', flush=True)
    final = calls[-1]['complete_plan']
    validate(ins, final, history=history)
    result.update(complete=True, final=final, wall_seconds=time.perf_counter()-start,
                  solver_seconds=sum(c['candidate'].get('seconds', 0) for c in calls),
                  assignment_revisions=sum(c['solution']['metrics'][4] for c in calls),
                  time_revisions_minutes=sum(c['solution']['metrics'][5] for c in calls))
    dump(destination, result)
    print(f'Complete: {len(final["schedule"])} operations served. Metrics {final["metrics"]}. '
          f'Wall time {result["wall_seconds"]:.2f} s. Saved {destination}', flush=True)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=float, default=1800)
    parser.add_argument('--initial-seconds', type=float,
                        help='First-stage solver allocation. Later epochs share the remaining total budget.')
    parser.add_argument('--solver-log', action='store_true', help='Print HiGHS progress.')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    run(args.seconds, args.output, args.initial_seconds, args.solver_log)
