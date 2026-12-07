"""Illustrative Pareto navigation via SciPy/HiGHS MILP. Not an HHCRSP solver.
The binary variables select one of four hypothetical objective vectors.
Run: python pareto_demo.py --out results
"""
import argparse
import csv
from pathlib import Path
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint

F = np.array([[100, 60], [120, 45], [135, 15], [170, 0]], dtype=float)
NAMES = np.array(list('ABCD'))


def chebyshev(asp=(100, 0), reservation=(170, 60), weights=(.65, .35), rho=.001):
    """Select a candidate using a signed augmented achievement function."""
    a, b, w = map(lambda x: np.asarray(x, dtype=float), (asp, reservation, weights))
    if np.any(b <= a) or np.any(w <= 0) or rho <= 0:
        raise ValueError('Need reservation > aspiration, positive weights and rho')
    G = (F-a)*w/(b-a)
    # z in {0,1}^4; eta unrestricted, since all aspirations may be exceeded.
    A = np.vstack([np.r_[np.ones(len(F)), 0], np.column_stack([G.T, -np.ones(2)])])
    result = milp(np.r_[rho*G.sum(axis=1), 1], integrality=[1]*len(F)+[0],
                  bounds=Bounds(np.r_[np.zeros(len(F)), -np.inf], np.r_[np.ones(len(F)), np.inf]),
                  constraints=LinearConstraint(A, [1,-np.inf,-np.inf], [1,0,0]))
    if not result.success:
        raise RuntimeError(result.message)
    i = int(np.argmax(result.x[:-1]))
    scores = G.max(axis=1)+rho*G.sum(axis=1)
    assert np.isclose(scores[i], scores.min())
    return i, float(result.fun)


def epsilon(bound):
    """Minimize travel under tardiness bound, then minimize tardiness on ties."""
    constraints = LinearConstraint(np.vstack([np.ones(len(F)), F[:,1]]), [1,-np.inf], [1,bound])
    kw = dict(integrality=np.ones(len(F)), bounds=Bounds(0,1))
    first = milp(F[:,0], constraints=constraints, **kw)
    if first.status == 2:
        return None
    if not first.success:
        raise RuntimeError(first.message)
    second = milp(F[:,1], constraints=[constraints, LinearConstraint(F[:,0], -np.inf, first.fun+1e-7)], **kw)
    if not second.success:
        raise RuntimeError(second.message)
    i = int(np.argmax(second.x))
    assert F[i,1] <= bound+1e-7
    return i


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', default='results')
    args = parser.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    rows = []
    for eps, expected in zip([60,45,15,0], range(4)):
        i = epsilon(eps); assert i == expected
        rows.append(['epsilon', eps, NAMES[i], *F[i]])
    assert epsilon(-1) is None
    for w in [.1,.25,.5,.65,.9]:
        i, score = chebyshev(weights=(w,1-w))
        rows.append(['chebyshev: travel weight', w, NAMES[i], *F[i]])
    i,_ = chebyshev(); assert i == 1
    with (out/'navigation.csv').open('w', newline='') as stream:
        writer = csv.writer(stream); writer.writerow(['method','parameter','schedule','distance','tardiness']); writer.writerows(rows)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.5,4.2), layout='constrained')
    ax.plot(F[:,0],F[:,1], 'o--', label='Hypothetical schedules (guide only)')
    ax.plot(F[[0,2,3],0],F[[0,2,3],1], ':', label='Supported lower hull')
    ax.scatter(*F[1], s=110, facecolors='none', edgecolors='black', linewidths=1.6, label='Selected by default Chebyshev')
    for name, (d,t) in zip(NAMES,F): ax.annotate(name,(d,t),xytext=(5,5),textcoords='offset points')
    ax.set(xlabel='Travel distance (km)',ylabel='Total tardiness (min)', title='Illustrative discrete Pareto navigation')
    ax.grid(alpha=.2); ax.legend(fontsize=8)
    fig.savefig(out/'pareto_demo.pdf'); fig.savefig(out/'pareto_demo.svg'); plt.close(fig)
    print('Checks passed: epsilon selections A–D; infeasible epsilon; Chebyshev B.')
    print(f'Results saved to {out}')

if __name__ == '__main__':
    main()
