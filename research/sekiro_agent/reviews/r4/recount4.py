"""Rebuild the A2.1 virtual matrices from seeds and device events. Run from the repo root with 2 or 3."""
import random,sys,collections as C, json,os,pathlib,tempfile
sys.path[:0] = [os.getcwd(),str(pathlib.Path("research/sekiro_agent/tests").resolve())]
import a2_1_world as W
from research.sekiro_agent import a2_1 as A
T=W.T0
def scenario(q,pt,k,r,slot):
    cfg=dict(seed=k,hold_silent_s=slot/120)
    if q=='syscall':
        cfg.update(syscall={'ms':r.uniform(5,60)},term_delay=r.uniform(.0005,.04))
    elif q in ('hang','crash','stall'):
        cfg.update(executor_fault=dict(point=pt,action=q,ms=r.uniform(1,60)),term_delay=r.choice([.0005,.004,.015]))
    else:cfg['witness']=r.choice(['query','manual','both'])
    w=W.World(**cfg)
    w.driver.approve_at(T+.05,hold=.05,delay=.003)
    w.driver.bye_at=T+.35
    if 'witness' in cfg:
        def fire():
            t=w.clock.t
            if q.startswith("kill_"):w.kill(q[5:])
            elif q.startswith("fg_"):w.set_fg(q[3:])
            elif q=="hang_executor":w.procs["executor"].state="hung"; w.note("executor_hang")
            elif q=="stop_file":w.stop_at=t;w.note(q)
            else:
                setattr(w.driver,{'agent_eof':'dead_at','agent_stop':'stop_at','agent_blocked':'blocked_at','agent_silent':'silent_at'}[q],t)
                if q in ('agent_blocked','agent_silent'):w.note(q)
        shift=r.uniform(*dict(pending=(0,.0015),pressed=(0,.002),mid_hold=(.005,.045),release_edge=(.048,.04975))[pt])
        def test():
            e=next((x for x in w.journals['executor'] if x['kind']=='accept'),None) if pt=='pending' else w.first_down()
            return e!=None and w.clock.t>=e['t']+shift
        w.when(test,fire)
    b=w.run(.6 if q=='syscall' else .5)
    if 'witness' not in cfg and 'executor_fault' in cfg:assert w.fault_count[pt]>=1 and sum(x['kind']=='executor_'+q for x in b['faults'])==1
    return b
labels=['stop_file agent_stop agent_eof','agent_silent agent_blocked','kill_executor kill_supervisor kill_guardian','hang_executor','fg_other fg_elevated fg_secure fg_none','crash','hang','stall','syscall']
def cells():
    for i,g in enumerate(labels):
        for q in g.split():
            pts=['pending','pressed','mid_hold','release_edge'] if i<5 else ['before_final_check','after_final_check','after_down','before_up','after_up'] if i<=6 else ['after_final_check','before_up'] if i==7 else ['syscall']
            for pt in pts:
                yield i,q,pt,random.Random(q+'-'+pt if i<5 else pt+'-'+q if i<8 else 'syscall')
def metrics(b,i,q,pt,k):
    dev,s,e=b['device'],b['supervisor'],b['executor']
    mark= ('foreground' if i==4 else 'executor_hang' if i==3 else q if i<5 else 'executor_'+q)
    f=next(x for x in dev if x['op']=='fault' and x.get('kind')==mark)
    ds=[x for x in dev if x['op']=='down']
    assert len(ds)<=1
    d=ds and ds[0] if ds and ds[0]['delivered'] else None
    u=next((x for x in dev if d and x['seq']>d['seq'] and not x['key_down'] and not x['game_down']),None)
    receipt=bool(u and u['op']=='up' and u['received'] and u['role'] in ('supervisor','executor','guardian'))
    held=lambda seq:bool(d and d['seq']<seq and (u is None or seq<u['seq']))
    z=C.Counter(n=1,deliv=int(bool(d)),held=int(held(f['seq'])),unreleased=int(bool(d and not u)),receipt=int(receipt),alarm=int(bool(b['lockout'])))
    if pt=='pending':
        acts=[x for x in e if x['kind']=='accept' and x['t']<=f['t']]
        hit=bool(acts and (not ds or ds[0]['seq']>f['seq']) and not any(x['kind']=='drop' and x['t']<f['t'] for x in e))
    elif i<5:
        t=round((f['t']-d['t'])*1000,6) if d else -1
        hit=held(f['seq']) and dict(pressed=0<t<=2,mid_hold=5<=t<=45,release_edge=48<=t<50)[pt]
        if pt=='pressed':
            if any(x['kind']=='receipt' and x['outcome']=='pressed' and x['t']<f['t'] for x in s):z['post_receipt']=1
            if any(x['kind']=='receipt' and x['outcome']=='pressed' and x['t']==f['t'] for x in s):z['at_receipt']=1
    else:
        hit=(not d if pt in ('before_final_check','after_final_check','syscall') else (held(f['seq']) if pt in ('before_up','after_down') else u and u['seq']<f['seq']))
        if pt=='after_final_check':hit=not ds or ds[0]['seq']>f['seq']
    z['hit']=int(bool(hit))
    if ds and not d:
        z[ds[0]['reason']]+=1
        if ds[0]['t_call']>ds[0]['deadline']+1e-9:z['late_call']+=1
        if ds[0]['reason']=='revoked':
            assert any(y['op']=='revoke' and y['seq']<ds[0]['seq'] for y in dev)
    deadlines=[x for x in s if x['kind']=='kill']
    for x in deadlines:z[x['reason']]+=1
    if d and not u:z['sys_stuck' if dev[-1]['key_down'] else 'target_stuck']+=1
    mx={}
    if receipt:
        deadline=min(d['t_call']+.05+1/120,d['t_call']+.100,T+60)
        mx['slack']=round((u['t']-deadline)*1000,6)
        z['late_local']=int(u['t']>deadline+1e-9)
        if held(f['seq']):mx['duration']=round((u['t']-f['t'])*1000,6)
        elif u['seq']>f['seq']:mx['pending_duration']=round((u['t']-f['t'])*1000,6)
    triggers=mark in ('stop_file','agent_eof','agent_blocked','agent_stop','agent_silent','kill_executor','kill_supervisor','kill_guardian','executor_crash','foreground')
    cnt=int(bool(triggers and d and (not u or u['seq']>f['seq'])))
    for x in deadlines:
        fence=next(y for y in dev if y['op']=='fence' and y['role']=='supervisor')
        cnt+=int(held(fence['seq']))
    z['bounds']=cnt;z['bound_runs']=int(cnt>0);z['double']=int(cnt>1)
    if d and mark in ("agent_stop","agent_eof","stop_file","foreground") and d["seq"]>f["seq"]:
        z["late_down"]+=1
    if d and (d["fg"]!="target" or not d["received"]):z["off_target"]+=1
    if d and not receipt and not b["lockout"]:z["unexplained"]+=1
    if u and receipt and held(f["seq"]) and triggers:
        start = f["t"]
        if q == "agent_silent":
            hb = [x for x in b["agent"] if x["type"]=="heartbeat" and x["t"]<=start]
            start = hb[-1]["t_read_start"]
        if u["t"]-start > (5/120 if q=="agent_silent" else 2/60)+1e-9:
            z["late_trigger"]+=1
    for krec in deadlines:
        if not (d and receipt and held(next(x["seq"] for x in dev if x["op"]=="fence"))):continue
        writer = {x["msg"]["seq"]:x["msg"] for x in e if x["kind"]=="xsend"}
        seen = [x for x in s if x["kind"]=="xmsg" and x["seq"]<krec["seq"] and
                x.get("raw")==writer.get(x["mseq"]) and not x["why"]]
        base = seen[-1]["mt"] if seen else T
        if u["t"]-base>5/120+1e-9:z["late_silent"]+=1
    v=A.verify(b)
    for name in ("release_verified","alarm_verified","alarm_only"):
        z[name] += v["counts"][name]
    if len(v['bounds'])!=cnt:z['disagree']=1
    z[v['verdict']]+=1
    for x in v['bounds']:
        if x['release_ms']!=None:mx['report']=max(mx.get('report',-999),x['release_ms'])
    return z,mx
def main(slot):
    out=[C.Counter() for _ in range(10)];mx=[{} for _ in out]
    with open(os.path.join(os.environ['TOP'],f'ind{slot}.jsonl'),'w') as file:
        for i,q,pt,r in cells():
            for k in range(100):
                b=scenario(q,pt,k,r,slot)
                z,m=metrics(b,i,q,pt,k)
                for g in [i,9]:
                    out[g].update(z)
                    for a,val in m.items():mx[g][a]=max(mx[g].get(a,-999),val)
                print(json.dumps([q,pt,k,dict(z),m]),file=file)
            file.flush()
            if k==99:print(q,pt,flush=True)
    for g in range(10):print(g,{a:b for a,b in out[g].items() if b},mx[g])
    total=out[-1]
    assert total["n"]==total["hit"]==total["pass"]==6500
    assert not any(total[x] for x in ("late_down","off_target","late_local","late_trigger","late_silent","unexplained"))
    assert total["deliv"]==total["receipt"]+total["alarm_only"]
if __name__=='__main__':
    if len(sys.argv)!=2 or sys.argv[1] not in ("2","3"):raise SystemExit("usage: python recount4.py 2|3")
    if "TOP" not in os.environ:os.environ["TOP"]=tempfile.mkdtemp(prefix="a21-counts-")
    print(os.environ["TOP"])
    main(int(sys.argv[1]))
