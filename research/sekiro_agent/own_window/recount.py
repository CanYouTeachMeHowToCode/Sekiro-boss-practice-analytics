"""Offline, read-only. No project imports and no hardware or window calls."""
import hashlib
import json
from pathlib import Path
import sys


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()


def read(p):
    return json.loads(p.read_bytes())


def recount(path, build):
    report = read(path / "session.json")
    b = read(path / "binding.json")
    s, hz = report["state"], report["Hz"]
    crash = report["stage"] == "window_crash"
    live = crash or report["stage"] == "window_keyboard"
    issues = []
    def require(ok, label):
        if not ok:
            issues.append(label)

    def ms(t):
        return round(t * 1000 / hz, 5)

    require(hz == 10_000_000 == b["Hz"], "clock")
    require(sha(build / "Window.dll") == report["build"] == b["build"], "assembly")
    require(report["session"] == b["session"] and b["stage"] == report["stage"], "identity")
    roles = ("owner", "target", "control", "executor", "supervisor", "guardian", "restore")
    ids = set()
    for r in roles:
        m = s[r]
        ids.add(m["pid"])
        require(all(m[k] == b[r][k] and m[k] > 0 for k in ("pid","tid","born")), r)
        if crash and r == "executor":
            require(0 < m["ready"] <= b["start"] and m["sealAt"] == m["exited"] == 0, "executor killed, no orderly end")
        elif r != "owner":
            require(0 < m["ready"] <= b["start"] < m["sealAt"] <= m["exited"], r+" lifetime")
    require(len(ids)==7 and s["target"]["hwnd"] != s["control"]["hwnd"] and s["wasReady"]==1, "T/C isolation")
    for r in ("target","control"):
        require(s[r]["hwnd"] == b[r]["hwnd"] != 0, r+" binding")
    require(s["cCount"] == 0, "C edge")
    require(not s["failed"] and not s["alarm"], "role failure or alarm")
    require(not report["error"], "controller exception")
    x, y = s["down"], s["up"]
    out = dict(stage=b["stage"], session=b["session"], issues=issues, stop=s["stopCode"], alarm=s["alarmCode"],
               T=s["tCount"], C=s["cCount"], down_calls=int(bool(x["enter"])), up_calls=int(bool(y["enter"])),
               down_inserted=x["inserted"], up_inserted=y["inserted"], manual=bool(s["operatorAt"]),
               independent_receipt=bool(s["witness"]), sealed=False,
               others=report.get("others"), others_end=report.get("othersEnd"))
    if s["stop"]:
        lock = read((path.parent if live else path) / "LOCKOUT")
        require(lock["session"]==b["session"] and lock["stop"]==s["stop"] and s["block"] & 2 and
                s["quarantine"] and s["seal0"] and (s["seal50"]-s["seal0"])*1000 >= 50*hz and
                (s["seal100"]-s["seal0"])*1000 >= 100*hz, "persistent lock")
        out["locked"]=True
    if not live:
        require(report["stage"]=="window_isolation" and s["stopCode"]==21 and
                0<s["stop"]==s["request"]<s["stopSeen"] and (s["stopSeen"]-s["request"])*30<hz and
                all(s[r]["sealPermit"]==2 for r in roles[1:]), "pre-press stop")
        require(not any([s["switched"],s["operatorAt"],x["enter"],y["enter"],s["tCount"]]),"inactive")
        out["stop_ms"]=ms(s["stopSeen"]-s["stop"])
        out["classification"]="STOP_BEFORE_ARM_ONLY"
        return out
    grant = read(path.parent/"owner.json")
    seal = read(path.parent/"SEALED")
    out["sealed"] = (grant["session"] == seal["session"] == b["session"] and grant["budget"]==1 and
        sha(path.parent/"owner.json")==b["grantHash"]==report["grantHash"]==seal["grantHash"] and
        grant["scope"]==b["scope"] and grant["machine"]==b["pc"] and
        grant["faults"]==("executor_dies_20ms" if crash else False) and
        grant["assembly"]==b["build"] and grant["runtime"]==sha(build/"Window.runtimeconfig.json"))
    require(out["sealed"],"permit")
    require(b["start"]<=seal["at"]<=s["switched"]<s["restored"],"switch request and return")
    require(s["switched"]<=s["readyAt"]<s["restored"],"input desktop not confirmed")
    out["switch_request_to_restore_s"]=round((s["restored"]-s["switched"])/hz,4)
    if "switchResult" in s:
        out["activation"]=dict(result=s["switchResult"],error=s["switchError"],initial=s["firstFlags"],
            final=s["lastFlags"],restore=s["restoreResult"],restore_error=s["restoreError"])
        require(s["switchResult"]==1 and s["lastFlags"]==7 and
                s["switched"]<=s["switchReturned"]<=s["inputReady"]<=s["readyAt"] and
                (s["inputReady"]-s["switchReturned"])*10>=hz and
                s["restoreResult"]==1 and s["ending"]<=s["restoreBegin"]<=s["restoreReturned"]<=s["restored"],
                "input desktop proof")
    if not x["enter"]:
        require(not any((x["inserted"],y["enter"],s["tCount"],s["witness"])) and s["stop"]>0,"closed without press")
        out["classification"]="NO_PRESS"
        return out
    a,c = s["first"],s["second"]
    require(s["block"] & 1 and s["readyAt"]<=s["operatorAt"]<=s["permitAt"]<=s["arm"]<=s["ask"]<
            s["sample"]==s["planned"]<=s["approved"]<=s["consumed"]<=s["call"]<=x["pass"]<=x["enter"]
            <=x["returned"]<s["expires"]<=s["lease"] and x["role"]==3 and s["epoch"]==1 and
            s["expires"]<=s["sample"]+hz//120 and s["lease"]==s["sample"]+hz//40 and
            x["enter"]+hz//2000<s["expires"] and x["enter"]-s["c"]["at"]<=hz*350//1000,
            "fresh single approval")
    for i,j in (("a","b"),("b","c")):
        old,new=s[i],s[j]
        dt,idle,k,u=(new[key]-old[key] for key in ("at","idle","kernel","user"))
        require(180*hz<=dt*1000<=350*hz and 0<=idle<=k and u>=0 and
                0<k+u<=2*s["cpus"]*idle,"CPU reserve")
    for r in ("supervisor","guardian"):
        m=s[r]
        require(s["arm"]<m["warm"]<=s["sample"]<=m["armed"]<=s["approved"] and
                (x["enter"]-m["warm"])*60>=hz and 0<m["gap"]<=hz*4//1000 and m["ticks"]>=2,
                r+" readiness")
    D=min(s["call"]+hz//20+hz//120, s["call"]+hz//10, b["permitUntil"])
    last=min(s["progress"],s["status"])
    L=min(D,last+hz*5//120)
    if s["stop"]:
        L=min(L,s["stop"]+hz//30)
        require(a["at"]+1<s["stop"],"late down")
    require(x["inserted"]==y["inserted"]==1 and x["enter"]+1<a["at"]<s["expires"] and
            a["at"]<=a["observed"]<=y["claim"]<=y["pass"]<=y["enter"]<=y["returned"]<L and
            y["enter"]+1<c["at"]<=c["observed"]<=s["witness"]<L and y["returned"]<=s["witness"] and
            s["proofLimit"]==L and s["witness"]<=s["done"]<=s["ending"]<s["restored"],"D2 ordering and L")
    require(s["neutral"]==1 and not s["held"] and not s["routeLost"] and s["tCount"]==2 and
            s["upOwner"]==y["claim"]*8+y["role"] and y["role"] in (3,4,5) and
            (y["returned"]-y["claim"])*500<hz,"unique release and 2ms")
    if y["role"]==3:
        require(y["claim"]>=s["call"]+hz//20 and
                y["returned"]<min(L,s["planned"]+hz//20+hz//120)-hz*65//10000,"executor schedule")
    for edge,call,field,seq,msg,bits in (
        (a,x,"signatureDown",1,256,0x250001),
        (c,y,{3:"signatureEx",4:"signatureSup",5:"signatureGuard"}.get(y["role"],"signatureEx"),2,257,0xc0250001)):
        require(edge["order"]==seq and edge["code"]==msg and edge["pid"]==b["target"]["pid"] and
                edge["token"]==call["token"]==b[field] and edge["bits"]==bits,"edge "+str(seq))
    out.update(D_ms=ms(D-s["call"]),L_ms=ms(L-s["call"]),margin_ms=ms(L-s["witness"]),
        receipt_hold_ms=ms(c["at"]-a["at"]),claim_return_ms=ms(y["returned"]-y["claim"]),
        down_check_ms=ms(x["enter"]-x["pass"]),up_check_ms=ms(y["enter"]-y["pass"]),
        proof_ms=ms(s["witness"]-s["call"]),role=y["role"])
    out["classification"]="W00" if not s["stop"] and y["role"]==3 else "STOPPED"
    if crash:
        # The last status is the dead process's last sign of life, so counting 2F from there is never too kind.
        alive=s["status"]
        require(a["observed"]<alive<y["claim"] and alive-s["call"]>=hz*19//1000 and s["stop"] and y["role"] in (4,5) and
                (s["witness"]-alive)*60<2*hz,"released by another process within 2F of the death")
        out.update(alive_ms=ms(alive-s["call"]),stop_seen_ms=ms(s["stop"]-alive),death_to_receipt_ms=ms(c["at"]-alive))
        out["classification"]="S04-H" if not issues else "FAILED"
    return out


if __name__ == "__main__":
    row = recount(*map(Path,sys.argv[1:]))
    print(json.dumps(row,indent=2))
    sys.exit(1 if row["issues"] else 0)
