"""The blind labelling page of the M8 measurement (research/failure_attribution/plan_m8.md, step 3), on 127.0.0.1.

Usage: python -I m8_label.py <out dir> [port]     (default 8792; <out dir> is m8_measure.py prepare's)

Until the labels are sealed the page is sent segments.json, and samples.json once every segment is marked done: never the
program's responses, outcomes, settlement or the samples' groups (they stay on disk).
  1. the continuous segments (first): the owner taps every hit of the boss in each segment as it plays slowly, then gives
     each its type, response and outcomes; saved to segments_truth.csv
  2. the samples: each is a hit named by its time, move and place; the owner labels the response and the outcomes, or
     "can't tell"; saved to samples_truth.csv
  3. sealing: m8_measure.py's seal(), once nothing is missing
  4. the recheck, after m8_measure.py score: the differences (recheck.json) with the program's answers. A label changed now
     goes to the same tables; the sealed copies stay as they are
Every change is checked and written by the server before the page shows it, one at a time in the order it was made: an undo
waits for the tap it undoes, and an edit, another segment or the seal for every tap before it; a tap that could not be saved is
named until it is saved or dropped. After the seal a page opened before it can no longer save (its stage is stale). activity.csv keeps when each label was saved, to tell how long it took.
"""
import csv
import json
import os
import re
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m8_measure as mm  # noqa: E402

LOCK = threading.Lock()


class Refused(Exception):
    """A change the server does not save; the page shows why."""


class Labels:
    """The labels of one <out dir>."""

    def __init__(self, out):
        self.out = Path(out)
        self.manifest = mm.load(self.out, "manifest")
        self.segments = mm.load(self.out, "segments")
        self.samples = mm.load(self.out, "samples")
        self.videos = {r["name"]: Path(r["video"]) for r in self.manifest["config"]["recordings"]}

    def sealed(self):
        return (self.out / "sealed").exists()

    def rows(self, name):
        return mm.read_csv(self.out / f"{name}.csv")

    def write(self, name, data):
        path = self.out / f"{name}.csv"
        tmp = Path(f"{path}.tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=mm.TABLES[name], lineterminator="\n")
            w.writeheader()
            w.writerows(data)
        os.replace(tmp, path)

    def done(self):
        path = self.out / "segments_state.json"
        return json.loads(path.read_text(encoding="utf-8"))["done"] if path.exists() else []

    def set_done(self, done):
        mm.save(self.out / "segments_state.json", {"done": sorted(done)})

    def all_done(self):
        return set(self.done()) == {s["id"] for s in self.segments}

    def log(self, stage):
        path = self.out / ("recheck_activity.csv" if self.sealed() else "activity.csv")
        new = not path.exists()
        with open(path, "a", encoding="utf-8", newline="") as fh:
            fh.write(("time,stage\n" if new else "") + f"{now()},{stage}\n")

    def check_stage(self, body):
        if bool(body.get("recheck")) != self.sealed():
            raise Refused("标注已经封存了。刷新页面，进入复核。" if self.sealed() else "还没封存，刷新页面再标。")

    def mark(self, b):
        """Add, change or delete a mark. One just tapped has no labels yet, and reopens its segment."""
        self.check_stage(b)
        data, seg = self.rows("segments_truth"), str(b["segment"])
        mine = [r for r in data if r["segment"] == seg]
        if b.get("delete"):
            left = [r for r in data if not (r["segment"] == seg and r["mark"] == str(b["mark"]))]
            if len(left) == len(data):
                raise Refused("这一下已经不在了，刷新页面看看。")
            self.write("segments_truth", left)
            self.log("segments")
            return {}
        if b.get("mark") and str(b["mark"]) not in {r["mark"] for r in mine}:
            raise Refused("这一下已经不在了，刷新页面看看。")
        if b.get("tap") and b.get("again"):             # saved the first time after all, only the answer was lost
            if before := next((r for r in mine if r["video_t"] == f"{float(b['video_t']):.3f}" and not r["response"]), None):
                return {"row": before}
        mark = str(b.get("mark") or max([int(r["mark"]) for r in mine] + [0]) + 1)
        row = {"segment": seg, "mark": mark, "video_t": f"{float(b['video_t']):.3f}", "type": b.get("type", ""),
               "response": b.get("response", ""), "outcomes": " ".join(b.get("outcomes", [])),
               "uncertain": "1" if b.get("uncertain") else "0", "note": b.get("note", ""), "updated": now()}
        problem = mm.place_problem(row, self.segments) or (None if b.get("tap") else mm.label_problem(row, with_type=True))
        if problem:
            raise Refused(problem)
        data = [r for r in data if not (r["segment"] == seg and r["mark"] == mark)] + [row]
        data.sort(key=lambda r: (int(r["segment"]), float(r["video_t"])))
        self.write("segments_truth", data)
        if b.get("tap"):
            self.set_done(set(self.done()) - {int(seg)})
        self.log("segments")
        return {"row": row}

    def finish(self, b):
        """Mark a segment done, or open it again."""
        self.check_stage(b)
        done, seg = set(self.done()), int(b["segment"])
        if b["done"]:
            mine = [r for r in self.rows("segments_truth") if r["segment"] == str(seg)]
            left = sum(1 for r in mine if mm.label_problem(r, with_type=True))
            if left:
                raise Refused(f"这一段还有 {left} 下没标完。")
            if not mine and not b.get("empty"):
                raise Refused("这一段一下都没记。")
            done.add(seg)
        else:
            done.discard(seg)
        self.set_done(done)
        self.log("segments")
        return {"done": sorted(done), "samples": self.samples if self.all_done() else []}

    def sample(self, b):
        self.check_stage(b)
        if not self.all_done():
            raise Refused("先把所有连续段标完。")
        if b["sample"] not in {s["id"] for s in self.samples}:
            raise Refused(f"没有样本 {b['sample']}")
        row = {"sample": b["sample"], "response": b.get("response", ""), "outcomes": " ".join(b.get("outcomes", [])),
               "note": b.get("note", ""), "updated": now()}
        if problem := mm.label_problem(row):
            raise Refused(problem)
        data = [r for r in self.rows("samples_truth") if r["sample"] != b["sample"]] + [row]
        self.write("samples_truth", sorted(data, key=lambda r: r["sample"]))
        self.log("samples")
        return {"row": row}

    def seal(self, b):
        self.check_stage(b)
        try:
            mm.seal(self.out)
        except SystemExit as ex:
            raise Refused(str(ex)) from None
        return {}

    def start(self, b):
        """When labelling of a stage starts or goes on after a break: the time before the first save counts too."""
        self.log("samples" if b.get("stage") == "samples" else "segments")
        return {}

    def page(self):
        """What the page is sent."""
        recheck = self.out / "recheck.json"
        return {"segments": self.segments, "samples": self.samples if self.all_done() else [], "sampleCount": len(self.samples),
                "marks": self.rows("segments_truth"), "done": self.done(), "sealed": self.sealed(),
                "labels": {r["sample"]: r for r in self.rows("samples_truth")}, "mode": self.manifest["mode"],
                "recheck": json.loads(recheck.read_text(encoding="utf-8")) if self.sealed() and recheck.exists() else None}


def now():
    return datetime.now().isoformat(timespec="seconds")


PAGE = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>M8 测量：盲标</title>
<style>
body{margin:0;font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif;background:#16181d;color:#e6e6e6}
#wrap{display:flex;height:100vh}#left{flex:0 0 60%;padding:12px;box-sizing:border-box;display:flex;flex-direction:column;gap:8px}
#right{flex:1;overflow-y:auto;padding:12px;box-sizing:border-box;border-left:1px solid #333}
video{width:100%;background:#000;border-radius:4px}.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
button{background:#2b2f38;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 9px;cursor:pointer;font:inherit}
button:hover{background:#373c47}button.on{background:#c9a24a;color:#111;border-color:#c9a24a}button:disabled{opacity:.45;cursor:default}
#now{font:15px monospace;padding:6px 10px;background:#0f1115;border-radius:4px}#warn{color:#ff8a7a;font-weight:bold}
#flash{color:#f0c75e;font-weight:bold}
#err,#unsaved{display:none;background:#5a1f1f;border:1px solid #ff8a7a;border-radius:4px;padding:8px 10px;font-size:15px;font-weight:bold;white-space:pre-wrap}
.tabs button{font-size:15px;padding:5px 14px}.card{border:1px solid #333;border-radius:6px;padding:10px;margin-bottom:10px;background:#1c1f26}
.card.sel{border-color:#c9a24a}.card h3{margin:0 0 4px;font-size:15px}.muted{color:#999;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}td,th{border-bottom:1px solid #2c2f37;padding:2px 4px;text-align:left}
.opts{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}.opts label{background:#262a33;border:1px solid #3a3f4a;border-radius:4px;padding:1px 7px;cursor:pointer}
.opts label:has(input:checked){background:#c9a24a;color:#111;border-color:#c9a24a}.opts kbd{font:11px monospace;opacity:.65;margin-right:3px}
.opts input{margin-right:3px}input[type=text]{background:#0f1115;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 6px;width:96%}
.red{color:#ff8a7a}#form{border:1px dashed #555;padding:8px;border-radius:6px;margin:6px 0}
.chips{display:flex;flex-wrap:wrap;gap:3px;margin:8px 0}.chips button{padding:1px 5px;font-size:12px}.chips .ok{background:#2d4a33;border-color:#3f6b49}
.chips .cur{outline:2px solid #c9a24a}
</style></head><body><div id="wrap"><div id="left">
<div id="err"></div><div id="unsaved"></div>
<video id="v" preload="auto" controls></video>
<div id="now">录像 <span id="tv">0:00.00</span>　<span id="rel"></span>　<span id="warn"></span>　<span id="flash"></span></div>
<div class="bar">速度 <button data-r="0.1">0.1×</button><button data-r="0.25">0.25×</button><button data-r="0.5">0.5×</button><button data-r="1" class="on">1×</button>
 　<button id="b1s">−1 秒</button><button id="bf">−1 帧</button><button id="pp">播放/暂停</button><button id="ff">+1 帧</button><button id="f1s">+1 秒</button></div>
<div class="muted">空格 播放/暂停，← → 逐帧，Shift+← → 一秒，R 重播。选应对按 1–9、0、-，选结果按 Q W E T Y U I，回车 保存并到下一个。</div>
</div><div id="right">
<div class="bar tabs"><button data-tab="segs">① 连续段</button><button data-tab="samples">② 样本</button><button data-tab="finish">③ 封存</button><button data-tab="recheck">④ 复核</button></div>
<div id="body"></div></div></div>
<script>
const D=__DATA__; let MARKS=D.marks, DONE=new Set(D.done), LAB=D.labels, SAM=D.samples; const SEG=D.segments;
const RESP=[['deflect','弹开'],['guard','格挡'],['mikiri','识破'],['lightning','雷反'],['dodge','垫步'],['jump','跳'],['prosthetic','义手忍具'],['attack','进攻'],['guard_up','举刀'],['none','没观察到应对'],['unsure','看不清']];
const RK=['1','2','3','4','5','6','7','8','9','0','-'];
const OUTS=[['damage','掉血'],['posture_break','被打崩'],['death','死亡'],['both_recoil','双方震开'],['contact','碰到没掉血'],['no_contact','没接触'],['unsure','看不清']];
const OK=['q','w','e','t','y','u','i'], ALONE=['contact','no_contact','unsure'];
const KINDS=['应对不同','程序漏报','程序多报','程序重复','只有结果不同','不确定有没有','应对看不清','结果看不清'];
const TYPES=[['melee','刀'],['shot','飞行物'],['both','刀和飞行物分不开'],['unsure','看不清']];
const $=id=>document.getElementById(id), v=$('v');
let rec=null, seg=null, cur=null, editing=null, tab='segs', tapping=null, tapStack=[], stopAt=null, busy=false, lastPlay=null;
let queue=Promise.resolve(), waiting=0, UNSAVED=[];       // taps and undos on their way, and the taps that did not get there
const fmt=t=>{const m=Math.floor(t/60);return m+':'+(t-m*60).toFixed(2).padStart(5,'0')};
const zh=(L,c)=>(L.find(x=>x[0]==c)||[c,c])[1];
const esc=s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
const outsZh=s=>(s||'').split(' ').filter(x=>x).map(x=>zh(OUTS,x)).join('、');
function fail(msg){$('err').textContent=msg||'';$('err').style.display=msg?'block':'none'}
// Nothing on the page changes before the server has saved it: post() throws when it did not.
async function post(url,body){let j;
 try{const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.assign({recheck:D.sealed},body))});j=await r.json()}
 catch(e){fail('没有保存：连不上标注程序。刚才这一步没有记下来，程序恢复后重做一次。');throw e}
 if(!j.ok){fail('没有保存：'+j.error);throw new Error(j.error)}
 fail('');return j}
function useRec(r){if(rec!==r){rec=r;v.src='/video/'+encodeURIComponent(r)}}
function rate(r){v.playbackRate=r;v.defaultPlaybackRate=r;document.querySelectorAll('[data-r]').forEach(b=>b.classList.toggle('on',+b.dataset.r===r))}
function play(r,from,to,speed){tapping=null;$('flash').textContent='';useRec(r);lastPlay=[r,from,to,speed];v.currentTime=Math.max(0,from);rate(speed);stopAt=to;v.play()}
function radios(name,L,val,keys){return '<div class="opts">'+L.map(([c,z],i)=>`<label><input type="radio" name="${name}" value="${c}" ${val==c?'checked':''}>${keys?'<kbd>'+keys[i]+'</kbd>':''}${z}</label>`).join('')+'</div>'}
function checks(name,L,vals,keys){return '<div class="opts">'+L.map(([c,z],i)=>`<label><input type="checkbox" name="${name}" value="${c}" ${vals.includes(c)?'checked':''}>${keys?'<kbd>'+keys[i].toUpperCase()+'</kbd>':''}${z}</label>`).join('')+'</div>'}
const picked=sel=>[...document.querySelectorAll(sel)].filter(x=>x.checked).map(x=>x.value);
const fields=l=>`<div>应对 ${radios('fresp',RESP,l.response,RK)}</div><div>结果（可多选；死了也要勾“掉血”）${checks('fout',OUTS,(l.outcomes||'').split(' '),OK)}</div>`;
const marksOf=id=>MARKS.filter(m=>m.segment==String(id)).sort((a,b)=>a.video_t-b.video_t);

function render(){
 document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('on',b.dataset.tab==tab));
 $('body').innerHTML=(D.mode=='formal'?'':'<p class="muted">演练：走一遍流程，成绩不算数。</p>')+(D.sealed?'<p class="red">已经封存。现在改的是复核后的标注，封存的那份不会变。</p>':'')+{segs:segsHTML,samples:samplesHTML,finish:finishHTML,recheck:recheckHTML}[tab]()}

function segsHTML(){
 return `<p class="muted"><b>两遍。</b>① 点“点按”，录像从段开头 0.25 倍慢放。Boss 主动出招的<b>每一下</b>（每一刀、突刺、射击、抓、雷；被弹开、格挡、识破、躲开、离你太远挥空的都算；连段每一刀分开算；刀和剑气同时出来的算一下）都按一下 <b>J</b>，按在刀挥到你所在位置、飞行物飞到或飞过你的那一刻。他弹开你的刀、走动、出招中途被打断都不算。差零点几秒没关系。J 只在点按播放时有用；按错了按<b>退格键</b>。② 再逐个点“标”，选类型、应对和结果。拿不准有没有这一下的，勾“不确定有没有”。这一页不显示程序的任何结果。</p>`+
 SEG.map(s=>{const ms=marksOf(s.id), todo=ms.filter(m=>!m.response).length;
  return `<div class="card ${seg&&seg.id==s.id?'sel':''}"><h3>段 ${s.id}：${s.boss_zh}第 ${s.fight} 场，录像 ${fmt(s.video_start)}–${fmt(s.video_end)}</h3>
  <div class="bar"><button data-tap="${s.id}">▶ 点按（从段开头 0.25×）</button><button data-whole="${s.id}">▶ 原速看一遍</button><button data-add="${s.id}">在当前时刻加一下</button>
  <button data-done="${s.id}" class="${DONE.has(s.id)?'on':''}">${DONE.has(s.id)?'这一段标完了 ✓':'这一段标完了'}</button> <span class="muted">已记 ${ms.length} 下，待标 ${todo} 下</span></div>
  ${editing&&editing.segment==s.id?formHTML():''}
  <table><tr><th>录像</th><th>类型</th><th>应对</th><th>结果</th><th>不确定</th><th>备注</th><th></th></tr>
  ${ms.map(m=>`<tr><td><a href="#" data-jump="${s.id}:${m.mark}" style="color:#9cf">${fmt(+m.video_t)}</a></td><td>${m.type?zh(TYPES,m.type):'<span class="red">待选</span>'}</td><td>${m.response?zh(RESP,m.response):'<span class="red">待标</span>'}</td><td>${outsZh(m.outcomes)}</td><td>${m.uncertain=='1'?'是':''}</td><td>${esc(m.note)}</td>
  <td><button data-edit="${s.id}:${m.mark}">${m.response?'改':'标'}</button><button data-del="${s.id}:${m.mark}">删</button></td></tr>`).join('')}</table></div>`}).join('')}
function formHTML(){const e=editing;return `<div id="form"><b>${e.mark?'标 '+fmt(+e.video_t)+' 这一下':'新的一下'}</b>　时刻 <span id="ft">${fmt(+e.video_t)}</span> <button id="fnow">改成当前时刻</button>
 <div>类型 ${radios('ftype',TYPES,e.type)}</div>${fields(e)}
 <label><input type="checkbox" id="func" ${e.uncertain=='1'?'checked':''}> 不确定有没有这一下</label> <input type="text" id="fnote" placeholder="备注" value="${esc(e.note)}">
 <div class="bar"><button id="replay">▶ 重播（前 1.5 秒，0.25×）</button><button id="fnext">保存并标下一下（回车）</button><button id="fsave">保存</button><button id="fcancel">取消</button></div></div>`}

function samplesHTML(){
 if(!SAM.length)return '<p class="muted">先把所有连续段标完（每段点“这一段标完了”），再做样本。</p>';
 if(!cur)cur=(SAM.find(s=>!LAB[s.id])||SAM[0]).id;
 const s=SAM.find(x=>x.id==cur), l=LAB[cur]||{}, n=SAM.filter(x=>LAB[x.id]).length;
 return `<p class="muted">每个样本是程序找到的一下：时间、招式、动画里第几下告诉你是哪一下，不告诉你程序的判断。标你看到的应对和结果；看录像判断不了的选“看不清”，不要空着。已标 ${n}/${SAM.length}。</p>
 <div class="card sel"><h3>${s.id}　${s.boss_zh}第 ${s.fight} 场　录像 ${fmt(s.video_t0)}</h3><div>${s.move}　${s.hit}</div>
 <div class="bar"><button id="full">▶ 从前 2 秒播放</button><button id="slow">▶ 0.25× 慢放（前 1 秒）</button></div>${fields(l)}
 <input type="text" id="fnote" placeholder="备注" value="${esc(l.note)}"><div class="bar" style="margin-top:6px"><button id="snext">保存并到下一个（回车）</button><button id="ssave">保存</button><span class="muted">${l.updated?'已存 '+l.updated.slice(11):'没标'}</span></div></div>
 <div class="chips">${SAM.map(x=>`<button data-sample="${x.id}" class="${LAB[x.id]?'ok':''} ${x.id==cur?'cur':''}">${x.id.slice(1)}</button>`).join('')}</div>`}

function finishHTML(){const todo=SEG.filter(s=>!DONE.has(s.id)).length, left=D.sampleCount-Object.keys(LAB).length;
 return `<div class="card"><h3>封存</h3><p>全部标完以后点封存：两张表原样存成一份，之后不会再变。封存前不计分，也不显示程序的任何结果。“看不清”算标了，空着不算。</p>
 <p>连续段还剩 <b>${todo}</b> 段，样本还剩 <b>${left}</b> 个。</p><button id="seal" ${D.sealed||todo||left?'disabled':''}>${D.sealed?'已封存 ✓':'封存'}</button></div>`}

function recheckHTML(){
 if(!D.recheck)return '<p class="muted">封存并计分以后，这里列出你和程序不一致的地方。</p>';
 const L=D.recheck;
 return `<p class="muted">共 ${L.length} 处：先是不一致的，后面是你当时看不清或不确定的。看录像；如果是你当时标错了，点“改”改你的标注，备注写上原因；如果是程序错了，不用动；还是看不清的也不用动。改完告诉 Claude 重新计分，达标与否仍以盲标为准。</p>`+
 L.map((d,i)=>[d,i]).sort((a,b)=>KINDS.indexOf(a[0].kind)-KINDS.indexOf(b[0].kind)||a[1]-b[1]).map(([d,i])=>`<div class="card"><h3>${d.kind}　${d.group} ${d.sample||'段 '+d.segment}　录像 ${fmt(d.video_t)}</h3>
 <div>${d.boss_zh}第 ${d.fight} 场　${d.hit}</div><div>你标的：<b>${d.yours}</b>　程序：<b>${d.program}</b>　结算痕迹：${d.settlement}</div>
 <div class="bar"><button data-re="${i}:1">▶ 播放</button><button data-re="${i}:0.25">▶ 0.25×</button><button data-fix="${i}">改</button></div></div>`).join('')}

function selSeg(id){seg=SEG.find(s=>s.id==id);useRec(seg.recording)}
function enqueue(f){waiting++;const p=queue.then(f);queue=p.catch(()=>{}).then(()=>{waiting--});return queue}
async function settled(){while(waiting)await queue}
function showUnsaved(){const n=UNSAVED.length;$('unsaved').style.display=n?'block':'none';
 $('unsaved').innerHTML=n?'这几下点按没有保存：'+UNSAVED.map(x=>'段 '+x.segment+' 的 '+fmt(x.t)).join('、')+' <button id="again">再存一次</button> <button id="drop">不要了</button>':''}
// The segment and the time are the key press's; what it does waits for everything pressed before it.
function tap(){const x={segment:seg.id,t:v.currentTime,row:null};tapStack.push(x);$('flash').textContent='● '+fmt(x.t)+'（保存中）';sendTap(x)}
function sendTap(x,again){return enqueue(async()=>{if(x.undone)return;
 try{x.row=(await post('/api/mark',{segment:x.segment,video_t:x.t,tap:true,again:!!again})).row;MARKS=MARKS.filter(m=>!(m.segment==x.row.segment&&m.mark==x.row.mark));MARKS.push(x.row);DONE.delete(x.segment);render();$('flash').textContent='● 记下 '+fmt(x.t)}
 catch(e){fail('');UNSAVED.push(x);$('flash').textContent='';showUnsaved()}})}
function untap(){const x=tapStack.pop();if(!x)return;x.undone=true;
 return enqueue(async()=>{UNSAVED=UNSAVED.filter(y=>y!==x);showUnsaved();
 if(x.row){try{await post('/api/mark',{segment:x.segment,mark:x.row.mark,delete:true})}catch(e){fail('没有撤销 '+fmt(x.t)+' 这一下：'+e.message);x.undone=false;tapStack.push(x);return}
  MARKS=MARKS.filter(m=>!(m.segment==x.row.segment&&m.mark==x.row.mark));render()}
 $('flash').textContent='撤销了 '+fmt(x.t)})}
function noneUnsaved(id){const n=UNSAVED.filter(x=>id==null||x.segment==id).length;if(n)fail('还有 '+n+' 下点按没有保存，先处理上面那几下。');return !n}
window.addEventListener('beforeunload',ev=>{if(waiting||UNSAVED.length)ev.preventDefault()});
function replayMark(){if(editing)play(seg.recording,editing.video_t-1.5,+editing.video_t+0.6,0.25)}
function openMark(s,m){selSeg(+s);editing=Object.assign({},MARKS.find(x=>x.segment==String(s)&&x.mark==String(m)));render();$('form').scrollIntoView({block:'nearest'});replayMark()}
async function saveMark(){const e=editing;
 const j=await post('/api/mark',{segment:e.segment,mark:e.mark,video_t:+e.video_t,type:picked('[name=ftype]')[0]||'',response:picked('[name=fresp]')[0]||'',outcomes:picked('[name=fout]'),uncertain:$('func').checked,note:$('fnote').value});
 MARKS=MARKS.filter(x=>!(x.segment==j.row.segment&&x.mark==j.row.mark));MARKS.push(j.row);editing=null;render()}
async function nextMark(){const id=editing.segment;await saveMark();const n=marksOf(id).find(x=>!x.response);if(n)openMark(id,n.mark)}
function addMark(id){selSeg(id);const t=v.currentTime;
 if(t<seg.video_start||t>seg.video_end){fail('现在的时刻不在段 '+id+' 里，先播到这一段里再加。');return}
 fail('');tapping=null;v.pause();editing={segment:id,mark:null,video_t:t,type:'',response:'',outcomes:'',uncertain:'0',note:''};render();$('form').scrollIntoView({block:'nearest'})}
function openSample(id,go){cur=id;render();const s=SAM.find(x=>x.id==id);if(go)play(s.recording,s.video_t0-2,s.video_t1+1,1);else useRec(s.recording)}
async function saveSample(){const j=await post('/api/sample',{sample:cur,response:picked('[name=fresp]')[0]||'',outcomes:picked('[name=fout]'),note:$('fnote').value});LAB[cur]=j.row;render()}
async function nextSample(){await saveSample();const i=SAM.findIndex(x=>x.id==cur), n=[...SAM.slice(i+1),...SAM.slice(0,i)].find(x=>!LAB[x.id]);
 if(n)openSample(n.id,true);else{tab='finish';render()}}

async function act(b){const d=b.dataset;
 if(d.r)return rate(+d.r);
 if(d.tab){tab=d.tab;editing=null;tapping=null;v.pause();$('flash').textContent='';fail('');if(tab=='segs'||tab=='samples')post('/api/start',{stage:tab=='segs'?'segments':'samples'}).catch(()=>{});
  render();return tab=='samples'&&SAM.length?openSample(cur,true):undefined}
 if(d.tap){selSeg(+d.tap);editing=null;play(seg.recording,seg.video_start,seg.video_end,0.25);tapping=seg.id;tapStack=[];return render()}
 if(d.whole){selSeg(+d.whole);play(seg.recording,seg.video_start,seg.video_end,1);return render()}
 if(d.add)return addMark(+d.add);
 if(d.done){const id=+d.done,on=!DONE.has(id);let empty=false;
  if(on&&!marksOf(id).length){if(!confirm('这一段一下都没记，确定 Boss 一下都没出？'))return;empty=true}
  if(on&&!noneUnsaved(id))return;
  const j=await post('/api/done',{segment:id,done:on,empty});DONE=new Set(j.done);SAM=j.samples;editing=null;return render()}
 if(d.jump){const [s,m]=d.jump.split(':');selSeg(+s);const x=MARKS.find(x=>x.segment==s&&x.mark==m);return play(seg.recording,x.video_t-1.5,+x.video_t+0.6,0.25)}
 if(d.edit){const [s,m]=d.edit.split(':');return openMark(s,m)}
 if(d.del){const [s,m]=d.del.split(':');if(!confirm('删掉这一下？'))return;await post('/api/mark',{segment:+s,mark:m,delete:true});MARKS=MARKS.filter(x=>!(x.segment==s&&x.mark==m));if(editing&&editing.segment==s&&editing.mark==m)editing=null;return render()}
 if(d.sample)return openSample(d.sample,true);
 if(d.re){const [i,r]=d.re.split(':'),x=D.recheck[+i];return play(x.recording,x.video_t-2,x.video_t+1,+r)}
 if(d.fix){const x=D.recheck[+d.fix];if(x.sample){tab='samples';return openSample(x.sample,false)}
  tab='segs';if(x.mark)return openMark(x.segment,x.mark);selSeg(x.segment);render();return play(x.recording,x.video_t-1.5,x.video_t+0.6,0.25)}
 if(b.id=='again'){const L=UNSAVED;UNSAVED=[];showUnsaved();L.forEach(x=>sendTap(x,true));return settled()}
 if(b.id=='drop'){if(!confirm('这几下不记了？'))return;UNSAVED.forEach(x=>{x.undone=true});tapStack=tapStack.filter(x=>!x.undone);UNSAVED=[];return showUnsaved()}
 if(b.id=='replay')return replayMark();if(b.id=='fnext')return nextMark();if(b.id=='fsave')return saveMark();
 if(b.id=='fcancel'){editing=null;return render()}
 if(b.id=='fnow'){const t=v.currentTime;if(t<seg.video_start||t>seg.video_end)return fail('这个时刻不在这一段里。');editing.video_t=t;$('ft').textContent=fmt(t);return}
 if(b.id=='full'||b.id=='slow'){const s=SAM.find(x=>x.id==cur);return b.id=='full'?play(s.recording,s.video_t0-2,s.video_t1+1,1):play(s.recording,s.video_t0-1,s.video_t1+0.6,0.25)}
 if(b.id=='snext')return nextSample();if(b.id=='ssave')return saveSample();
 if(b.id=='seal'){if(!noneUnsaved())return;if(!confirm('封存以后，盲标的这份就不能再改了。确定？'))return;await post('/api/seal',{});return location.reload()}
 if(b.id=='pp')return v.paused?v.play():v.pause();
 if(b.id=='bf'||b.id=='ff'){v.pause();v.currentTime+=b.id=='ff'?1/60:-1/60}
 if(b.id=='b1s')v.currentTime-=1;if(b.id=='f1s')v.currentTime+=1}
// One change at a time, after every tap and undo made before it; a second click or key while one is being saved is dropped.
// J and its undo are never dropped: they queue (enqueue()).
async function once(f){if(busy)return;busy=true;try{await settled();await f()}catch(e){}finally{busy=false}}
document.addEventListener('click',ev=>{const b=ev.target.closest('button,a');if(!b||b.disabled)return;if(b.tagName=='A')ev.preventDefault();b.blur();once(()=>act(b))});
document.addEventListener('change',ev=>{if(ev.target.name!='fout'||!ev.target.checked)return;       // an outcome that excludes the others
 const alone=ALONE.includes(ev.target.value);document.querySelectorAll('[name=fout]').forEach(x=>{if(x!==ev.target&&(alone||ALONE.includes(x.value)))x.checked=false})});
document.addEventListener('keydown',ev=>{const text=ev.target.tagName==='INPUT'&&ev.target.type==='text', k=ev.key.toLowerCase();
 if(ev.ctrlKey||ev.altKey||ev.metaKey||ev.isComposing||ev.keyCode===229)return;     // Enter can end a word of the input method
 const form=(tab=='segs'&&editing)||(tab=='samples'&&cur&&SAM.length);
 if(k==='enter'&&form){ev.preventDefault();if(!ev.repeat)once(()=>tab=='segs'?nextMark():nextSample());return}
 if(text)return;
 if(k===' '){ev.preventDefault();v.paused?v.play():v.pause()}
 else if(k==='arrowleft'||k==='arrowright'){ev.preventDefault();v.pause();v.currentTime+=(k==='arrowright'?1:-1)*(ev.shiftKey?1:1/60)}
 else if(k==='j'){ev.preventDefault();if(ev.repeat)return;
  if(tab!='segs'||!tapping||v.paused||v.currentTime<seg.video_start||v.currentTime>seg.video_end){$('flash').textContent='没记：J 只在“点按”播放到段里时有用';return}
  tap()}
 else if(k==='backspace'&&tapping){ev.preventDefault();if(!ev.repeat)untap()}
 else if(ev.repeat){}                                   // a held key would tick and untick
 else if(k==='r'&&lastPlay){play(...lastPlay)}
 else if(form&&RK.includes(k)){const x=document.querySelectorAll('[name=fresp]')[RK.indexOf(k)];x.checked=true}
 else if(form&&OK.includes(k)){const x=document.querySelectorAll('[name=fout]')[OK.indexOf(k)];x.checked=!x.checked;x.dispatchEvent(new Event('change',{bubbles:true}))}});
(function tick(){const t=v.currentTime;$('tv').textContent=fmt(t);
 if(stopAt!==null&&t>=stopAt&&!v.paused){v.pause();stopAt=null;if(tapping){tapping=null;$('flash').textContent='这一段放完了，逐个点“标”'}}
 if(tab=='segs'&&seg){$('rel').textContent='段 '+seg.id+' 内 '+(t-seg.video_start).toFixed(2)+' 秒';$('warn').textContent=(t<seg.video_start||t>seg.video_end)?'不在这一段里':''}
 else if(tab=='samples'&&cur&&SAM.length){const s=SAM.find(x=>x.id==cur), x=t-s.video_t0;$('rel').textContent='相对这一下的判定开始 '+(x>=0?'+':'')+x.toFixed(2)+' 秒';$('warn').textContent=x>=0&&t<=s.video_t1?'◀ 就是这一下':''}
 else{$('rel').textContent='';$('warn').textContent=''}
 requestAnimationFrame(tick)})();
tab=D.recheck?'recheck':D.sealed?'finish':SAM.length?'samples':'segs';
if(SEG.length&&tab=='segs'){selSeg((SEG.find(s=>!DONE.has(s.id))||SEG[0]).id);v.currentTime=seg.video_start}
render();if(tab=='samples')openSample(cur,false);
if(!D.sealed)post('/api/start',{stage:tab=='samples'?'samples':'segments'}).catch(()=>{});
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    labels = None

    def _send(self, code, body, ctype):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path in ("/", "/index.html"):
                with LOCK:
                    data = json.dumps(self.labels.page(), ensure_ascii=False).replace("</", "<\\/")
                return self._send(200, PAGE.replace("__DATA__", data), "text/html; charset=utf-8")
            m = re.fullmatch(r"/video/(.+)", path)
            if m and unquote(m.group(1)) in self.labels.videos:
                return self.video(self.labels.videos[unquote(m.group(1))])
            return self._send(404, "not found", "text/plain")
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def video(self, f):
        size = f.stat().st_size
        rng = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "") or "")
        start, end = 0, size - 1
        if rng:
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else size - 1
            else:
                start = size - int(rng.group(2))
            end = min(end, start + 8 * 1024 * 1024 - 1, size - 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1024 * 1024, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_POST(self):
        handlers = {"/api/mark": self.labels.mark, "/api/done": self.labels.finish, "/api/sample": self.labels.sample,
                    "/api/seal": self.labels.seal, "/api/start": self.labels.start}
        if self.path not in handlers:
            return self._send(404, "not found", "text/plain")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8"))
            with LOCK:                                  # the tables are read, changed and written by one request at a time
                answer = handlers[self.path](body)
            self._send(200, json.dumps({"ok": True, **answer}, ensure_ascii=False), "application/json")
        except Refused as ex:
            self._send(400, json.dumps({"ok": False, "error": str(ex)}, ensure_ascii=False), "application/json")
        except Exception as ex:  # noqa: BLE001
            self._send(500, json.dumps({"ok": False, "error": f"{type(ex).__name__}: {ex}"}, ensure_ascii=False), "application/json")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    Handler.labels = Labels(sys.argv[1])
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8792
    print(f"M8 测量盲标: http://127.0.0.1:{port}  (标注存到 {sys.argv[1]})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
