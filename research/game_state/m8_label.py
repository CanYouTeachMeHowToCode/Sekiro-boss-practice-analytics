"""The labelling page of the M8 measurement (research/failure_attribution/plan_m8.md, step 3), on 127.0.0.1.

Usage: python -I m8_label.py <out dir> [port]     (default 8792; <out dir> is m8_measure.py prepare's)

Until the labels are sealed the page is sent segments.json and samples.json: when a hit came, its move and which hit of it,
never the program's responses, outcomes, settlement or why a card was chosen (they stay on disk).
  1. the segments: each plays with a flash at every hit the program found; the owner marks the ones that are missing (J) or
     not there, and says when it is done; saved to segments_truth.csv
  2. the cards: one hit each, and one answer: what the owner did, or "can't tell"; saved to samples_truth.csv
  3. sealing: m8_measure.py's seal(), once nothing is missing
  4. the recheck, after m8_measure.py score: the differences (recheck.json) with the program's answers. A label changed now
     goes to the same tables; the sealed copies stay as they are
Every change is checked and written by the server before the page shows it, one at a time in the order it was made. After the
seal a page opened before it can no longer save (its stage is stale). activity.csv keeps when each label was saved, to tell
how long it took.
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

    def log(self, stage):
        path = self.out / ("recheck_activity.csv" if self.sealed() else "activity.csv")
        new = not path.exists()
        with open(path, "a", encoding="utf-8", newline="") as fh:
            fh.write(("time,stage\n" if new else "") + f"{now()},{stage}\n")

    def check_stage(self, body):
        if bool(body.get("recheck")) != self.sealed():
            raise Refused("标注已经封存了。刷新页面，进入复核。" if self.sealed() else "还没封存，刷新页面再标。")

    def mark(self, b):
        """Say something of a segment: a hit is missing at a time, or a listed one is not there or not clear. With
        "delete", take it back."""
        self.check_stage(b)
        data, seg, hit = self.rows("segments_truth"), str(b["segment"]), str(b.get("hit") or "")
        if b.get("delete"):
            left = [r for r in data if not (r["segment"] == seg and r["row"] == str(b["row"]))]
            if len(left) == len(data):
                raise Refused("这一条已经不在了，刷新页面看看。")
            self.write("segments_truth", left)
            self.log("segments")
            return {}
        mine = [r for r in data if r["segment"] == seg]
        at = f"{float(b['video_t']):.3f}"
        # one answer for a listed hit, one for a moment (saved the first time after all when only its answer was lost)
        before = next((r for r in mine if (r["hit"] == hit if hit else not r["hit"] and r["video_t"] == at)), None)
        row = {"segment": seg, "row": before["row"] if before else str(max([int(r["row"]) for r in mine] + [0]) + 1),
               "video_t": at, "hit": hit, "answer": b.get("answer", ""), "note": b.get("note", ""), "updated": now()}
        if problem := mm.segment_problem(row, self.segments):
            raise Refused(problem)
        data = [r for r in data if r is not before] + [row]
        self.write("segments_truth", sorted(data, key=lambda r: (int(r["segment"]), float(r["video_t"]))))
        self.log("segments")
        return {"row": row}

    def finish(self, b):
        """Say that a segment was looked through, or open it again."""
        self.check_stage(b)
        if int(b["segment"]) not in {s["id"] for s in self.segments}:
            raise Refused(f"没有段 {b['segment']}")
        done = (set(self.done()) | {int(b["segment"])}) if b["done"] else (set(self.done()) - {int(b["segment"])})
        mm.save(self.out / "segments_state.json", {"done": sorted(done)})
        self.log("segments")
        return {"done": sorted(done)}

    def sample(self, b):
        self.check_stage(b)
        if b["sample"] not in {s["id"] for s in self.samples}:
            raise Refused(f"没有样本 {b['sample']}")
        if b.get("response") not in mm.LABEL_RESPONSES:
            raise Refused("没选应对")
        row = {"sample": b["sample"], "response": b["response"], "note": b.get("note", ""), "updated": now()}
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
        return {"segments": self.segments, "samples": self.samples, "marks": self.rows("segments_truth"), "done": self.done(),
                "sealed": self.sealed(), "labels": {r["sample"]: r for r in self.rows("samples_truth")},
                "mode": self.manifest["mode"],
                "recheck": json.loads(recheck.read_text(encoding="utf-8")) if self.sealed() and recheck.exists() else None}


def now():
    return datetime.now().isoformat(timespec="seconds")


PAGE = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>M8 测量</title>
<style>
body{margin:0;font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif;background:#16181d;color:#e6e6e6}
#wrap{display:flex;height:100vh}#left{flex:0 0 62%;padding:12px;box-sizing:border-box;display:flex;flex-direction:column;gap:8px}
#right{flex:1;overflow-y:auto;padding:12px;box-sizing:border-box;border-left:1px solid #333}
#screen{position:relative;border:4px solid transparent;border-radius:6px}#screen.hit{border-color:#ffd24a}
video{width:100%;display:block;background:#000}#cue{position:absolute;left:50%;top:14%;transform:translateX(-50%);display:none;background:#ffd24a;color:#111;font:bold 17px system-ui,"Microsoft YaHei";padding:3px 12px;border-radius:4px}
#screen.hit #cue{display:block}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
button{background:#2b2f38;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 9px;cursor:pointer;font:inherit}
button:hover{background:#373c47}button.on{background:#c9a24a;color:#111;border-color:#c9a24a}button:disabled{opacity:.45;cursor:default}
button.big{font-size:15px;padding:6px 14px}
#now{font:15px monospace;padding:6px 10px;background:#0f1115;border-radius:4px}#flash{color:#f0c75e;font-weight:bold}
#err{display:none;background:#5a1f1f;border:1px solid #ff8a7a;border-radius:4px;padding:8px 10px;font-size:15px;font-weight:bold;white-space:pre-wrap}
.tabs button{font-size:15px;padding:5px 14px}.card{border:1px solid #333;border-radius:6px;padding:10px;margin-bottom:10px;background:#1c1f26}
.card.sel{border-color:#c9a24a}.card h3{margin:0 0 4px;font-size:15px}.muted{color:#999;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}td,th{border-bottom:1px solid #2c2f37;padding:2px 4px;text-align:left}
tr.lit td{background:#3a3318}
.opts{display:flex;flex-direction:column;gap:4px;margin:6px 0}.opts label{background:#262a33;border:1px solid #3a3f4a;border-radius:4px;padding:3px 9px;cursor:pointer}
.opts label:has(input:checked){background:#c9a24a;color:#111;border-color:#c9a24a}.opts kbd{font:12px monospace;opacity:.65;margin:0 6px 0 2px}.opts small{opacity:.7;margin-left:6px}
input[type=text]{background:#0f1115;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 6px;width:96%}
.red{color:#ff8a7a}.chips{display:flex;flex-wrap:wrap;gap:3px;margin:8px 0}.chips button{padding:1px 5px;font-size:12px}.chips .ok{background:#2d4a33;border-color:#3f6b49}
.chips .cur{outline:2px solid #c9a24a}
</style></head><body><div id="wrap"><div id="left">
<div id="err"></div>
<div id="screen"><video id="v" preload="auto" controls></video><div id="cue"></div></div>
<div id="now">录像 <span id="tv">0:00.00</span>　<span id="rel"></span>　<span id="flash"></span></div>
<div class="bar">速度 <button data-r="0.1">0.1×</button><button data-r="0.25">0.25×</button><button data-r="0.5">0.5×</button><button data-r="1" class="on">1×</button>
 　<button id="b1s">−1 秒</button><button id="bf">−1 帧</button><button id="pp">播放/暂停</button><button id="ff">+1 帧</button><button id="f1s">+1 秒</button></div>
<div class="muted">空格 播放/暂停，← → 逐帧，Shift+← → 一秒，R 重播。</div>
</div><div id="right">
<div class="bar tabs"><button data-tab="segs">① 看录像段</button><button data-tab="samples">② 样本</button><button data-tab="finish">③ 封存</button><button data-tab="recheck">④ 复核</button></div>
<div id="body"></div></div></div>
<script>
const D=__DATA__; let MARKS=D.marks, DONE=new Set(D.done), LAB=D.labels; const SEG=D.segments, SAM=D.samples;
const RESP=[['deflect','弹开','刀碰上了，完美弹开'],['guard','格挡','刀碰上了，没弹准'],['mikiri','识破','踩住突刺'],['lightning','雷反','在空中接住雷'],['dodge','垫步','垫步、闪身'],['jump','跳','起跳，人在空中'],['prosthetic','义手忍具',''],['attack','进攻','你在出刀，或刀刚被他弹开'],['guard_up','举刀','按着防御，但刀没碰上'],['none','没观察到应对','走、跑、站着、刚被打中'],['unsure','看不清','']];
const RK=['1','2','3','4','5','6','7','8','9','0','-'];
const KINDS=['应对不同','程序漏报','程序多报','痕迹对不上','有没有看不清','应对看不清'];
const $=id=>document.getElementById(id), v=$('v');
let rec=null, seg=null, cur=null, tab='segs', stopAt=null, then_=null, busy=false, lastPlay=null, watched=new Set(), lit=null;
let queue=Promise.resolve(), waiting=0;         // the J marks on their way
const fmt=t=>{const m=Math.floor(t/60);return m+':'+(t-m*60).toFixed(2).padStart(5,'0')};
const esc=s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
function fail(msg){$('err').textContent=msg||'';$('err').style.display=msg?'block':'none'}
// Nothing on the page changes before the server has saved it: post() throws when it did not.
async function post(url,body){let j;
 try{const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.assign({recheck:D.sealed},body))});j=await r.json()}
 catch(e){fail('没有保存：连不上标注程序。刚才这一步没有记下来，程序恢复后重做一次。');throw e}
 if(!j.ok){fail('没有保存：'+j.error);throw new Error(j.error)}
 fail('');return j}
function useRec(r){if(rec!==r){rec=r;v.src='/video/'+encodeURIComponent(r)}}
function rate(r){v.playbackRate=r;v.defaultPlaybackRate=r;document.querySelectorAll('[data-r]').forEach(b=>b.classList.toggle('on',+b.dataset.r===r))}
function play(r,from,to,speed,next){$('flash').textContent='';useRec(r);lastPlay=[r,from,to,speed];v.currentTime=Math.max(0,from);rate(speed);stopAt=to;then_=next||null;v.play()}
const marksOf=id=>MARKS.filter(m=>m.segment==String(id)).sort((a,b)=>a.video_t-b.video_t);

function render(){
 document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('on',b.dataset.tab==tab));
 $('body').innerHTML=(D.mode=='formal'?'':'<p class="muted">演练：走一遍流程，成绩不算数。</p>')+(D.sealed?'<p class="red">已经封存。现在改的是复核后的标注，封存的那份不会变。</p>':'')+{segs:segsHTML,samples:samplesHTML,finish:finishHTML,recheck:recheckHTML}[tab]()}

function segsHTML(){
 return `<p>程序找到的每一下，播到时画面会<b style="color:#ffd24a">闪金框</b>并写上第几下。你只找两种错：</p><ul style="margin:4px 0"><li><b>漏了</b>：Boss 明明打了一下，却没有闪。按 <b>J</b> 记下那一刻。</li><li><b>多了</b>：闪了，但 Boss 没有打这一下。在表里点“没有”。</li></ul><p>都对就什么也不用标，看完点“看完了”。挥空的、离你很远的也算打了一下；他弹开你的刀、走动、出招中途被打断不算。射击在射出的那一刻闪。</p>`+
 SEG.map(s=>{const ms=marksOf(s.id), gone=ms.filter(m=>m.answer=='missing');
  return `<div class="card ${seg&&seg.id==s.id?'sel':''}"><h3>段 ${s.id}：${s.boss_zh}第 ${s.fight} 场，录像 ${fmt(s.video_start)}–${fmt(s.video_end)}，程序找到 ${s.hits.length} 下</h3>
  <div class="bar"><button class="big" data-seg="${s.id}:0.5">▶ 0.5× 播放</button><button data-seg="${s.id}:0.25">▶ 0.25×</button><button data-seg="${s.id}:1">▶ 原速</button><button data-miss="${s.id}">漏了一下（J）</button>
  <button data-done="${s.id}" class="big ${DONE.has(s.id)?'on':''}">${DONE.has(s.id)?'看完了 ✓':'看完了'}</button></div>
  ${gone.length?'<p>你记下的漏掉：'+gone.map(m=>`<button data-jump="${s.id}:${m.video_t}">${fmt(+m.video_t)}</button> <button data-del="${s.id}:${m.row}">删</button>`).join('　')+'</p>':''}
  <table><tr><th></th><th>录像</th><th>哪一下</th><th></th></tr>
  ${s.hits.map(h=>{const a=(ms.find(m=>m.hit==String(h.n))||{}).answer;return `<tr data-hit="${s.id}:${h.n}"><td>${h.n}</td><td><button data-jump="${s.id}:${h.video_t0}">${fmt(h.video_t0)}</button></td><td>${h.move}　<span class="muted">${h.hit}</span></td><td style="white-space:nowrap"><button data-say="${s.id}:${h.n}:extra" class="${a=='extra'?'on':''}">没有</button> <button data-say="${s.id}:${h.n}:unsure" class="${a=='unsure'?'on':''}">看不清</button></td></tr>`}).join('')}</table></div>`}).join('')}

function samplesHTML(){
 if(!SAM.length)return '<p class="muted">没有样本。</p>';
 if(!cur)cur=(SAM.find(s=>!LAB[s.id])||SAM[0]).id;
 const s=SAM.find(x=>x.id==cur), l=LAB[cur]||{}, n=SAM.filter(x=>LAB[x.id]).length;
 return `<p>金框闪的那一下到来时，<b>你在做什么</b>？做了好几个动作就选最后开始的那个；被打中了也照样选你当时的动作。动作早就做完了（垫步过了约半秒，进攻、举刀、忍具过了约一秒，或者已经落地）算“没观察到应对”。已标 ${n}/${SAM.length}。</p>
 <div class="card sel"><h3>${s.id}　${s.boss_zh}第 ${s.fight} 场　录像 ${fmt(s.video_t0)}</h3><div>${s.move}　<span class="muted">${s.hit}</span></div>
 <div class="bar"><button id="full">▶ 原速，再慢放</button><button id="slow">▶ 0.25× 慢放</button></div>
 <div class="opts">${RESP.map(([c,z,d],i)=>`<label><input type="radio" name="fresp" value="${c}" ${l.response==c?'checked':''}><kbd>${RK[i]}</kbd>${z}${d?'<small>'+d+'</small>':''}</label>`).join('')}</div>
 <input type="text" id="fnote" placeholder="备注（可以不写）" value="${esc(l.note)}"><div class="bar" style="margin-top:6px"><button id="snext" class="big">保存，下一个（回车）</button><span class="muted">${l.updated?'已存 '+l.updated.slice(11):'没标'}</span></div></div>
 <div class="chips">${SAM.map(x=>`<button data-sample="${x.id}" class="${LAB[x.id]?'ok':''} ${x.id==cur?'cur':''}">${x.id.slice(1)}</button>`).join('')}</div>`}

function finishHTML(){const todo=SEG.filter(s=>!DONE.has(s.id)), left=SAM.filter(x=>!LAB[x.id]).length;
 return `<div class="card"><h3>封存</h3><p>全部标完以后点封存：两张表原样存成一份，之后不会再变。封存前不计分，也不显示程序的答案。“看不清”算标了，空着不算。</p>
 <p>① 还有 <b>${todo.length}</b> 段没看完${todo.length?'（段 '+todo.map(s=>s.id).join('、')+'：看完要点“看完了”）':''}。<br>② 还有 <b>${left}</b> 个样本没标。</p><button id="seal" class="big" ${D.sealed||todo.length||left?'disabled':''}>${D.sealed?'已封存 ✓':'封存'}</button></div>`}

function recheckHTML(){
 if(!D.recheck)return '<p class="muted">封存并计分以后，这里列出你和程序不一致的地方。</p>';
 const L=D.recheck;
 return `<p class="muted">共 ${L.length} 处。看录像；如果是你当时标错了，点“改”改你的标注，备注写上原因；如果是程序错了，不用动；还是看不清的也不用动。改完告诉 Claude 重新计分，达标与否仍以盲标为准。</p>`+
 L.map((d,i)=>[d,i]).sort((a,b)=>KINDS.indexOf(a[0].kind)-KINDS.indexOf(b[0].kind)||a[1]-b[1]).map(([d,i])=>`<div class="card"><h3>${d.kind}　${d.sample||(d.segment?'段 '+d.segment:'整场')}　录像 ${fmt(d.video_t)}</h3>
 <div>${d.boss_zh}第 ${d.fight} 场　${d.hit}</div><div>你标的：<b>${d.yours}</b>　程序：<b>${d.program}</b></div>
 <div class="bar"><button data-re="${i}:1">▶ 播放</button><button data-re="${i}:0.25">▶ 0.25×</button>${d.sample||d.segment?`<button data-fix="${i}">改</button>`:''}</div></div>`).join('')}

function enqueue(f){waiting++;queue=queue.then(f).catch(()=>{}).then(()=>{waiting--});return queue}
async function settled(){while(waiting)await queue}
// The segment and the moment are the key press's; it waits for what was pressed before it.
function miss(){const s=seg,t=v.currentTime;
 if(!s||tab!='segs')return;
 if(t<s.video_start||t>s.video_end){$('flash').textContent='没记：现在的时刻不在段 '+s.id+' 里';return}
 $('flash').textContent='● 漏了一下 '+fmt(t)+'（保存中）';
 enqueue(async()=>{let j;try{j=await post('/api/mark',{segment:s.id,video_t:t,answer:'missing'})}catch(e){fail('没有保存“漏了一下 '+fmt(t)+'”：'+e.message+'。播到那里再按一次 J。');$('flash').textContent='';return}
  put(j.row);render();$('flash').textContent='● 记下：漏了一下 '+fmt(t)})}
function put(row){MARKS=MARKS.filter(m=>!(m.segment==row.segment&&m.row==row.row));MARKS.push(row)}
window.addEventListener('beforeunload',ev=>{if(waiting)ev.preventDefault()});
function openSample(id){cur=id;render();showSample()}
function showSample(){const s=SAM.find(x=>x.id==cur);play(s.recording,s.video_t0-2,s.video_t1+0.8,1,()=>play(s.recording,s.video_t0-0.8,s.video_t1+0.5,0.25))}
async function nextSample(){const id=cur;const j=await post('/api/sample',{sample:id,response:(document.querySelector('[name=fresp]:checked')||{}).value||'',note:$('fnote').value});LAB[id]=j.row;
 if(D.sealed)return render();
 const i=SAM.findIndex(x=>x.id==id), n=[...SAM.slice(i+1),...SAM.slice(0,i)].find(x=>!LAB[x.id]);
 if(n)openSample(n.id);else{v.pause();tab=SEG.every(s=>DONE.has(s.id))?'finish':'segs';render()}}

async function act(b){const d=b.dataset;
 if(d.r)return rate(+d.r);
 if(d.tab){tab=d.tab;v.pause();then_=null;$('flash').textContent='';fail('');if(tab=='segs'||tab=='samples')post('/api/start',{stage:tab=='segs'?'segments':'samples'}).catch(()=>{});
  render();if(tab=='samples'&&SAM.length)showSample();return}
 if(d.seg){const [id,r]=d.seg.split(':');seg=SEG.find(s=>s.id==id);render();return play(seg.recording,seg.video_start,seg.video_end,+r,()=>{watched.add(seg.id);$('flash').textContent='这一段放完了。没有漏掉或多出来的，就点“看完了”'})}
 if(d.miss){if(!seg||seg.id!=+d.miss)return fail('先播放段 '+d.miss+'，停在漏掉的那一下再点。');v.pause();return miss()}
 if(d.say){const [id,n,a]=d.say.split(':'),s=SEG.find(s=>s.id==id),h=s.hits.find(h=>h.n==n),was=MARKS.find(m=>m.segment==id&&m.hit==n);
  if(was&&was.answer==a){await post('/api/mark',{segment:+id,row:was.row,delete:true});MARKS=MARKS.filter(m=>m!==was)}
  else put((await post('/api/mark',{segment:+id,hit:+n,video_t:h.video_t0,answer:a})).row);return render()}
 if(d.del){const [id,r]=d.del.split(':');await post('/api/mark',{segment:+id,row:r,delete:true});MARKS=MARKS.filter(m=>!(m.segment==id&&m.row==r));return render()}
 if(d.done){const id=+d.done,on=!DONE.has(id);if(on&&!watched.has(id)&&!D.sealed&&!confirm('这一段还没有从头到尾放过一遍，确定看完了？'))return;
  DONE=new Set((await post('/api/done',{segment:id,done:on})).done);return render()}
 if(d.jump){const [id,t]=d.jump.split(':');seg=SEG.find(s=>s.id==id);return play(seg.recording,+t-1,+t+0.6,0.25)}
 if(d.sample)return openSample(d.sample);
 if(d.re){const [i,r]=d.re.split(':'),x=D.recheck[+i];return play(x.recording,x.video_t-2,x.video_t+1,+r)}
 if(d.fix){const x=D.recheck[+d.fix];if(x.sample){tab='samples';return openSample(x.sample)}
  tab='segs';seg=SEG.find(s=>s.id==x.segment);render();return play(x.recording,x.video_t-1,x.video_t+0.6,0.25)}
 if(b.id=='full')return showSample();
 if(b.id=='slow'){const s=SAM.find(x=>x.id==cur);return play(s.recording,s.video_t0-0.8,s.video_t1+0.5,0.25)}
 if(b.id=='snext')return nextSample();
 if(b.id=='seal'){if(!confirm('封存以后，盲标的这份就不能再改了。确定？'))return;await post('/api/seal',{});return location.reload()}
 if(b.id=='pp')return v.paused?v.play():v.pause();
 if(b.id=='bf'||b.id=='ff'){v.pause();v.currentTime+=b.id=='ff'?1/60:-1/60}
 if(b.id=='b1s')v.currentTime-=1;if(b.id=='f1s')v.currentTime+=1}
// One change at a time, after every J before it; a second click or key while one is being saved is dropped. J never is.
async function once(f){if(busy)return;busy=true;try{await settled();await f()}catch(e){}finally{busy=false}}
document.addEventListener('click',ev=>{const b=ev.target.closest('button,a');if(!b||b.disabled)return;if(b.tagName=='A')ev.preventDefault();b.blur();once(()=>act(b))});
document.addEventListener('keydown',ev=>{const text=ev.target.tagName==='INPUT'&&ev.target.type==='text', k=ev.key.toLowerCase();
 if(ev.ctrlKey||ev.altKey||ev.metaKey||ev.isComposing||ev.keyCode===229)return;     // Enter can end a word of the input method
 const card=tab=='samples'&&cur;
 if(k==='enter'&&card){ev.preventDefault();if(!ev.repeat)once(nextSample);return}
 if(text)return;
 if(k==='arrowleft'||k==='arrowright'){ev.preventDefault();v.pause();then_=null;v.currentTime+=(k==='arrowright'?1:-1)*(ev.shiftKey?1:1/60)}
 else if(ev.repeat){if(k===' ')ev.preventDefault()}
 else if(k===' '){ev.preventDefault();v.paused?v.play():v.pause()}
 else if(k==='j'&&tab=='segs'){ev.preventDefault();miss()}
 else if(k==='r'&&lastPlay){play(...lastPlay)}
 else if(card&&RK.includes(k)){document.querySelectorAll('[name=fresp]')[RK.indexOf(k)].checked=true}});
function cue(t){                                // the hit that is on now: lit from its window's opening a little past its end
 const L=tab=='segs'&&seg?seg.hits.map(h=>[h,'第 '+h.n+' 下']):tab=='samples'&&cur?[[SAM.find(x=>x.id==cur),'就是这一下']]:[];
 const on=L.filter(([h])=>t>=h.video_t0&&t<=h.video_t1+0.12).pop();
 const key=on?on[1]:null;if(key===lit)return;lit=key;$('screen').classList.toggle('hit',!!on);if(on)$('cue').textContent=on[1];
 document.querySelectorAll('tr[data-hit]').forEach(r=>r.classList.toggle('lit',!!on&&tab=='segs'&&r.dataset.hit==seg.id+':'+on[0].n))}
(function tick(){const t=v.currentTime;$('tv').textContent=fmt(t);cue(t);
 if(stopAt!==null&&t>=stopAt&&!v.paused){v.pause();stopAt=null;const f=then_;then_=null;if(f)f()}
 $('rel').textContent=tab=='segs'&&seg?'段 '+seg.id+' 内 '+(t-seg.video_start).toFixed(2)+' 秒':'';
 requestAnimationFrame(tick)})();
tab=D.recheck?'recheck':D.sealed?'finish':SEG.every(s=>DONE.has(s.id))?'samples':'segs';
if(SEG.length&&tab=='segs'){seg=SEG.find(s=>!DONE.has(s.id))||SEG[0];useRec(seg.recording);v.currentTime=seg.video_start}
render();if(tab=='samples'&&SAM.length){const s=SAM.find(x=>x.id==cur);useRec(s.recording);v.currentTime=s.video_t0}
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
    print(f"M8 测量: http://127.0.0.1:{port}  (标注存到 {sys.argv[1]})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
