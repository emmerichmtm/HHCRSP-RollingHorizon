"""Summarize preserved B1 runs without replacing their numerical evidence."""
from pathlib import Path
import csv,json
from hhcrsp import load_instance,validate

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'
ins=load_instance(ROOT/'data/InstanzCPLEX_HCSRP_25_1.txt')
records=[]
for name,file in [('Original','B1.json'),('Longer run','B1_1200s.json'),
                  ('Incumbent bounds','B1_600s_bounded.json')]:
    path=OUT/file
    if not path.exists():continue
    result=json.loads(path.read_text())
    if not result.get('validated'):continue
    measured=validate(ins,result)
    records.append(dict(run=name,file=file,seconds=result['seconds'],objective=sum(measured[:3])/3,
                        lower_bound=result['lower_bound'],gap=result['gap'],D=measured[0],
                        T=measured[1],Tmax=measured[2],status=result['status']))
with (OUT/'B1_comparison.csv').open('w',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=records[0].keys());writer.writeheader();writer.writerows(records)
caption=r'B1 with 25 patients, five caregivers and 33 operations. All incumbents pass the independent validator. Each row reports its own solve time and certificate.'
if len(records)==3:caption+=' The final row additionally uses the incumbent from the longer run.'
lines=[r'\begin{table}[t]',r'\caption{'+caption+'}',
       r'\label{tab:b1}',r'\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrr}',r'\toprule',
       r'\rowcolor{ChapterTint} Run & Time (s) & $Z$ & Bound & Gap (\%)\\\midrule']
for r in records:
    lines.append(f"{r['run']} & {r['seconds']:.1f} & {r['objective']:.3f} & {r['lower_bound']:.3f} & {100*r['gap']:.2f}"+r'\\')
lines += [r'\bottomrule',r'\end{tabular*}',r'\end{table}']
(OUT/'B1_table.tex').write_text('\n'.join(lines))
original,longer=records[:2]
reduction=100*(1-longer['objective']/original['objective'])
prose=rf'''Table~\ref{{tab:b1}} preserves the original 60-second result and the extended B1 experiments. Giving the unchanged model 1200 seconds reduces the incumbent from ${original['objective']:.3f}$ to ${longer['objective']:.3f}$, an improvement of ${reduction:.2f}\%$. Its lower bound rises to ${longer['lower_bound']:.3f}$ and its relative gap falls to ${100*longer['gap']:.2f}\%$. The resulting schedule has distance ${longer['D']:.3f}$, total tardiness ${longer['T']:.3f}$ minutes and maximum tardiness ${longer['Tmax']:.3f}$ minutes. The substantial improvement shows that the original one-minute failure was partly a search-time limitation. It does not show that the compact formulation scales reliably.

'''
if len(records)==3:
    bounded=records[2]
    prose+=rf'''A further 600-second solve uses the validated longer-run incumbent to derive the objective-based start bounds from Sect.~\ref{{sec:structure}}. This run returns ${bounded['objective']:.3f}$ with bound ${bounded['lower_bound']:.3f}$ and gap ${100*bounded['gap']:.2f}\%$. This is an additional solve after the 1200-second run, so its computational budget includes that preceding run. It changes the search formulation, while retaining the original objective, soft deadlines and service constraints. No incumbent warm start is passed to the optimizer.

'''
elif (OUT/'B1_600s_bounded.json').exists():
    prose+=r'''An additional 600-second solve used the longer-run incumbent to derive the objective-based start bounds. It did not return a new incumbent within its time limit. The earlier feasible schedule is therefore retained. Valid bounds alone do not ensure faster discovery of a feasible integer schedule, particularly when no incumbent warm start is supplied. This unsuccessful additional search is recorded in the software results. An interface that accepts incumbent starts would allow a controlled comparison with and without that information. The stored feasible solution and bound settings define a reproducible test case for this next step.

'''
best=min(records,key=lambda r:r['objective'])
relative=(best['objective']/458.9-1)*100
relation='above' if relative>=0 else 'below'
prose+=rf'''The original paper reports a CPLEX incumbent of $1134.9$ after 36\,000 seconds and a heuristic value of $458.9$ on B1. Our best validated value, ${best['objective']:.3f}$, is ${abs(relative):.2f}\%$ {relation} that published heuristic value. Different hardware, implementations and search budgets prevent a controlled speed comparison. The heuristic value is a comparison target, not an optimality certificate. The remaining solver gap still leaves better schedules possible. These results strengthen the replication beyond set A while motivating route decomposition and tighter temporal reasoning for larger instances.
'''
(OUT/'B1_discussion.tex').write_text(prose)
print(json.dumps(records,indent=2))
