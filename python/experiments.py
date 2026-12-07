"""Run from any directory: python python/experiments.py [static|dynamic|pareto|plots|all]."""
from pathlib import Path
import sys, copy, json, platform, time
import numpy as np
import pandas as pd
import scipy
from hhcrsp import load_instance, solve, validate, dump

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'data'; OUT=ROOT/'results'; FIG=ROOT/'figures'
OUT.mkdir(exist_ok=True); FIG.mkdir(exist_ok=True)
PUBLISHED=[218.2,246.6,305.9,186.9,189.5,200.1,225.4,232.0,222.3,225.0]


def static():
    rows=[]
    for number in range(1,11):
        ins=load_instance(DATA/f'InstanzCPLEX_HCSRP_10_{number}.txt')
        ans=solve(ins,limit=60); dump(OUT/f'A{number}.json',ans)
        assert ans['validated']
        rows.append(dict(instance=f'A{number}',published=PUBLISHED[number-1],objective=sum(ans['metrics'][:3])/3,
                         D=ans['metrics'][0],T=ans['metrics'][1],Tmax=ans['metrics'][2],
                         seconds=ans['seconds'],gap=ans['gap'],lower_bound=ans['lower_bound'],status=ans['status']))
        print(rows[-1],flush=True)
    ins=load_instance(DATA/'InstanzCPLEX_HCSRP_25_1.txt'); ans=solve(ins,limit=60)
    dump(OUT/'B1.json',ans)
    row=dict(instance='B1',published=1134.9,seconds=ans['seconds'],status=ans['status'])
    if ans['validated']:
        row.update(objective=sum(ans['metrics'][:3])/3,D=ans['metrics'][0],T=ans['metrics'][1],Tmax=ans['metrics'][2],
                   gap=ans['gap'],lower_bound=ans['lower_bound'])
    rows.append(row); pd.DataFrame(rows).to_csv(OUT/'static.csv',index=False)
    dump(OUT/'environment.json',dict(python=sys.version,scipy=scipy.__version__,numpy=np.__version__,
                                    platform=platform.platform(),processor=platform.processor(),
                                    static_limit_seconds=60,mip_relative_gap=1e-7))


def familiarity(ins,seed):
    rng=np.random.default_rng(seed); history={}
    for i,o in enumerate(ins['ops']):
        eligible=list(o['eligible'])
        used=[v for (p,v),q in history.items() if p==o['patient'] and q==1]
        remaining=[v for v in eligible if v not in used]
        v=int(rng.choice(remaining or eligible)); history[o['patient'],v]=1.
    return history


def simulate(ins,policy,history,freeze=0,limit=15):
    """Deterministic execution; irrevocable prefixes include travel already begun.

    Frozen prefixes carry exact starts across epochs. Familiarity is updated once
    per completed daily episode, not at each optimization call. All revealed work
    remains active; no expiration or clinical-lag constraint is relaxed.
    """
    ops=ins['ops']; k=ins['k']; d=ins['d']
    # Two single-service patients with the earliest preferred windows arrive at 180.
    singles=[p for p in sorted({o['patient'] for o in ops}) if sum(o['patient']==p for o in ops)==1]
    late=sorted(singles,key=lambda p:next(o['e'] for o in ops if o['patient']==p))[:2]
    release={i:(180 if o['patient'] in late else 0) for i,o in enumerate(ops)}
    previous={}; plan=None; committed={}; route_prefix=[[] for _ in range(k)]
    origins=[0]*k; available=[0.]*k; seconds=0; gaps=[]; instability=0; shifts=0; calls=[]
    for epoch in (0,180,300):
        if plan:
            for v,route in enumerate(plan['routes']):
                loc=origins[v]; depart=available[v]
                for i in route:
                    start=plan['schedule'][i][1]
                    # Departure is just-in-time. Static policy irrevocably retains
                    # the whole original route and appends newly revealed requests.
                    departure=max(depart,start-d[loc][ops[i]['patient']])
                    if policy=='A' or departure<epoch+freeze-1e-7:
                        committed[i]=plan['schedule'][i]; route_prefix[v].append(i)
                        loc=ops[i]['patient']; depart=start+ops[i]['duration'][v]
                    else: break
                origins[v]=loc; available[v]=max(epoch,depart)
        active=[i for i in release if release[i]<=epoch and i not in committed]
        previous={i:p for i,p in previous.items() if i in active}
        w=(1/3,1/3,1/3,25 if policy in ('C','D') else 0,12 if policy=='D' else 0,.05 if policy=='D' else 0)
        if not active:
            plan=dict(routes=[[] for _ in range(k)],schedule={})
            continue
        plan=solve(ins,active=active,origins=origins,available=available,history=history,previous=previous,
                   completed=committed,weights=w,limit=limit)
        assert plan['validated'],(policy,epoch,plan)
        seconds+=plan['seconds']; gaps.append(plan['gap']); instability+=plan['metrics'][4]; shifts+=plan['metrics'][5]
        previous=plan['schedule']; calls.append(dict(epoch=epoch,active=active,committed=dict(committed),solution=plan))
    final_routes=[route_prefix[v]+plan['routes'][v] for v in range(k)]
    schedule={**committed,**plan['schedule']}
    full=dict(routes=final_routes,schedule=schedule,origins=[0]*k,available=[0.]*k)
    metrics=validate(ins,full,history=history)
    full.update(metrics=metrics,validated=True,calls=calls,release=release)
    for i,(v,t) in schedule.items(): assert t+1e-5>=release[i]
    # Fixed day boundary: a binary indicator of any EXECUTED visit per patient/staff.
    served={(ops[i]['patient'],v) for i,(v,t) in schedule.items()}
    new_history={(p,v):.7*history.get((p,v),0)+.3*int((p,v) in served)
                 for p in {o['patient'] for o in ops} for v in range(k)}
    row=dict(policy=policy,D=metrics[0],T=metrics[1],Tmax=metrics[2],unfamiliarity=metrics[3],
             changed_assignments=instability,shift_minutes=shifts,completed=len(schedule),unserved=0,
             seconds=seconds,max_gap=max(gaps,default=0),freeze=freeze)
    return row,full,new_history


def dynamic():
    base=load_instance(DATA/'InstanzCPLEX_HCSRP_10_1.txt'); rows=[]
    for seed in (11,22,33):
        for policy in ('A','B','C','D'):
            history=familiarity(base,seed)
            for day in range(3):
                ins=copy.deepcopy(base); rng=np.random.default_rng(seed*100+day)
                factors={p:float(rng.uniform(.8,1.2)) for p in {o['patient'] for o in ins['ops']}}
                for o in ins['ops']: o['duration']=[q*factors[o['patient']] for q in o['duration']]
                row,full,history=simulate(ins,policy,history)
                row.update(seed=seed,day=day+1); rows.append(row)
                dump(OUT/f'dynamic_{seed}_{policy}_{day+1}.json',dict(instance=ins,solution=full,metrics=row))
                pd.DataFrame(rows).to_csv(OUT/'dynamic.csv',index=False)
                print(row,flush=True)
    # Controlled freeze-length sensitivity with identical initial state.
    sensitivity=[]
    for freeze in (0,30,60):
        row,full,_=simulate(base,'D',familiarity(base,11),freeze=freeze)
        sensitivity.append(row); dump(OUT/f'freeze_{freeze}.json',full)
    pd.DataFrame(sensitivity).to_csv(OUT/'freeze.csv',index=False)


def pareto():
    ins=load_instance(DATA/'InstanzCPLEX_HCSRP_10_1.txt'); h=familiarity(ins,11)
    prev={int(i):tuple(x) for i,x in json.loads((OUT/'A1.json').read_text())['schedule'].items()}
    # Three explicitly represented objectives D,T,C; Tmax/A/S tie-break at tiny weight.
    payoff=[]; pool=[]
    for q in (0,1,3):
        w=np.zeros(6); w[q]=1
        ans=solve(ins,history=h,previous=prev,weights=w,limit=30)
        assert ans['validated']; cap=ans['metrics'][q]+1e-5
        tie=solve(ins,history=h,previous=prev,weights=(1,.01,.01,1,.001,.00001),epsilon={q:cap},limit=30)
        if tie['validated']: ans=tie
        payoff.append(ans['metrics']); pool.append(dict(method='payoff',parameter=q,solution=ans))
    arr=np.array(payoff); a=arr.min(0); b=arr.max(0); b=np.maximum(b,a+1.)
    dump(OUT/'payoff.json',dict(objectives=['D','T','Tmax','C','A','S'],rows=payoff,aspiration=a.tolist(),reservation=b.tolist()))
    for weight in (.1,.3,.5,.7,.9):
        w=(weight,(1-weight)/2,.001,(1-weight)/2,.001,.001)
        ans=solve(ins,history=h,previous=prev,weights=w,mode='chebyshev',aspiration=a,reservation=b,limit=30)
        if ans['validated']: pool.append(dict(method='chebyshev',parameter=weight,solution=ans))
    for cap in sorted(set([0.,float(a[3]),float(b[3]),*np.linspace(a[3],b[3],5)])):
        ans=solve(ins,history=h,previous=prev,weights=(1,0,0,0,0,0),epsilon={3:cap,1:60.},limit=30)
        if ans['validated']:
            tie=solve(ins,history=h,previous=prev,weights=(0,1,.001,1,.001,.00001),
                      epsilon={0:ans['metrics'][0]+1e-5,3:cap,1:60.},limit=30)
            if tie['validated']: ans=tie
            pool.append(dict(method='epsilon',parameter=cap,solution=ans))
        else: pool.append(dict(method='epsilon',parameter=cap,solution=ans))
    dump(OUT/'pareto.json',pool)
    rows=[]
    for j,item in enumerate(pool):
        ans=item['solution']; row=dict(id=j,method=item['method'],parameter=item['parameter'],status=ans['status'])
        if ans['validated']:
            row.update(zip(['D','T','Tmax','C','A','S'],ans['metrics']))
            row.update(seconds=ans['seconds'],gap=ans['gap'])
        rows.append(row)
    df=pd.DataFrame(rows); df.to_csv(OUT/'pareto.csv',index=False)
    loose=solve(ins,loose_m=True,limit=30); dump(OUT/'A1_loose_M.json',loose)
    print(df.to_string(index=False),flush=True)


def plot_schedule(ins,sol,path,title,epochs=()):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    ops=ins['ops']; d=ins['d']; sch={int(i):v for i,v in sol['schedule'].items()}
    colors=['#0072B2','#D55E00','#009E73','#CC79A7','#E69F00']
    plt.rcParams.update({'font.size':10,'pdf.fonttype':42,'svg.fonttype':'none'})
    fig,ax=plt.subplots(figsize=(6.1,4.15),layout='constrained')
    for p in sorted({o['patient'] for o in ops}):
        o=next(o for o in ops if o['patient']==p); ax.plot([o['e'],o['l']],[p,p],color='.8',lw=5,zorder=0)
    for v,route in enumerate(sol['routes']):
        loc=sol.get('origins',[0]*ins['k'])[v]; end=sol.get('available',[0]*ins['k'])[v]
        c=colors[v%len(colors)]; style=['-','--',':','-.'][v%4]
        for i in route:
            p=ops[i]['patient']; start=sch[i][1]; travel=d[loc][p]; departure=max(end,start-travel)
            ax.plot([end,departure],[loc,loc],ls=style,color=c,lw=.9)
            ax.plot([departure,start],[loc,p],ls=style,color=c,lw=.9)
            yy=p+(v-(ins['k']-1)/2)*.16
            ax.add_patch(Rectangle((start,yy-.1),ops[i]['duration'][v],.2,facecolor=c,edgecolor='black',lw=.3))
            if start>ops[i]['l']+1e-5: ax.plot([ops[i]['l'],start],[yy+.15]*2,color='#B2182B',lw=1.5)
            loc=p; end=start+ops[i]['duration'][v]
        ax.plot([end,end+d[loc][0]],[loc,0],ls=style,color=c,lw=.9,label=f'Caregiver {v+1}')
    ax.set(xlabel='Time (minutes)',ylabel='Patient / depot',title=title,yticks=range(len(ins['d'])-1))
    for t in epochs:
        ax.axvline(t,color='#655080',ls='-.',lw=.9,zorder=0)
        ax.text(t,0.02,f' {t} min',rotation=90,transform=ax.get_xaxis_transform(),fontsize=8,color='#655080',va='bottom')
    ax.legend(loc='lower center',bbox_to_anchor=(.5,1.01),ncol=3,fontsize=9,frameon=False)
    ax.set_title(title,pad=32,fontsize=10)
    ax.spines[['top','right']].set_visible(False)
    ax.grid(axis='x',alpha=.18)
    for ext in ('pdf','svg','png'): fig.savefig(str(path)+'.'+ext,dpi=180)
    plt.close(fig)


def plots():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':10,'pdf.fonttype':42,'svg.fonttype':'none'})
    ins=load_instance(DATA/'InstanzCPLEX_HCSRP_10_1.txt'); sol=json.loads((OUT/'A1.json').read_text())
    plot_schedule(ins,sol,FIG/'static_A1','Authentic benchmark A1: validated optimal schedule')
    coords=np.array(ins['coords']); fig,ax=plt.subplots(figsize=(5,4),layout='constrained')
    colors=['#0072B2','#D55E00','#009E73']
    for v,route in enumerate(sol['routes']):
        locs=[0]+[ins['ops'][i]['patient'] for i in route]+[0]
        ax.plot(coords[locs,0],coords[locs,1],['-o','--s',':^'][v],color=colors[v],lw=1,label=f'Caregiver {v+1}',ms=3)
    for p,(x,y) in enumerate(coords[:-1]): ax.annotate('0 (depot)' if p==0 else str(p),(x,y),xytext=({0:(6,-10),4:(-13,5),5:(5,4),7:(-10,-12),9:(3,-12),10:(-10,-12)}.get(p,(4,5))),textcoords='offset points',fontsize=9,bbox=dict(facecolor='white',edgecolor='none',alpha=.8,pad=.5))
    ax.margins(x=.14,y=.16)
    ax.set(xlabel='x (distance units)',ylabel='y (distance units)',title='A1 geographic routes',aspect='equal');ax.legend(loc='lower center',bbox_to_anchor=(.5,1.01),ncol=3,fontsize=8,frameon=False); ax.set_title('A1 geographic routes',pad=30)
    for ext in ('pdf','svg'): fig.savefig(FIG/f'routes_A1.{ext}')
    plt.close(fig)
    if (OUT/'dynamic.csv').exists():
        df=pd.read_csv(OUT/'dynamic.csv'); means=df.groupby('policy')[['D','T','unfamiliarity','shift_minutes']].mean()
        fig,axs=plt.subplots(2,2,figsize=(6.1,4.8),layout='constrained')
        for ax,col,title in zip(axs.flat,means.columns,['Travel distance','Total tardiness (min)','Unfamiliarity','Time revisions (min)']):
            bars=ax.barh(means.index,means[col],color=['#8797A4','#0072B2','#009E73','#D55E00'],height=.58)
            ax.bar_label(bars,fmt='%.2f',padding=4,fontsize=9)
            ax.set_xlim(0,max(means[col].max()*1.28,1))
            ax.invert_yaxis(); ax.set_title(title,fontsize=10,loc='left',fontweight='bold')
            ax.spines[['top','right','left']].set_visible(False); ax.grid(axis='x',alpha=.15); ax.set_axisbelow(True)
            if means[col].abs().max()<1e-8:
                ax.set_ylim(0,1); ax.text(.5,.5,'No recorded revisions',ha='center',transform=ax.transAxes,fontsize=9)
        for ext in ('pdf','svg'):fig.savefig(FIG/f'dynamic_policies.{ext}')
        plt.close(fig)
        obj=json.loads((OUT/'dynamic_11_D_1.json').read_text()); plot_schedule(obj['instance'],obj['solution'],FIG/'dynamic_D','Policy D: seed 11, day 1, arrivals at minute 180',epochs=(180,300))
    if (OUT/'pareto.csv').exists():
        df=pd.read_csv(OUT/'pareto.csv').dropna(subset=['D']); fig,ax=plt.subplots(figsize=(6,3.5),layout='constrained')
        for method,marker in [('payoff','s'),('chebyshev','o'),('epsilon','^')]:
            q=df[df.method==method];sc=ax.scatter(q.D,q.C,c=q['T'],cmap='viridis',marker=marker,s=45,label={'payoff':'Payoff','chebyshev':'Achievement','epsilon':'Epsilon constraint'}[method],vmin=df['T'].min(),vmax=max(1,df['T'].max()),edgecolor='black',lw=.4)
        ax.set(xlabel='Travel distance',ylabel='Unfamiliarity',title='Validated attainable schedules; colour = tardiness')
        ax.legend(loc='lower center',bbox_to_anchor=(.5,1.01),ncol=3,fontsize=9,frameon=False); ax.set_title('Attainable schedules on A1',pad=30); ax.margins(x=.08,y=.12); fig.colorbar(sc,ax=ax,label='Total tardiness (min)')
        for ext in ('pdf','svg'):fig.savefig(FIG/f'pareto.{ext}')
        plt.close(fig)


if __name__=='__main__':
    mode=sys.argv[1] if len(sys.argv)>1 else 'all'
    for name,fn in [('static',static),('dynamic',dynamic),('pareto',pareto),('plots',plots)]:
        if mode in (name,'all'): fn()
