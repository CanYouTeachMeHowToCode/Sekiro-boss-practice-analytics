"""The labelling page of the M8 measurement (research/failure_attribution/plan_m8.md, step 3), on 127.0.0.1.

Usage: python -I m8_label.py <out dir> [port]     (default 8792; <out dir> is m8_measure.py prepare's)

Until the labels are sealed the page is sent segments.json, and samples.json once every segment is done: when a hit came,
its move and which hit of it, never the program's responses, outcomes, evidence, or why a card was chosen (they stay on
disk).
  1. the segments: each plays with a flash at every hit the program found; the owner marks the ones that are missing (J) or
     not there, and says when it is done; saved to segments_truth.csv
  2. the cards: one hit each, and one answer: the last thing the owner started until it met him or its flash ended (an
     action started during the flash counts, as in responses.doing(); owner, 2026-12-16), or "can't tell"; saved to
     samples_truth.csv. How long ago that was is the log's to tell, not the eye's
  3. sealing: m8_measure.py's seal(), once nothing is missing. After it those two tables take no change
  4. the clips worth a look (review.json, after m8_measure.py score): what is left open, with the program's answer, what
     the log has around it and the owner's note on it; saved to review_truth.csv, with a note of the review if the owner
     writes one (owner, 2026-12-16)
Every change is checked and written by the server before the page shows it, one at a time in the order it was made. timing.csv
keeps how long each segment and card took by the page's clock, how often it was played, and how often slowly.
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

    def write(self, name, fields, data):
        path = self.out / f"{name}.csv"
        tmp = Path(f"{path}.tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(data)
        os.replace(tmp, path)

    def done(self):
        path = self.out / "segments_state.json"
        return json.loads(path.read_text(encoding="utf-8"))["done"] if path.exists() else []

    def ready(self):
        """Whether the cards may be shown: every segment was looked through."""
        return set(self.done()) == {s["id"] for s in self.segments}

    def clips(self):
        path = self.out / "review.json"
        return json.loads(path.read_text(encoding="utf-8")) if self.sealed() and path.exists() else None

    def took(self, stage, what, b, unsure=False):
        """Add a line to timing.csv: the page's clock, so a break with the page hidden is not in it."""
        t = b.get("timing") or {}
        self.write("timing", mm.TIMING_FIELDS, [*self.rows("timing"), {
            "time": now(), "stage": stage, "id": what, "seconds": f"{float(t.get('seconds', 0)):.1f}", "plays": int(t.get("plays", 0)),
            "slow": int(t.get("slow", 0)), "unsure": "1" if unsure else "0"}])

    def open(self):
        if self.sealed():
            raise Refused("标注已经封存了，不能再改。刷新页面看复核。")

    def mark(self, b):
        """Say something of a segment: a hit is missing at a time, or a listed one is not there or not clear. With
        "delete", take it back."""
        self.open()
        data, seg, hit = self.rows("segments_truth"), str(b["segment"]), str(b.get("hit") or "")
        if b.get("delete"):
            left = [r for r in data if not (r["segment"] == seg and r["row"] == str(b["row"]))]
            if len(left) == len(data):
                raise Refused("这一条已经不在了，刷新页面看看。")
            self.write("segments_truth", mm.SEG_FIELDS, left)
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
        self.write("segments_truth", mm.SEG_FIELDS, sorted(data, key=lambda r: (int(r["segment"]), float(r["video_t"]))))
        return {"row": row}

    def finish(self, b):
        """Say that a segment was looked through, or open it again. With the last one come the cards."""
        self.open()
        if int(b["segment"]) not in {s["id"] for s in self.segments}:
            raise Refused(f"没有段 {b['segment']}")
        done = (set(self.done()) | {int(b["segment"])}) if b["done"] else (set(self.done()) - {int(b["segment"])})
        mm.save(self.out / "segments_state.json", {"done": sorted(done)})
        if b["done"]:
            self.took("segment", b["segment"], b)
        return {"done": sorted(done), "samples": self.samples if self.ready() else []}

    def sample(self, b):
        self.open()
        if not self.ready():
            raise Refused("先把录像段看完。")
        if b["sample"] not in {s["id"] for s in self.samples}:
            raise Refused(f"没有样本 {b['sample']}")
        if b.get("response") not in mm.LABEL_RESPONSES:
            raise Refused("没选应对")
        row = {"sample": b["sample"], "response": b["response"], "note": b.get("note", ""), "updated": now()}
        data = [r for r in self.rows("samples_truth") if r["sample"] != b["sample"]] + [row]
        self.write("samples_truth", mm.SAMPLE_FIELDS, sorted(data, key=lambda r: r["sample"]))
        self.took("card", b["sample"], b, b["response"] == "unsure")
        return {"row": row}

    def seal(self, b):
        self.open()
        try:
            mm.seal(self.out)
        except SystemExit as ex:
            raise Refused(str(ex)) from None
        return {}

    def review(self, b):
        """What the owner says of an open item, after the score. The sealed labels stay as they are."""
        if b.get("item") not in {x["item"] for c in self.clips() or () for x in c["items"]}:
            raise Refused(f"没有要复核的 {b.get('item')}")
        if b.get("answer") not in mm.REVIEW_ANSWERS:
            raise Refused("没选答案")
        row = {"item": b["item"], "answer": b["answer"], "note": b.get("note", ""), "updated": now()}
        data = [r for r in self.rows("review_truth") if r["item"] != b["item"]] + [row]
        self.write("review_truth", mm.REVIEW_FIELDS, sorted(data, key=lambda r: r["item"]))
        return {"row": row}

    def page(self):
        """What the page is sent."""
        ready = self.ready()
        return {"segments": self.segments, "samples": self.samples if ready else [], "cards": len(self.samples),
                "marks": self.rows("segments_truth"), "done": self.done(), "sealed": self.sealed(),
                "labels": {r["sample"]: r for r in self.rows("samples_truth")} if ready else {}, "mode": self.manifest["mode"],
                "clips": self.clips(), "reviewed": {r["item"]: r for r in self.rows("review_truth")}}


def now():
    return datetime.now().isoformat(timespec="seconds")


PAGE = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>M8 测量</title>
<style>
body{margin:0;font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif;background:#16181d;color:#e6e6e6}
#wrap{display:flex;height:100vh}#left{flex:0 0 62%;padding:12px;box-sizing:border-box;display:flex;flex-direction:column;gap:8px}
#right{flex:1;overflow-y:auto;padding:12px;box-sizing:border-box;border-left:1px solid #333}
#screen{position:relative;border:4px solid transparent;border-radius:6px}#screen.hit{border-color:#ffd24a}#screen.dim{border-color:#8a94a6}
video{width:100%;display:block;background:#000}#cue{position:absolute;left:50%;top:14%;transform:translateX(-50%);display:none;background:#ffd24a;color:#111;font:bold 17px system-ui,"Microsoft YaHei";padding:3px 12px;border-radius:4px}
#screen.hit #cue,#screen.dim #cue{display:block}#screen.dim #cue{background:#8a94a6}
.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
button{background:#2b2f38;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 9px;cursor:pointer;font:inherit}
button:hover{background:#373c47}button.on{background:#c9a24a;color:#111;border-color:#c9a24a}button:disabled{opacity:.45;cursor:default}
button.big{font-size:15px;padding:6px 14px}
#now{font:15px monospace;padding:6px 10px;background:#0f1115;border-radius:4px}#flash{color:#f0c75e;font-weight:bold}
#err{display:none;background:#5a1f1f;border:1px solid #ff8a7a;border-radius:4px;padding:8px 10px;font-size:15px;font-weight:bold;white-space:pre-wrap}
.tabs button{font-size:15px;padding:5px 14px}.card{border:1px solid #333;border-radius:6px;padding:10px;margin-bottom:10px;background:#1c1f26}
.card.sel{border-color:#c9a24a}.card h3{margin:0 0 4px;font-size:15px}.muted{color:#999;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}td,th{border-bottom:1px solid #2c2f37;padding:2px 4px;text-align:left}
tr.lit td{background:#3a3318}ul{margin:4px 0;padding-left:20px}
.opts{display:flex;flex-direction:column;gap:4px;margin:6px 0}.opts label{background:#262a33;border:1px solid #3a3f4a;border-radius:4px;padding:3px 9px;cursor:pointer}
.opts label:has(input:checked){background:#c9a24a;color:#111;border-color:#c9a24a}.opts kbd{font:12px monospace;opacity:.65;margin:0 6px 0 2px}.opts small{opacity:.7;margin-left:6px}
input[type=text]{background:#0f1115;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 6px;width:96%}
.red{color:#ff8a7a}.chips{display:flex;flex-wrap:wrap;gap:3px;margin:8px 0}.chips button{padding:1px 5px;font-size:12px}.chips .ok{background:#2d4a33;border-color:#3f6b49}
.chips .cur{outline:2px solid #c9a24a}.item{border-top:1px solid #333;padding-top:6px;margin-top:8px}
</style></head><body><div id="wrap"><div id="left">
<div id="err"></div>
<div id="screen"><video id="v" preload="auto" controls></video><div id="cue"></div></div>
<div id="now">录像 <span id="tv">0:00.00</span>　<span id="rel"></span>　<span id="flash"></span></div>
<div class="bar">速度 <button data-r="0.1">0.1×</button><button data-r="0.25">0.25×</button><button data-r="0.5">0.5×</button><button data-r="1" class="on">1×</button>
 　<button id="b1s">−1 秒</button><button id="bf">−1 帧</button><button id="pp">播放/暂停</button><button id="ff">+1 帧</button><button id="f1s">+1 秒</button></div>
<div class="muted">空格 播放/暂停，← → 逐帧，Shift+← → 一秒，R 重播，S 慢放，E 前后多看一点。</div>
</div><div id="right">
<div class="bar tabs"><button data-tab="segs">① 看录像段</button><button data-tab="samples">② 样本</button><button data-tab="finish">③ 封存</button><button data-tab="review">④ 复核</button></div>
<div id="body"></div></div></div>
<script>
const D=__DATA__; let MARKS=D.marks, DONE=new Set(D.done), LAB=D.labels, SAM=D.samples, SAID=D.reviewed; const SEG=D.segments;
const RESP=[['deflect','弹开','刀碰上了，完美弹开'],['guard','格挡','刀碰上了，没弹准'],['mikiri','识破','踩住突刺'],['lightning','雷反','在空中接住雷'],['dodge','垫步','垫步、闪身；倒地或受击时按垫步键起身也算；垫步里出的刀也算垫步'],['jump','跳','起跳，还没落地'],['prosthetic','义手忍具',''],['combat_art','战技',''],['attack','进攻','你出了刀，或刀刚被他弹开'],['guard_up','举刀没挡到','按着防御，刀上没接到攻击：没打到你，或者挡不住（危招、按晚了、从背后）'],['none','没有动作','走、跑（按住垫步键冲刺也算跑）、站着、已经落地、松开了防御、刚被打中'],['unsure','看不清','']];
const RK=['1','2','3','4','5','6','7','8','9','0','-','='], SAY=[['right','程序对'],['wrong','程序不对'],['unsure','看不出来']];
const $=id=>document.getElementById(id), v=$('v');
let rec=null, seg=null, cur=null, clip=null, tab='segs', stopAt=null, then_=null, busy=false, lastPlay=null, watched=new Set(), lit=null;
let queue=Promise.resolve(), waiting=0;         // the J marks on their way
// how long the page was looked at since a card or a segment began, and how often it was played
let clock={id:null,from:0,off:0,hid:0,plays:0,slow:0};
function begin(id){if(clock.id!==id)clock={id,from:performance.now(),off:0,hid:0,plays:0,slow:0}}
const timing=()=>({seconds:(performance.now()-clock.from-clock.off)/1000,plays:clock.plays,slow:clock.slow});
v.addEventListener('play',()=>{if(tab=='segs'&&seg)begin('seg'+seg.id)});      // by any button, the space bar or the player's own
document.addEventListener('visibilitychange',()=>{if(document.hidden)clock.hid=performance.now();else if(clock.hid){clock.off+=performance.now()-clock.hid;clock.hid=0}});
const fmt=t=>{const m=Math.floor(t/60);return m+':'+(t-m*60).toFixed(2).padStart(5,'0')};
const esc=s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/"/g,'&quot;');
function fail(msg){$('err').textContent=msg||'';$('err').style.display=msg?'block':'none'}
// Nothing on the page changes before the server has saved it: post() throws when it did not.
async function post(url,body){let j;
 try{const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});j=await r.json()}
 catch(e){fail('没有保存：连不上标注程序。刚才这一步没有记下来，程序恢复后重做一次。');throw e}
 if(!j.ok){fail('没有保存：'+j.error);throw new Error(j.error)}
 fail('');return j}
function useRec(r){if(rec!==r){rec=r;v.src='/video/'+encodeURIComponent(r)}}
function rate(r){v.playbackRate=r;v.defaultPlaybackRate=r;document.querySelectorAll('[data-r]').forEach(b=>b.classList.toggle('on',+b.dataset.r===r))}
function play(r,from,to,speed,next){$('flash').textContent='';useRec(r);lastPlay=[r,from,to,speed,next];v.currentTime=Math.max(0,from);rate(speed);stopAt=to;then_=next||null;clock.plays++;if(speed<1)clock.slow++;v.play()}
const marksOf=id=>MARKS.filter(m=>m.segment==String(id)).sort((a,b)=>a.video_t-b.video_t);

function render(){
 document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('on',b.dataset.tab==tab));
 $('body').innerHTML=(D.mode=='formal'?'':'<p class="muted">演练：走一遍流程，成绩不算数。</p>')+(D.sealed&&tab!='review'?'<p class="red">已经封存，①②不能再改。</p>':'')+{segs:segsHTML,samples:samplesHTML,finish:finishHTML,review:reviewHTML}[tab]()}

function segsHTML(){
 return `<p>程序找到的每一下，播到时画面会<b style="color:#ffd24a">闪金框</b>并写上第几下。你只找两种错：</p><ul><li><b>漏了</b>：Boss 明明打了一下，却没有闪。按 <b>J</b> 记下那一刻。</li><li><b>多了</b>：闪了，但 Boss 没有打这一下。在表里点“没有”。</li></ul><p>都对就什么也不用标，看完点“看完了”。挥空的、离你很远的也算打了一下；他弹开你的刀、走动、出招中途被打断不算。飞行物在<b>射出</b>的那一刻闪。</p>`+
 SEG.map(s=>{const ms=marksOf(s.id), gone=ms.filter(m=>m.answer=='missing');
  return `<div class="card ${seg&&seg.id==s.id?'sel':''}"><h3>段 ${s.id}：${s.boss_zh}第 ${s.fight} 场，录像 ${fmt(s.video_start)}–${fmt(s.video_end)}，程序找到 ${s.hits.length} 下</h3>
  <div class="bar"><button class="big" data-seg="${s.id}:0.5">▶ 0.5× 播放</button><button data-seg="${s.id}:0.25">▶ 0.25×</button><button data-seg="${s.id}:1">▶ 原速</button><button data-miss="${s.id}">漏了一下（J）</button>
  <button data-done="${s.id}" class="big ${DONE.has(s.id)?'on':''}">${DONE.has(s.id)?'看完了 ✓':'看完了'}</button></div>
  ${gone.length?'<p>你记下的漏掉：'+gone.map(m=>`<button data-jump="${s.id}:${m.video_t}">${fmt(+m.video_t)}</button> <button data-del="${s.id}:${m.row}">删</button>`).join('　')+'</p>':''}
  <table><tr><th></th><th>录像</th><th>哪一下</th><th></th></tr>
  ${s.hits.map(h=>{const a=(ms.find(m=>m.hit==String(h.n))||{}).answer;return `<tr data-hit="${h.n}"><td>${h.n}</td><td><button data-jump="${s.id}:${h.video_t0}">${fmt(h.video_t0)}</button></td><td>${h.move}　<span class="muted">${h.hit}</span></td><td style="white-space:nowrap"><button data-say="${s.id}:${h.n}:extra" class="${a=='extra'?'on':''}">没有</button> <button data-say="${s.id}:${h.n}:unsure" class="${a=='unsure'?'on':''}">看不清</button></td></tr>`}).join('')}</table></div>`}).join('')}

function samplesHTML(){
 if(!SAM.length)return `<p class="muted">先把录像段看完（每段点“看完了”），再做 ${D.cards} 个样本。</p>`;
 if(!cur)cur=(SAM.find(s=>!LAB[s.id])||SAM[0]).id;
 const s=SAM.find(x=>x.id==cur), l=LAB[cur]||{}, n=SAM.filter(x=>LAB[x.id]).length;
 return `<p><b>到这一下打到你、或金框闪完为止，你最后开始的动作是什么？</b>已标 ${n}/${SAM.length}。</p><ul class="muted"><li>刀碰上了就选弹开、格挡或识破。没碰上，选你最后开始的那个动作。</li><li>金框闪的时候才开始的动作也算，以最后开始的那个为准；垫步里出的刀算那次垫步。</li><li>挨了打也照样选。动作隔了多久不用管，时限由程序按日志算。</li><li>做完之后已经在走、跑、落地、松开防御，选“没有动作”。</li>${s.fired?`<li>这是飞行物：灰框是射出，${s.arrives?'金框是按距离和速度算的到达时刻，不表示打中了你。看到达那一刻。':'到达时刻算不出来，你看它飞到你身边的那一刻。'}</li>`:''}</ul>
 <div class="card sel"><h3>${s.id}　${s.boss_zh}第 ${s.fight} 场　录像 ${fmt(s.video_t0)}</h3><div>${s.move}　<span class="muted">${s.hit}</span></div>
 <div class="bar"><button id="full">▶ 重播（R）</button><button id="slow">▶ 慢放（S）</button><button id="more">▶ 前后多看一点（E）</button></div>
 <div class="opts">${RESP.map(([c,z,d],i)=>`<label><input type="radio" name="fresp" value="${c}" ${l.response==c?'checked':''}><kbd>${RK[i]}</kbd>${z}${d?'<small>'+d+'</small>':''}</label>`).join('')}</div>
 <input type="text" id="fnote" placeholder="备注（可以不写）" value="${esc(l.note)}"><div class="bar" style="margin-top:6px"><button id="snext" class="big" ${D.sealed?'disabled':''}>保存，下一个（回车）</button><span class="muted">${l.updated?'已存 '+l.updated.slice(11):'没标'}</span></div></div>
 <div class="chips">${SAM.map(x=>`<button data-sample="${x.id}" class="${LAB[x.id]?'ok':''} ${x.id==cur?'cur':''}">${x.id.slice(1)}</button>`).join('')}</div>`}

function finishHTML(){const todo=SEG.filter(s=>!DONE.has(s.id)), left=D.cards-Object.keys(LAB).length;
 return `<div class="card"><h3>封存</h3><p>全部标完以后点封存：两张表原样存成一份，之后不能再改。封存前不计分，也不显示程序的答案。“看不清”算标了，空着不算。</p>
 <p>① 还有 <b>${todo.length}</b> 段没看完${todo.length?'（段 '+todo.map(s=>s.id).join('、')+'：看完要点“看完了”）':''}。<br>② 还有 <b>${left}</b> 个样本没标。</p><button id="seal" class="big" ${D.sealed||todo.length||left?'disabled':''}>${D.sealed?'已封存 ✓':'封存'}</button>${D.sealed&&!D.clips?'<p>告诉 Claude 计分。计分后这里的“④ 复核”会有内容。</p>':''}</div>`}

function reviewHTML(){
 if(!D.clips)return '<p class="muted">封存并计分以后，这里列出最值得你看的几段，最多 7 段。</p>';
 if(!D.clips.length)return '<p>没有需要你看的。</p>';
 const L=D.clips.flatMap(c=>c.items), n=L.filter(x=>SAID[x.item]).length;
 return `<p>最值得看的 ${D.clips.length} 段，共 ${L.length} 处，已看 ${n} 处。这里可以看程序的答案和日志里的记录。看不出来就选“看不出来”；不看的会记成“没核实”。它们不改变盲标的结论。全部选完告诉 Claude。</p>`+
 D.clips.map(c=>`<div class="card ${clip===c.id?'sel':''}"><h3>${c.id}　${c.items[0].boss_zh}第 ${c.fight} 场　录像 ${fmt(c.video_start)}–${fmt(c.video_end)}</h3>
 <div class="bar"><button class="big" data-clip="${c.id}:1">▶ 播放</button><button data-clip="${c.id}:0.25">▶ 慢放</button></div>
 ${c.items.map((x,i)=>{const a=SAID[x.item]||{};return `<div class="item"><div><button data-at="${c.id}:${i}">${fmt(x.video_t)}</button> <b>${x.question}</b></div>
 <div class="muted">${x.name}${x.what?'：'+x.what:''}　${x.hit}</div><div>程序：<b>${x.program}</b>${x.yours?'　你标的：<b>'+x.yours+'</b>':''}</div>${x.facts?'<div class="muted">日志里（秒，相对这一下）：'+x.facts+'</div>':''}
 ${x.note?'<div>你当时的备注：<b>'+esc(x.note)+'</b></div>':''}
 <div class="bar" style="margin-top:4px">${SAY.map(([k,z])=>`<button data-answer="${x.item}:${k}" class="${a.answer==k?'on':''}">${z}</button>`).join('')}</div>
 <input type="text" data-rnote="${x.item}" placeholder="复核备注（可以不写，比如正确答案是什么）" value="${esc(reviewNote(x.item))}"></div>`}).join('')}</div>`).join('')}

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
const card=()=>SAM.find(x=>x.id==cur), over=s=>Math.max(s.video_t1,s.arrives||0);
function showCard(how){const s=card();
 if(how=='slow')play(s.recording,s.video_t0-0.8,over(s)+0.4,0.25);else if(how=='more')play(s.recording,s.video_t0-4,over(s)+3,1);else play(s.recording,s.video_t0-2,over(s)+1,1)}
function openSample(id){cur=id;begin(id);render();showCard()}
async function nextSample(){if(D.sealed)return;const id=cur;const j=await post('/api/sample',{sample:id,response:(document.querySelector('[name=fresp]:checked')||{}).value||'',note:$('fnote').value,timing:timing()});LAB[id]=j.row;clock.id=null;
 const i=SAM.findIndex(x=>x.id==id), n=[...SAM.slice(i+1),...SAM.slice(0,i)].find(x=>!LAB[x.id]);
 if(n)openSample(n.id);else{v.pause();tab='finish';render()}}

async function act(b){const d=b.dataset;
 if(d.r)return rate(+d.r);
 if(d.tab){tab=d.tab;v.pause();then_=null;$('flash').textContent='';fail('');render();if(tab=='samples'&&SAM.length)openSample(cur);return}
 if(d.seg){const [id,r]=d.seg.split(':');seg=SEG.find(s=>s.id==id);begin('seg'+id);render();return play(seg.recording,seg.video_start,seg.video_end,+r,()=>{watched.add(seg.id);$('flash').textContent='这一段放完了。没有漏掉或多出来的，就点“看完了”'})}
 if(d.miss){if(!seg||seg.id!=+d.miss)return fail('先播放段 '+d.miss+'，停在漏掉的那一下再点。');v.pause();return miss()}
 if(d.say){const [id,n,a]=d.say.split(':'),s=SEG.find(s=>s.id==id),h=s.hits.find(h=>h.n==n),was=MARKS.find(m=>m.segment==id&&m.hit==n);
  if(was&&was.answer==a){await post('/api/mark',{segment:+id,row:was.row,delete:true});MARKS=MARKS.filter(m=>m!==was)}
  else put((await post('/api/mark',{segment:+id,hit:+n,video_t:h.video_t0,answer:a})).row);return render()}
 if(d.del){const [id,r]=d.del.split(':');await post('/api/mark',{segment:+id,row:r,delete:true});MARKS=MARKS.filter(m=>!(m.segment==id&&m.row==r));return render()}
 if(d.done){const id=+d.done,on=!DONE.has(id);if(on&&!watched.has(id)&&!confirm('这一段还没有从头到尾放过一遍，确定看完了？'))return;
  const j=await post('/api/done',{segment:id,done:on,timing:clock.id=='seg'+id?timing():{}});DONE=new Set(j.done);SAM=j.samples;if(on)$('flash').textContent=SAM.length?'录像段都看完了，去做“② 样本”':'';return render()}
 if(d.jump){const [id,t]=d.jump.split(':');seg=SEG.find(s=>s.id==id);return play(seg.recording,+t-1,+t+0.6,0.25)}
 if(d.sample)return openSample(d.sample);
 if(d.clip){const [id,r]=d.clip.split(':'),c=D.clips.find(c=>c.id==id);clip=id;render();return play(c.recording,c.video_start,c.video_end,+r)}
 if(d.at){const [id,i]=d.at.split(':'),c=D.clips.find(c=>c.id==id),x=c.items[+i];clip=id;return play(c.recording,x.video_t-1,x.video_t+0.6,0.25)}
 if(d.answer){const [item,a]=d.answer.split(':');SAID[item]=(await post('/api/review',{item,answer:a,note:reviewNote(item)})).row;return render()}
 if(b.id=='full')return showCard();if(b.id=='slow')return showCard('slow');if(b.id=='more')return showCard('more');
 if(b.id=='snext')return nextSample();
 if(b.id=='seal'){if(!confirm('封存以后，①②就不能再改了。确定？'))return;await post('/api/seal',{});return location.reload()}
 if(b.id=='pp')return v.paused?v.play():v.pause();
 if(b.id=='bf'||b.id=='ff'){v.pause();v.currentTime+=b.id=='ff'?1/60:-1/60}
 if(b.id=='b1s')v.currentTime-=1;if(b.id=='f1s')v.currentTime+=1}
// One change at a time, after every J before it; a second click or key while one is being saved is dropped. J never is.
async function once(f){if(busy)return;busy=true;try{await settled();await f()}catch(e){}finally{busy=false}}
document.addEventListener('click',ev=>{const b=ev.target.closest('button,a');if(!b||b.disabled)return;if(b.tagName=='A')ev.preventDefault();b.blur();once(()=>act(b))});
// A review note goes with the answer; written after it, it is saved when the box is left, in turn before any click after it.
// Before an answer it is kept on the page (RN) and goes with the answer.
const RN={}, reviewNote=item=>item in RN?RN[item]:((SAID[item]||{}).note||'');
document.addEventListener('input',ev=>{const item=ev.target.dataset&&ev.target.dataset.rnote;if(item)RN[item]=ev.target.value});
document.addEventListener('change',ev=>{const item=ev.target.dataset&&ev.target.dataset.rnote, note=ev.target.value;
 if(item&&SAID[item]&&SAID[item].answer)enqueue(async()=>{SAID[item]=(await post('/api/review',{item,answer:SAID[item].answer,note})).row})});
document.addEventListener('keydown',ev=>{const text=ev.target.tagName==='INPUT'&&ev.target.type==='text', k=ev.key.toLowerCase();
 if(ev.ctrlKey||ev.altKey||ev.metaKey||ev.isComposing||ev.keyCode===229)return;     // Enter can end a word of the input method
 const on=tab=='samples'&&cur&&SAM.length;
 if(k==='enter'&&on){ev.preventDefault();if(!ev.repeat)once(nextSample);return}
 if(text)return;
 if(k==='arrowleft'||k==='arrowright'){ev.preventDefault();v.pause();then_=null;v.currentTime+=(k==='arrowright'?1:-1)*(ev.shiftKey?1:1/60)}
 else if(ev.repeat){if(k===' ')ev.preventDefault()}
 else if(k===' '){ev.preventDefault();v.paused?v.play():v.pause()}
 else if(k==='j'&&tab=='segs'){ev.preventDefault();miss()}
 else if(k==='r'){if(on)showCard();else if(lastPlay)play(...lastPlay)}
 else if(k==='s'){if(on)showCard('slow');else if(lastPlay)play(lastPlay[0],lastPlay[1],lastPlay[2],0.25,lastPlay[4])}
 else if(k==='e'){if(on)showCard('more')}
 else if(on&&RK.includes(k)){document.querySelectorAll('[name=fresp]')[RK.indexOf(k)].checked=true}});
// what is on now: [from, to, words, grey, the row it is]
function cues(){
 if(tab=='segs'&&seg)return seg.hits.map(h=>[h.video_t0,h.fired?h.video_t0+0.15:h.video_t1+0.12,'第 '+h.n+' 下'+(h.fired?'（射出）':''),0,h.n]);
 if(tab=='samples'&&cur&&SAM.length){const s=card();
  return !s.fired?[[s.video_t0,s.video_t1+0.12,'就是这一下']]:s.arrives?[[s.video_t0,s.video_t0+0.1,'射出',1],[s.arrives-0.02,s.arrives+0.15,'到达：就是这一下']]:[[s.video_t0,s.video_t0+0.3,'射出：就是这一下']]}
 if(tab=='review'&&clip)return D.clips.find(c=>c.id==clip).items.map((x,i,L)=>[x.video_t-0.02,x.video_t+0.2,L.length>1?'第 '+(i+1)+' 处':'这里']);
 return []}
function cue(t){const on=cues().filter(c=>t>=c[0]&&t<=c[1]).pop(), key=on?on[2]+on[0]:null;
 if(key===lit)return;lit=key;$('screen').className=on?(on[3]?'dim':'hit'):'';if(on)$('cue').textContent=on[2];
 document.querySelectorAll('tr[data-hit]').forEach(r=>r.classList.toggle('lit',!!on&&r.dataset.hit==String(on[4])&&r.closest('.card').classList.contains('sel')))}
(function tick(){const t=v.currentTime;$('tv').textContent=fmt(t);cue(t);
 if(stopAt!==null&&t>=stopAt&&!v.paused){v.pause();stopAt=null;const f=then_;then_=null;if(f)f()}
 const s=tab=='samples'&&cur&&SAM.length?card():null;
 $('rel').textContent=s?'相对'+(s.fired?(s.arrives?'到达':'射出'):'这一下')+' '+((x=>(x>=0?'+':'')+x.toFixed(2))(t-(s.arrives||s.video_t0)))+' 秒':tab=='segs'&&seg?'段 '+seg.id+' 内 '+(t-seg.video_start).toFixed(2)+' 秒':'';
 requestAnimationFrame(tick)})();
tab=D.clips?'review':D.sealed?'finish':SAM.length?'samples':'segs';
if(tab=='segs'&&SEG.length){seg=SEG.find(s=>!DONE.has(s.id))||SEG[0];useRec(seg.recording);v.currentTime=seg.video_start}
render();if(tab=='samples'){useRec(card().recording);v.currentTime=card().video_t0-2}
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
                    "/api/seal": self.labels.seal, "/api/review": self.labels.review}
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
