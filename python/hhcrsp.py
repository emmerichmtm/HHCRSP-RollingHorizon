"""Operation-node HHCRSP, using SciPy/HiGHS. Indices are zero based internally.

Original data are parsed as numbers, never executed. Preferred deadlines are soft.
Each double-service patient's operations must use different caregivers.
"""
from pathlib import Path
import re, json, time
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix


def load_instance(path):
    text = Path(path).read_text()
    def scalar(key):
        return int(re.search(r'\b'+key+r'\s*=\s*(\d+)', text)[1])
    n, k, s = (scalar(t) for t in ('nbNodes','nbVehi','nbServi'))
    def array(key, shape):
        value = re.search(r'(?m)^'+key+r'\s*=\s*(.*?);', text, re.S)[1]
        nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?',value)]
        return np.array(nums).reshape(shape)
    r,a,d,p = array('r',(n,s)),array('a',(k,s)),array('d',(n,n)),array('p',(n,k,s))
    e,l,lo,hi = [array(t,(n,)) for t in ('e','l','mind','maxd')]
    ops=[]
    for patient in range(1,n-1):
        for service in np.flatnonzero(r[patient]):
            ops.append(dict(patient=patient,service=int(service),e=float(e[patient]),l=float(l[patient]),
                            duration=p[patient,:,service].tolist(),eligible=np.flatnonzero(a[:,service]).tolist()))
    pairs=[]
    for patient in range(1,n-1):
        js=[j for j,o in enumerate(ops) if o['patient']==patient]
        assert len(js) in (1,2)
        if len(js)==2: pairs.append((js[0],js[1],float(lo[patient]),float(hi[patient])))
    coords=[]
    for axis in ('x','y'):
        m=re.search(r'//'+axis+r'=\{([^}]+)\}',text)
        coords.append([float(t) for t in m[1].split(',')] if m else [0]*n)
    return dict(name=Path(path).stem,ops=ops,pairs=pairs,d=d.tolist(),k=k,coords=list(map(list,zip(*coords))))


class MILP:
    def __init__(self):
        self.lb=[]; self.ub=[]; self.integer=[]; self.rows=[]; self.lower=[]; self.upper=[]
    def var(self,lo=0,hi=np.inf,integer=0):
        j=len(self.lb); self.lb.append(lo); self.ub.append(hi); self.integer.append(integer); return j
    def con(self,row,lo=-np.inf,hi=np.inf):
        self.rows.append(row); self.lower.append(lo); self.upper.append(hi)
    def solve(self,c,limit=60,solver_log=False):
        row=[]; col=[]; val=[]
        for i,r in enumerate(self.rows):
            for j,v in r.items(): row.append(i); col.append(j); val.append(v)
        mat=coo_matrix((val,(row,col)),shape=(len(self.rows),len(self.lb))).tocsc()
        obj=np.zeros(len(self.lb))
        for j,v in c.items(): obj[j]=v
        t=time.perf_counter()
        res=milp(obj,integrality=np.array(self.integer),bounds=Bounds(self.lb,self.ub),
                 constraints=LinearConstraint(mat,self.lower,self.upper),
                 options=dict(time_limit=float(limit),mip_rel_gap=1e-7,disp=solver_log))
        return res,time.perf_counter()-t


def combine(expressions,weights):
    out={}
    for expr,w in zip(expressions,weights):
        for j,v in expr.items(): out[j]=out.get(j,0)+w*v
    return out


def solve(ins, active=None, origins=None, available=None, history=None, previous=None,
          fixed=None, completed=None, weights=(1/3,1/3,1/3,0,0,0), limit=60,
          mode='weighted', aspiration=None, reservation=None, epsilon=None, loose_m=False,
          baseline_cutoff=None, solver_log=False):
    # This optional bound is valid for the unchanged static equal-third objective.
    # The caller must supply the objective of an independently validated incumbent.
    if baseline_cutoff is not None:
        if (mode != 'weighted' or tuple(weights)!=(1/3,1/3,1/3,0,0,0)
            or any(t is not None for t in (active,origins,available,history,previous,fixed,completed,epsilon))
            or not np.isfinite(baseline_cutoff) or baseline_cutoff <= 0):
            raise ValueError('baseline_cutoff requires a positive static equal-third incumbent objective')
    ops=ins['ops']; k=ins['k']; active=list(range(len(ops))) if active is None else list(active)
    origins=[0]*k if origins is None else list(origins)
    available=[0.]*k if available is None else list(available)
    history={} if history is None else history; previous={} if previous is None else previous
    fixed={} if fixed is None else fixed; completed={} if completed is None else completed
    d=np.array(ins['d']); m=MILP(); y={}; x={}; b={}; z={}; dev={}
    # Earliest feasible difference-network solution needs at most n positive arcs.
    # Includes previous/fixed times, to retain a stability-optimal solution in this box.
    base=max([0]+available+[o['e'] for o in ops]+[v[1] for v in previous.values()]+[v[1] for v in fixed.values()]+[v[1] for v in completed.values()])
    step=max([1]+[max(o['duration'])+float(d.max()) for o in ops]+[v[3] for v in ins['pairs']])
    U=base+(len(ops)+2)*step
    lo={i:ops[i]['e'] for i in active}; up={i:U for i in active}
    if baseline_cutoff is not None:
        # 2*z_i <= T + z_max <= 3*Z, since distance is nonnegative.
        assert np.all(d >= 0)
        for i in active:
            up[i]=min(up[i],ops[i]['l']+1.5*(baseline_cutoff+1e-6))
    for a,c,L,H in ins['pairs']:
        if a in completed and c in lo:
            lo[c]=max(lo[c],completed[a][1]+L); up[c]=min(up[c],completed[a][1]+H)
        if c in completed and a in lo:
            lo[a]=max(lo[a],completed[c][1]-H); up[a]=min(up[a],completed[c][1]-L)
    for i in active:
        if i in fixed: lo[i]=up[i]=fixed[i][1]
        if lo[i]>up[i]+1e-7: return dict(status=2,message='inconsistent temporal bounds',validated=False)
        b[i]=m.var(lo[i],up[i]); z[i]=m.var()
        m.con({z[i]:1,b[i]:-1},lo=-ops[i]['l'])
        for v in ops[i]['eligible']:
            y[i,v]=m.var(0,1,1)
            if i in fixed: m.con({y[i,v]:1},int(v==fixed[i][0]),int(v==fixed[i][0]))
        m.con({y[i,v]:1 for v in ops[i]['eligible']},1,1)
        if i in previous:
            dev[i]=m.var(); t=previous[i][1]
            m.con({dev[i]:1,b[i]:-1},lo=-t); m.con({dev[i]:1,b[i]:1},lo=t)
    tmax=m.var()
    for i in active: m.con({tmax:1,z[i]:-1},lo=0)
    distance={}
    for v in range(k):
        nodes=[i for i in active if (i,v) in y]
        for a in [-1]+nodes:
            for c in nodes+[-2]:
                if a==c or (a>=0 and c>=0 and ops[a]['patient']==ops[c]['patient']): continue
                ia=origins[v] if a==-1 else ops[a]['patient']
                ic=0 if c==-2 else ops[c]['patient']
                travel=float(d[ia,ic]); j=m.var(0,1,1); x[v,a,c]=j; distance[j]=travel
                if c>=0:
                    if a==-1:
                        M=max(0,available[v]+travel-lo[c]); M=10*U if loose_m else M
                        m.con({b[c]:1,j:-M},lo=available[v]+travel-M)
                    else:
                        dur=ops[a]['duration'][v]
                        M=max(0,up[a]+dur+travel-lo[c]); M=10*U if loose_m else M
                        m.con({b[c]:1,b[a]:-1,j:-M},lo=dur+travel-M)
        m.con({j:1 for (vv,a,c),j in x.items() if vv==v and a==-1},1,1)
        m.con({j:1 for (vv,a,c),j in x.items() if vv==v and c==-2},1,1)
        for i in nodes:
            row={j:1 for (vv,a,c),j in x.items() if vv==v and c==i}; row[y[i,v]]=-1; m.con(row,0,0)
            row={j:1 for (vv,a,c),j in x.items() if vv==v and a==i}; row[y[i,v]]=-1; m.con(row,0,0)
    for a,c,L,H in ins['pairs']:
        if a in b and c in b: m.con({b[c]:1,b[a]:-1},L,H)
        for v in range(k):
            row={y[i,v]:1 for i in (a,c) if (i,v) in y}
            occupied=sum(int(i in completed and completed[i][0]==v) for i in (a,c))
            if row: m.con(row,hi=1-occupied)
    continuity={j:1-history.get((ops[i]['patient'],v),0.) for (i,v),j in y.items()}
    changes={j:float(v!=previous[i][0]) for (i,v),j in y.items() if i in previous}
    expr=[distance,{j:1 for j in z.values()},{tmax:1},continuity,changes,{j:1 for j in dev.values()}]
    if epsilon:
        for q,cap in epsilon.items(): m.con(expr[int(q)],hi=cap)
    c=combine(expr,weights)
    if baseline_cutoff is not None:
        m.con(c,hi=baseline_cutoff+1e-6)
    if mode=='chebyshev':
        eta=m.var(-np.inf); scales=np.array(weights)/(np.array(reservation)-np.array(aspiration))
        assert np.all(np.array(reservation)>np.array(aspiration)) and np.all(np.array(weights)>0)
        for q in range(6):
            row={j:scales[q]*v for j,v in expr[q].items()}; row[eta]=-1
            m.con(row,hi=scales[q]*aspiration[q])
        c=combine(expr,0.001*scales); c[eta]=1
    res,seconds=m.solve(c,limit,solver_log)
    if res.x is None: return dict(status=int(res.status),message=res.message,seconds=seconds,validated=False)
    routes=[]; schedule={}
    for v in range(k):
        nxt={a:c for (vv,a,c),j in x.items() if vv==v and res.x[j]>.5}
        route=[]; a=-1
        while nxt[a]!=-2:
            a=nxt[a]; assert a not in route; route.append(a)
            schedule[a]=(v,float(res.x[b[a]]))
        routes.append(route)
    ans=dict(status=int(res.status),message=res.message,seconds=seconds,
             objective=float(res.fun),lower_bound=float(res.mip_dual_bound),gap=float(res.mip_gap),
             nodes=int(res.mip_node_count),routes=routes,schedule=schedule,origins=origins,available=available,
             upper_time=U,variables=len(m.lb),constraints=len(m.rows))
    if baseline_cutoff is not None:
        ans['baseline_cutoff']=baseline_cutoff
        ans['tightened_upper_times']=up
    metrics=validate(ins,ans,active,completed,fixed,history,previous)
    ans.update(metrics=metrics,validated=True)
    return ans


def validate(ins,solution,active=None,completed=None,fixed=None,history=None,previous=None):
    """Independently reconstruct routes and objective values from returned decisions."""
    ops=ins['ops']; active=set(range(len(ops))) if active is None else set(active)
    completed=completed or {}; fixed=fixed or {}; history=history or {}; previous=previous or {}
    sch={int(i):v for i,v in solution['schedule'].items()}; d=ins['d']; seen=[]; D=0; tol=2e-4
    for v,route in enumerate(solution['routes']):
        loc=solution['origins'][v]; time0=solution['available'][v]
        for i in route:
            assert i in active and i not in seen; seen.append(i)
            assert v in ops[i]['eligible'] and sch[i][0]==v
            travel=d[loc][ops[i]['patient']]; D+=travel
            assert sch[i][1]+tol>=max(time0+travel,ops[i]['e'])
            loc=ops[i]['patient']; time0=sch[i][1]+ops[i]['duration'][v]
        D+=d[loc][0]
    assert set(seen)==active
    all_s={**completed,**sch}
    for a,c,L,H in ins['pairs']:
        if a in all_s and c in all_s:
            assert all_s[a][0]!=all_s[c][0]
            assert L-tol<=all_s[c][1]-all_s[a][1]<=H+tol
    for i,v in fixed.items(): assert sch[i][0]==v[0] and abs(sch[i][1]-v[1])<=tol
    late=[max(0,sch[i][1]-ops[i]['l']) for i in seen]
    C=sum(1-history.get((ops[i]['patient'],sch[i][0]),0.) for i in seen)
    A=sum(sch[i][0]!=previous[i][0] for i in seen if i in previous)
    S=sum(abs(sch[i][1]-previous[i][1]) for i in seen if i in previous)
    return [float(D),float(sum(late)),float(max(late,default=0)),float(C),float(A),float(S)]


def dump(path,value):
    Path(path).write_text(json.dumps(value,indent=2,default=lambda x:float(x)),encoding='utf8')
