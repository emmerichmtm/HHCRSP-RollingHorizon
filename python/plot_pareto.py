"""Compare stored schedules with stacked, range-normalized objective bars.

Run without re-solving: python python/plot_pareto.py
Normalization is a display convention, not a preference or a new objective.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MEASURES = ['D', 'T', 'Tmax', 'C', 'A', 'S']
DISPLAY = ['D', 'T', 'C']
TOLERANCE = 1e-5


def comparison_data(results):
    """Keep one row per six-objective profile, preserving all source record IDs."""
    source = pd.read_csv(results / 'pareto.csv').dropna(subset=MEASURES)
    pool = json.loads((results / 'pareto.json').read_text())
    groups = []
    for _, row in source.iterrows():
        record = pool[int(row['id'])]['solution']
        if not record['validated']:
            raise ValueError(f"Record {row['id']} was not validated")
        np.testing.assert_allclose(row[MEASURES].to_numpy(dtype=float),
                                   record['metrics'], atol=TOLERANCE, rtol=0)
        matching = next((g for g in groups if np.allclose(
            row[MEASURES].to_numpy(dtype=float),
            g['row'][MEASURES].to_numpy(dtype=float), atol=TOLERANCE, rtol=0)), None)
        if matching is None:
            groups.append({'row': row.copy(), 'ids': [int(row['id'])]})
        else:
            matching['ids'].append(int(row['id']))
    rows = []
    for group in groups:
        row = group['row'].to_dict()
        row['source_records'] = ','.join(map(str, group['ids']))
        rows.append(row)
    data = pd.DataFrame(rows).sort_values(['D', 'T', 'C', 'id']).reset_index(drop=True)
    values = data[DISPLAY].to_numpy(dtype=float)
    data['dominated_in_displayed_sample'] = [
        bool(np.any(np.all(values <= point + TOLERANCE, axis=1)
                    & np.any(values < point - TOLERANCE, axis=1)))
        for point in values
    ]
    lower, upper = values.min(axis=0), values.max(axis=0)
    span = upper - lower
    scaled = np.divide(values - lower, span, out=np.zeros_like(values),
                       where=span > TOLERANCE)
    for j, measure in enumerate(DISPLAY):
        data[f'{measure}_scaled'] = scaled[:, j]
    return data, lower, upper


def plot_pareto(root=ROOT):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    results, figures = root / 'results', root / 'figures'
    figures.mkdir(exist_ok=True)
    data, lower, upper = comparison_data(results)
    data.to_csv(results / 'pareto_comparison.csv', index=False)
    (results / 'pareto_display_scales.json').write_text(json.dumps({
        'normalization': '(value - sample minimum) / (sample maximum - sample minimum)',
        'objectives': DISPLAY, 'minimum': lower.tolist(), 'maximum': upper.tolist(),
        'duplicate_tolerance': TOLERANCE,
        'interpretation': 'Display only. Total bar length is not a decision-maker ranking.',
    }, indent=2))

    labels = []
    for _, row in data.iterrows():
        if row['method'] == 'payoff':
            label = {0: 'Distance minimum', 1: 'Tardiness minimum',
                     3: 'Unfamiliarity minimum'}[int(row['parameter'])]
        elif row['method'] == 'chebyshev':
            label = f"Achievement ({row['parameter']:g})"
        else:
            label = f"Epsilon (C <= {row['parameter']:g})"
        labels.append(f"{int(row['id']):>2}  {label}")

    colors = ['#2477A8', '#E49A35', '#3B9676']
    hatches = ['', '///', '..']
    plt.rcParams.update({'font.size': 11, 'pdf.fonttype': 42, 'svg.fonttype': 'none',
                         'axes.labelcolor': '#233B4A', 'text.color': '#233B4A',
                         'hatch.linewidth': .35})
    fig = plt.figure(figsize=(7.1, 5.1))
    grid = fig.add_gridspec(1, 2, width_ratios=[2.5, 1.65], wspace=.12,
                           left=.32, right=.985, bottom=.22, top=.78)
    ax = fig.add_subplot(grid[0])
    table = fig.add_subplot(grid[1], sharey=ax)
    y = np.arange(len(data))
    for i in y[::2]:
        for panel in [ax, table]:
            panel.axhspan(i - .48, i + .48, color='#EFF4F6', zorder=0)
    left = np.zeros(len(data))
    for measure, color, hatch in zip(DISPLAY, colors, hatches):
        value = data[f'{measure}_scaled'].to_numpy()
        ax.barh(y, value, left=left, height=.59, color=color,
                edgecolor='white', linewidth=.6, hatch=hatch, zorder=3)
        left += value
    ax.set_yticks(y, labels, fontsize=10)
    ax.tick_params(axis='y', length=0, pad=8)
    ax.set_ylim(len(data) - .55, -.65)
    ax.set_xlim(0, max(2.05, left.max() * 1.025))
    ax.set_xticks(np.arange(0, ax.get_xlim()[1] + .01, .5))
    ax.set_xlabel('Sum of normalized segments', fontsize=10, labelpad=9)
    ax.grid(axis='x', color='#D5DEE4', linewidth=.6, zorder=1)
    ax.spines[['top', 'right', 'left']].set_visible(False)
    ax.spines['bottom'].set_color('#A9BBC7')
    ax.text(-.02, 1.045, 'Record and generating preference', transform=ax.transAxes,
            ha='right', fontsize=9, color='#536976')

    table.set_xlim(0, 3)
    table.axis('off')
    columns = [.80, 1.95, 2.95]
    headers = ['D\n(units)', 'T\n(min)', 'C\n(score)']
    for x, header in zip(columns, headers):
        table.text(x, -.78, header, ha='right', va='bottom', fontsize=9,
                   fontweight='bold', linespacing=1.2)
    for i, row in data.iterrows():
        for x, value in zip(columns, [f"{row['D']:.1f}", f"{row['T']:.1f}", f"{row['C']:.0f}"]):
            table.text(x, i, value, ha='right', va='center', fontsize=10)

    fig.text(.035, .96, f'{len(data)} distinct attainable alternatives on A1',
             fontsize=13, fontweight='bold', va='top')
    handles = [Patch(facecolor=c, edgecolor='white', hatch=h, label=label)
               for c, h, label in zip(colors, hatches,
                                      ['Distance D', 'Tardiness T', 'Unfamiliarity C'])]
    fig.legend(handles=handles, loc='upper left', bbox_to_anchor=(.025, .908),
               ncol=3, frameon=False, fontsize=10, handlelength=1.4, columnspacing=1.7)
    fig.text(.035, .065, 'Each segment: 0 = best observed, 1 = worst observed.', fontsize=9)
    fig.text(.035, .025, 'Rows follow increasing distance. Total length is not an overall ranking.', fontsize=9)
    for ext in ['pdf', 'svg', 'png']:
        fig.savefig(figures / f'pareto.{ext}', dpi=200)
    plt.close(fig)
    print(f"Compared {len(data)} distinct profiles from {len(pd.read_csv(results / 'pareto.csv'))} records.")
    print(data[['id', 'source_records', *DISPLAY, 'dominated_in_displayed_sample']].to_string(index=False))


if __name__ == '__main__':
    plot_pareto()
