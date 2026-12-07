from pathlib import Path
import json,sys,hashlib,shutil
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'python'))
from experiments import load_instance,plot_schedule,DATA,FIG
static=pd.read_csv(ROOT/'results/static.csv').iloc[:10]
lines=[r'\begin{table}[t]',r'\caption{Set-A replication. All ten solves return optimal status and zero reported MIP gap.}',r'\label{tab:static}',r'\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrr}',r'\toprule',r'\rowcolor{ChapterTint} Instance & Published $Z$ & Computed $Z$ & $T$ (min) & Time (s)\\\midrule']
for _,r in static.iterrows():lines.append(f"{r['instance']} & {r['published']:.1f} & {r['objective']:.3f} & {r['T']:.3f} & {r['seconds']:.2f}"+r'\\')
lines.extend([r'\bottomrule',r'\end{tabular*}',r'\end{table}'])
(ROOT/'results/static_table.tex').write_text('\n'.join(lines),encoding='utf8')
d=pd.read_csv(ROOT/'results/dynamic.csv'); means=d.groupby('policy').mean(numeric_only=True)
lines=[r'\begin{table}[t]',r'\caption{Dynamic pilot. Means over nine daily episodes per policy. The measures are distance $D$, tardiness $T$, unfamiliarity $C$ and announced-time revisions $S$. All runs serve 13 operations; all residual solves reach the target gap.}',r'\label{tab:dynamic}',r'\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrr}',r'\toprule',r'\rowcolor{ChapterTint} Policy & $D$ & $T$ (min) & $C$ & $S$ (min)\\\midrule']
for p,r in means.iterrows():lines.append(f"{p} & {r['D']:.3f} & {r['T']:.3f} & {r['unfamiliarity']:.3f} & {r['shift_minutes']:.3f}"+r'\\')
lines.extend([r'\bottomrule',r'\end{tabular*}',r'\end{table}'])
(ROOT/'results/dynamic_table.tex').write_text('\n'.join(lines),encoding='utf8')
means.to_csv(ROOT/'results/dynamic_summary.csv')
d.groupby('policy')[['D','T','unfamiliarity','shift_minutes']].agg(['mean','std','min','max']).to_csv(ROOT/'results/dynamic_variability.csv')
ins=load_instance(DATA/'InstanzCPLEX_HCSRP_10_1.txt')
pool=json.loads((ROOT/'results/pareto.json').read_text()); items=[]
for n,item in enumerate(pool):
    if not item['solution']['validated']:continue
    f=item['solution']['metrics']
    if any(all(abs(a-b)<1e-4 for a,b in zip(f,j['f'])) for j in items):continue
    plot_schedule(ins,item['solution'],FIG/f'navigator_{n}',f'Validated schedule {n}: {item["method"]}')
    items.append(dict(id=n,method=item['method'],f=f,image=f'figures/navigator_{n}.png'))
for i in items:i['dominated']=any(all(a<=b+1e-5 for a,b in zip(j['f'],i['f'])) and any(a<b-1e-5 for a,b in zip(j['f'],i['f'])) for j in items if j is not i)
pay=json.loads((ROOT/'results/payoff.json').read_text())
html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HHCRSP schedule navigator</title>
<style>body{font:16px system-ui;margin:32px auto;max-width:1180px;padding:0 22px;background:#f4f6f8;color:#152b3b}h1{font-size:32px}header p{max-width:850px;color:#41576b}section{background:white;padding:22px;border-radius:10px;margin:18px 0;border:1px solid #d9e2e9}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:9px;border-bottom:1px solid #e7edf2}input[type=number]{width:110px;padding:7px}select{padding:8px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}img{width:100%}svg{width:100%;height:auto}#notice{font-weight:600;color:#164a70}button{padding:10px;background:#164a70;color:white;border:0;border-radius:5px}small{color:#52677b}@media(max-width:800px){.grid{display:block}input[type=number]{width:65px}}</style>
<header><p>ECCOMAS / Springer contributed chapter · Research companion</p><h1>Home healthcare schedule navigator</h1><p>Explore validated integer schedules from authentic benchmark A1. Controls select from a finite cache. They do not run a new solver or certify that the cache contains your global optimum. Distance is in benchmark units; timing is in minutes.</p></header>
<section><label>Selection method <select id="mode"><option value="achievement">Augmented achievement</option><option value="epsilon">Distance with epsilon bounds</option></select></label><table><thead><tr><th>Objective</th><th>Aspiration</th><th>Reservation / scale</th><th>Weight</th><th>Hard epsilon cap</th></tr></thead><tbody id="controls"></tbody></table><p><button id="reset">Reset preferences</button> <small>Reservation values scale achievement; epsilon caps apply only in epsilon mode.</small></p><p id="notice" aria-live="polite"></p></section>
<section class="grid"><div><h2>Attainable schedules</h2><svg id="front" viewBox="0 0 520 310" role="img" aria-label="Travel versus unfamiliarity"></svg><small>Click a point to inspect it. Every point represents an executable schedule. A mixture of two points need not be feasible.</small></div><div><h2>Six-objective profile</h2><svg id="parallel" viewBox="0 0 520 310" role="img" aria-label="Normalized objective profiles"></svg><small>Each axis is scaled to the cached range. Lower values are preferable. Orange: selected; blue: comparison.</small></div></section>
<section><h2>Schedule comparison</h2><label>Compare with <select id="compare"></select></label><div class="grid"><div><h3 id="selectedTitle"></h3><p id="selectedMetrics"></p><img id="selectedImage" alt="Selected schedule time-service diagram"></div><div><h3 id="compareTitle"></h3><p id="compareMetrics"></p><img id="compareImage" alt="Comparison schedule time-service diagram"></div></div><p id="explanation"></p></section>
<script>const data=__DATA__,pay=__PAY__,names=['Distance','Total tardiness','Maximum tardiness','Unfamiliarity','Assignment revisions','Start-time revisions'];
const $=id=>document.getElementById(id);let selected=data[0],compare=data[0];
$('controls').innerHTML=names.map((n,j)=>`<tr><td>${n}</td><td><input aria-label="${n} aspiration" id="a${j}" type="number" step="any"></td><td><input aria-label="${n} reservation" id="b${j}" type="number" step="any"></td><td><input aria-label="${n} weight" id="w${j}" type="number" min="0.001" step="0.1"></td><td><input aria-label="${n} epsilon cap" id="e${j}" type="number" step="any"></td></tr>`).join('');
$('compare').innerHTML=data.map(d=>`<option value="${d.id}">Schedule ${d.id} · ${d.method}</option>`).join('');
const val=id=>Number($(id).value), fmt=f=>f.map((v,j)=>names[j]+': '+v.toFixed(2)).join(' · ');
function reset(){names.forEach((_,j)=>{$('a'+j).value=pay.aspiration[j].toFixed(3);$('b'+j).value=pay.reservation[j].toFixed(3);$('w'+j).value=j===0?.5:((j===1||j===3)?.25:.001);$('e'+j).value=(Math.ceil(Math.max(...data.map(d=>d.f[j]))*100)/100).toFixed(2)});select();}
function select(){let eligible=data.filter(d=>!d.dominated),score;let keys=mode.value==='achievement'?['a','b','w']:['e'];if(names.some((_,j)=>keys.some(k=>!Number.isFinite(val(k+j))))){notice.textContent='Enter a finite number in every active preference field.';return;}
if($('mode').value==='achievement'){if(names.some((_,j)=>val('b'+j)<=val('a'+j)||val('w'+j)<=0)){ $('notice').textContent='Use reservation > aspiration and strictly positive weights.';return;}
score=d=>{let g=d.f.map((f,j)=>val('w'+j)*(f-val('a'+j))/(val('b'+j)-val('a'+j)));return Math.max(...g)+.001*g.reduce((a,b)=>a+b,0)};
}else{eligible=eligible.filter(d=>d.f.every((f,j)=>j===0||f<=val('e'+j)+1e-6));score=d=>d.f[0];}
if(!eligible.length){$('notice').textContent='No cached schedule satisfies these bounds. This does not prove MILP infeasibility.';return;}
eligible.sort((a,b)=>score(a)-score(b));selected=eligible[0];$('notice').textContent=`Selected cached schedule ${selected.id}. ${eligible.length} eligible cached schedules; ${data.length} unique validated schedules available.`;draw();}
function draw(){compare=data.find(d=>d.id===$('compare').value*1)||data[0];for(let [p,d] of [['selected',selected],['compare',compare]]){$(p+'Title').textContent='Schedule '+d.id+' · '+d.method;$(p+'Metrics').textContent=fmt(d.f);$(p+'Image').src=d.image;}
let delta=selected.f.map((f,j)=>f-compare.f[j]);$('explanation').textContent='Selected minus comparison: '+fmt(delta)+'. Grey bands show preferred windows; service rectangles and caregiver paths come from validated solutions. Red segments show lateness.';
let xmin=Math.min(...data.map(d=>d.f[0]))-10,xmax=Math.max(...data.map(d=>d.f[0]))+10,ymax=Math.max(1,...data.map(d=>d.f[3]));let x=d=>55+420*(d.f[0]-xmin)/(xmax-xmin),y=d=>250-200*d.f[3]/ymax;
$('front').innerHTML=`<path d="M55 30V250H485" fill="none" stroke="#8296a5"/><text x="210" y="296">Travel distance</text><text x="2" y="20">Unfamiliarity</text><text x="55" y="273">${xmin.toFixed(0)}</text><text x="450" y="273">${xmax.toFixed(0)}</text>`+data.map(d=>`<circle data-id="${d.id}" cx="${x(d)}" cy="${y(d)}" r="${d.id===selected.id?8:5}" fill="${d.id===selected.id?'#d45a21':'#126a93'}"><title>Schedule ${d.id}: ${fmt(d.f)}</title></circle>`).join('');
$('front').querySelectorAll('circle').forEach(c=>c.onclick=()=>{selected=data.find(d=>d.id===Number(c.dataset.id));$('notice').textContent='Manually inspecting cached schedule '+selected.id;draw()});
let lo=names.map((_,j)=>Math.min(...data.map(d=>d.f[j]))),hi=names.map((_,j)=>Math.max(lo[j]+1,...data.map(d=>d.f[j])));
$('parallel').innerHTML=names.map((n,j)=>`<path d="M${35+j*90}40V250" stroke="#ccd8df"/><text x="${35+j*90}" y="280" text-anchor="middle">${['D','T','Tmax','C','A','S'][j]}</text>`).join('')+[compare,selected].map((d,k)=>`<polyline points="${d.f.map((f,j)=>(35+j*90)+','+(250-200*(f-lo[j])/(hi[j]-lo[j]))).join(' ')}" fill="none" stroke="${k?'#d45a21':'#126a93'}" stroke-width="2"/>`).join('');}
document.querySelectorAll('input').forEach(i=>i.oninput=select);$('mode').onchange=select;$('compare').onchange=draw;$('reset').onclick=reset;reset();</script></html>'''
html=html.replace('__DATA__',json.dumps(items)).replace('__PAY__',json.dumps(pay))
(ROOT/'navigator.html').write_text(html,encoding='utf8')
hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'data').glob('*.txt')}
(ROOT/'data/SHA256.json').write_text(json.dumps(hashes,indent=2))
print('Tables, navigator and provenance written;',len(items),'unique schedules.')


