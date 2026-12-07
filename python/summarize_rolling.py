"""Validate and illustrate the stored larger rolling-horizon example."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from hhcrsp import load_instance, validate
from rolling_example import ROOT, WEIGHTS


def build(source, root=ROOT):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, Rectangle
    from matplotlib.lines import Line2D

    data = json.loads(Path(source).read_text())
    if not data['complete']:
        raise ValueError('The rolling-horizon experiment is still incomplete.')
    if 'instance' in data:
        ins = data['instance']
    else:
        input_path = ROOT/'data/InstanzCPLEX_HCSRP_25_1.txt'
        if hashlib.sha256(input_path.read_bytes()).hexdigest() != data['input_sha256']:
            raise ValueError('The benchmark does not match the recorded input SHA256.')
        ins = load_instance(input_path)
    calls = data['calls']
    history = {(q['patient'], q['caregiver']): q['value'] for q in data['familiarity']}
    release = {int(i): t for i, t in data['release'].items()}
    rows = []
    visits = []
    for call in calls:
        committed = {int(i): x for i, x in call['committed'].items()}
        previous = {int(i): x for i, x in call['previous'].items()}
        metrics = validate(ins, call['solution'], active=call['active'], completed=committed,
                           history=history, previous=previous)
        np.testing.assert_allclose(metrics, call['solution']['metrics'], atol=2e-4, rtol=0)
        validate(ins, call['complete_plan'], active=call['revealed'], history=history)
        for i, x in call['complete_plan']['schedule'].items():
            assert x[1] + 2e-4 >= release[int(i)]
            i = int(i)
            visits.append(dict(epoch=call['epoch'], operation=i, patient=ins['ops'][i]['patient'],
                               service=ins['ops'][i]['service'], caregiver=int(x[0])+1, start=x[1],
                               committed=i in committed, release=release[i],
                               earliest=ins['ops'][i]['e'], preferred_latest=ins['ops'][i]['l'],
                               previous_caregiver=int(previous[i][0])+1 if i in previous else None,
                               previous_start=previous[i][1] if i in previous else None))
        rows.append(dict(epoch=call['epoch'], patients=len({ins['ops'][i]['patient'] for i in call['revealed']}),
                         revealed_operations=len(call['revealed']), committed_operations=len(committed),
                         residual_operations=len(call['active']), new_operations=len(call['new_requests']),
                         objective=call['selected_objective'], lower_bound=call['lower_bound'],
                         gap=call['selected_gap'], seconds=call['candidate'].get('seconds', 0),
                         chosen=call['selected'], status=call['candidate']['status'],
                         assignment_revisions=metrics[4], time_revisions=metrics[5],
                         D=metrics[0], T=metrics[1], Tmax=metrics[2], C=metrics[3]))
    final_metrics = validate(ins, data['final'], history=history)
    np.testing.assert_allclose(final_metrics, data['final']['metrics'], atol=2e-4, rtol=0)
    df = pd.DataFrame(rows)
    results, figures = root/'results', root/'figures'
    results.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    df.to_csv(results/'rolling_B1_epochs.csv', index=False)
    pd.DataFrame(visits).to_csv(results/'rolling_B1_visits.csv', index=False)
    lines = [r'\begin{table}[t]',
             r'\caption{Larger rolling-horizon example on B1. Counts refer to service operations. Fixed includes completed operations and irrevocably committed services. The objective, bound and gap refer to the current residual problem, so values across epochs are not a solver-progress curve.}',
             r'\label{tab:rolling-B1}',
             r'\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}rrrrrrr}',
             r'\toprule',
             r'\rowcolor{ChapterTint} Epoch & Known & Fixed & Remaining & Objective & Bound & Gap (\%)\\\midrule']
    for r in rows:
        bound = '--' if r['lower_bound'] is None else f"{r['lower_bound']:.2f}"
        gap = '--' if r['gap'] is None else f"{100*r['gap']:.2f}"
        lines.append(f"{r['epoch']} & {r['revealed_operations']} & {r['committed_operations']} & {r['residual_operations']} & {r['objective']:.2f} & {bound} & {gap}"+r'\\')
    lines += [r'\bottomrule', r'\end{tabular*}', r'\end{table}']
    (results/'rolling_B1_table.tex').write_text('\n'.join(lines))

    times = ', '.join(f"{r['seconds']:.1f}" for r in rows)
    selected_count = sum(r['chosen'] == 'optimizer' for r in rows)
    selection_sentence = ('The optimizer supplied the selected plan at all three epochs. ' if selected_count == 3 else
                          f'The optimizer supplied the selected plan at {selected_count} of the three epochs. ')
    late_operations = sum(x[1] > ins['ops'][int(i)]['l']+2e-4 for i, x in data['final']['schedule'].items())
    summary = [
        r'Table~\ref{tab:rolling-B1} reports the problem remaining at each epoch. '
        f'The three optimization calls used {times} seconds, respectively. Their total was '
        f"{data['solver_seconds']:.1f} seconds, while the complete episode computation took {data['wall_seconds']:.1f} seconds "
        f"against the {data['metadata']['total_budget_seconds']:.0f}-second budget. "
        f'{selection_sentence}'
        'Each selected residual plan and its reconstruction with the committed prefix passed the independent validation. '
        'The bounds and gaps certify the individual residual objectives, not the globally best online policy or a clairvoyant full-day optimum.',
        f"The executed day serves all 33 operations at all 25 patients. Its total distance is {final_metrics[0]:.3f}, "
        f"total tardiness is {final_metrics[1]:.3f} minutes and maximum tardiness is {final_metrics[2]:.3f} minutes. "
        f"Unfamiliarity is {final_metrics[3]:.3f}, and {late_operations} operations start after their preferred latest start. "
        f"There are {data['assignment_revisions']:.0f} revisions of previously announced caregiver assignments and "
        f"{data['time_revisions_minutes']:.3f} minutes of accumulated absolute appointment-time revisions. "
        'Newly revealed requests have no previous announcement and therefore do not themselves count as revisions.',
    ]
    for call in calls[1:]:
        names = []
        for i in call['new_requests']:
            caregiver, start_time = call['solution']['schedule'][str(i)]
            names.append(f"patient {ins['ops'][i]['patient']} to caregiver {int(caregiver)+1} at minute {start_time:.1f}")
        improvements = 100*(call['fallback_objective']-call['selected_objective'])/call['fallback_objective']
        if abs(call['fallback_objective']-call['selected_objective']) <= 1e-5:
            comparison = 'The selected objective matches the validated append-only fallback within numerical tolerance. '
            if max(abs(x) for x in call['solution']['metrics'][4:]) <= 2e-4:
                comparison += 'The selected schedule makes no substantive revision of already announced appointments.'
        else:
            comparison = (f"The selected remaining-work objective is {improvements:.2f}\\% below the validated append-only fallback at that epoch. "
                          'This is a comparison with that particular feasible fallback, not an optimality claim.')
        summary.append(f"At minute {call['epoch']}, the selected plan assigns "+' and '.join(names)+'. '
                       f"The retained prefix contains {len(call['committed'])} service operations. "
                       + comparison)
    (results/'rolling_B1_summary.tex').write_text('\n\n'.join(summary)+'\n')

    plt.rcParams.update({'font.size': 10, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
                         'axes.labelcolor': '#233B4A', 'text.color': '#233B4A'})
    fig, axes = plt.subplots(3, 1, figsize=(6.3, 7.4), sharex=True,
                             gridspec_kw={'height_ratios': [1, 1, 1.75]})
    fig.subplots_adjust(left=.12, right=.965, bottom=.08, top=.845, hspace=.48)
    max_end = max(float(x[1])+ins['ops'][int(i)]['duration'][int(x[0])]+ins['d'][ins['ops'][int(i)]['patient']][0]
                  for c in calls for i, x in c['complete_plan']['schedule'].items())
    xmax = np.ceil((max_end+15)/100)*100
    fig.text(.12, .975, 'B1: plans updated as requests arrive', fontsize=13, fontweight='bold', va='top')
    fig.legend(handles=[Patch(facecolor='#8799A5', label='Committed'),
                        Patch(facecolor='#287AA4', label='Still adjustable'),
                        Patch(facecolor='#D58A29', label='New request'),
                        Line2D([0], [0], color='#9AA9B3', lw=1, label='Travel')],
               loc='upper left', bbox_to_anchor=(.10, .94), ncol=4, frameon=False,
               fontsize=8.5, columnspacing=1.2, handlelength=1.2)
    for ax, call in zip(axes, calls):
        sch = {int(i): x for i, x in call['complete_plan']['schedule'].items()}
        committed = {int(i) for i in call['committed']}
        new = set(call['new_requests']) if call['epoch'] else set()
        for v, route in enumerate(call['complete_plan']['routes']):
            y = (ins['k']-1-v)*2.6
            ax.axhspan(y-.25, y+2.25, color='#F1F5F7' if v%2 == 0 else 'white', zorder=0)
            loc, end = 0, 0
            label_end = [-np.inf, -np.inf]
            min_space = xmax * .22/(6.3*.845)
            for i in route:
                patient = ins['ops'][i]['patient']
                start = sch[i][1]
                travel = ins['d'][loc][patient]
                depart = max(end, start-travel)
                ax.plot([depart, start], [y, y], color='#9AA9B3', lw=1, zorder=1)
                color = '#8799A5' if i in committed else ('#D58A29' if i in new else '#287AA4')
                duration = ins['ops'][i]['duration'][v]
                ax.add_patch(Rectangle((start, y-.20), duration, .40, facecolor=color,
                                       edgecolor='white', linewidth=.35, zorder=3))
                center = start+duration/2
                tier = min(range(2), key=lambda j: (max(center, label_end[j]+min_space), j))
                label_x = max(center, label_end[tier]+min_space)
                label_end[tier] = label_x
                label_y = y+.90+1.0*tier
                if call['epoch'] == calls[-1]['epoch'] or i in new:
                    ax.plot([center, label_x], [y+.21, label_y-.25], color='#718996', lw=.35)
                    ax.text(label_x, label_y, str(patient), fontsize=9.5, ha='center', va='center',
                            zorder=5, bbox=dict(facecolor='#F1F5F7' if v%2 == 0 else 'white',
                                               edgecolor='none', pad=.2))
                loc, end = patient, start+duration
            ax.plot([end, end+ins['d'][loc][0]], [y, y], color='#9AA9B3', lw=.7, ls=':', zorder=1)
        ax.axvline(call['epoch'], color='#7E4668', ls='--', lw=1)
        ax.set_xlim(0, xmax)
        ax.set_ylim(-.45, (ins['k']-1)*2.6+2.5)
        ax.set_yticks([(ins['k']-1-v)*2.6 for v in range(ins['k'])], [str(v+1) for v in range(ins['k'])])
        ax.set_ylabel('Caregiver', fontsize=9)
        patients = len({ins['ops'][i]['patient'] for i in call['revealed']})
        ax.set_title(f"Minute {call['epoch']}  |  {patients} patients known  |  {len(committed)} operations committed",
                     fontsize=9, loc='left', fontweight='bold', pad=9)
        ax.grid(axis='x', color='#DCE4E9', linewidth=.55)
        ax.tick_params(axis='x', labelsize=9, labelbottom=True)
        ax.spines[['top', 'right', 'left']].set_visible(False)
        ax.spines['bottom'].set_color('#A9BBC7')
        ax.tick_params(axis='y', length=0)
    axes[-1].set_xlabel('Time from the start of the day (minutes)', fontsize=10)
    for ext in ['pdf', 'svg', 'png']:
        fig.savefig(figures/f'rolling_B1_plans.{ext}', dpi=200)
    plt.close(fig)
    print(df.to_string(index=False))
    print('Realized final metrics:', final_metrics)
    print('Solver time:', data['solver_seconds'], 'Wall time:', data['wall_seconds'])
    return data, df


def compare_initial(old_source, new_source, root=ROOT):
    """Compare certificates for the identical initial problem, preserving both runs."""
    records = [json.loads(Path(p).read_text()) for p in (old_source, new_source)]
    old, new = records
    for data in records:
        if not data['complete']:
            raise ValueError('A comparison requires two complete runs.')
    for key in ('input_sha256', 'release', 'familiarity'):
        if old[key] != new[key]:
            raise ValueError(f'The initial problems differ: {key}')
    if old['metadata']['weights'] != new['metadata']['weights']:
        raise ValueError('The comparison requires identical weights.')
    rows = []
    ins = load_instance(ROOT / new['input_file'])
    if hashlib.sha256((ROOT / new['input_file']).read_bytes()).hexdigest() != new['input_sha256']:
        raise ValueError('Input checksum mismatch.')
    history = {(q['patient'], q['caregiver']): q['value'] for q in new['familiarity']}
    for data in records:
        c = data['calls'][0]
        for key in ('active', 'origins', 'available', 'previous', 'committed'):
            if c[key] != old['calls'][0][key]:
                raise ValueError(f'The initial states differ: {key}')
        measured = validate(ins, c['solution'], active=c['active'], history=history)
        np.testing.assert_allclose(np.dot(WEIGHTS, measured), c['selected_objective'], atol=2e-4, rtol=0)
        rows.append(dict(budget_seconds=data['metadata']['total_budget_seconds'],
                         initial_seconds=c['candidate']['seconds'], objective=c['selected_objective'],
                         lower_bound=c['lower_bound'], gap=c['selected_gap'],
                         episode_seconds=data['wall_seconds'], initial_status=c['candidate']['status']))
    folder = root / 'results'
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(folder/'rolling_B1_budget_comparison.csv', index=False)
    lines = [r'\begin{table}[t]',
             r'\caption{Effect of allocating more time to the same initial B1 rolling-horizon problem. Each row is an independently started run. Budget is the total episode cap. The remaining columns describe only the initial optimization.}',
             r'\label{tab:rolling-budget}',
             r'\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}rrrrr}', r'\toprule',
             r'\rowcolor{ChapterTint} Budget (min) & Initial solve (s) & Objective & Bound & Gap (\%)\\\midrule']
    for r in rows:
        lines.append(f"{r['budget_seconds']/60:.0f} & {r['initial_seconds']:.1f} & {r['objective']:.3f} & {r['lower_bound']:.3f} & {100*r['gap']:.2f}"+r'\\')
    lines += [r'\bottomrule', r'\end{tabular*}', r'\end{table}']
    (folder/'rolling_B1_budget_table.tex').write_text('\n'.join(lines)+'\n')
    a, b = rows
    gain = 100*(a['objective']-b['objective'])/a['objective']
    change = (f"The extended run reduces the initial weighted objective by {gain:.2f}\\%. " if gain > .001 else
              'The two initial weighted objectives agree within the displayed precision. ' if abs(gain) <= .001 else
              f"The extended run's initial weighted objective is {-gain:.2f}\\% higher. ")
    text = (r'Table~\ref{tab:rolling-budget} separates solution quality from the optimality certificate. '
            f"The relative gap changes from {100*a['gap']:.2f}\\% to {100*b['gap']:.2f}\\%. "
            + change + f"The lower bound changes from {a['lower_bound']:.3f} to {b['lower_bound']:.3f}. "
            'The relative gap is the incumbent objective minus the lower bound, divided by the absolute incumbent objective. '
            'This comparison concerns the identical initial state. Later residual problems may differ because the two initial plans induce different commitments. '
            'The longer run starts the solver afresh and does not resume a saved search tree or supply the earlier schedule as a warm start.\n')
    (folder/'rolling_B1_budget_summary.tex').write_text(text)
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT/'results/B1_rolling_3600s.json')
    parser.add_argument('--compare', type=Path, help='Earlier result for an initial-stage budget comparison.')
    args = parser.parse_args()
    build(args.input)
    if args.compare:
        compare_initial(args.compare, args.input)
