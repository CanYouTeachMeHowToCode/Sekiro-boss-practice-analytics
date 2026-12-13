"""The blind labelling page of the M8 measurement (research/failure_attribution/plan_m8.md, step 3), on 127.0.0.1.

Usage: python -I m8_label.py <out dir> <config.json> [port]     (default 8792)

<out dir> is m8_measure.py prepare's. The page is sent segments.json and samples.json only: never the program's
responses, outcomes or the samples' groups (units.json and key.json stay on disk).
  1. the continuous segments (first): the owner marks every hit of the boss in each minute: when it reaches (or would
     reach) Wolf, its type, the response, the outcomes, or "not sure it is one"; each mark saved to segments_truth.csv
  2. the samples (after every segment is marked done): each sample is a unit named by its time, move and hit; the owner
     labels the response and the outcomes, or "can't tell"; saved to samples_truth.csv
"""
import csv
import json
import re
import sys
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OUT = Path(sys.argv[1])
CONFIG = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
VIDEOS = {r["name"]: Path(r["video"]) for r in CONFIG["recordings"]}
SEG_FIELDS = ["segment", "mark", "video_t", "type", "response", "outcomes", "uncertain", "note", "updated"]
SAMPLE_FIELDS = ["sample", "response", "outcomes", "note", "updated"]


def load(name):
    return json.loads((OUT / f"{name}.json").read_text(encoding="utf-8"))


def rows(name):
    p = OUT / f"{name}.csv"
    return list(csv.DictReader(open(p, encoding="utf-8"))) if p.exists() else []


def write(name, fields, data):
    with open(OUT / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(data)


def state():
    p = OUT / "segments_state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"done": []}


def now():
    return datetime.now().isoformat(timespec="seconds")


def save_mark(b):
    data = rows("segments_truth")
    if b.get("delete"):
        data = [r for r in data if not (r["segment"] == str(b["segment"]) and r["mark"] == str(b["mark"]))]
        write("segments_truth", SEG_FIELDS, data)
        return {}
    mark = b.get("mark") or max([int(r["mark"]) for r in data if r["segment"] == str(b["segment"])] + [0]) + 1
    row = {"segment": str(b["segment"]), "mark": str(mark), "video_t": f"{float(b['video_t']):.3f}", "type": b["type"],
           "response": b["response"], "outcomes": " ".join(b["outcomes"]), "uncertain": "1" if b.get("uncertain") else "0",
           "note": b.get("note", ""), "updated": now()}
    data = [r for r in data if not (r["segment"] == row["segment"] and r["mark"] == row["mark"])] + [row]
    data.sort(key=lambda r: (int(r["segment"]), float(r["video_t"])))
    write("segments_truth", SEG_FIELDS, data)
    return {"mark": mark}


def save_done(b):
    st = state()
    done = set(st["done"])
    (done.add if b["done"] else done.discard)(int(b["segment"]))
    st["done"] = sorted(done)
    (OUT / "segments_state.json").write_text(json.dumps(st), encoding="utf-8")
    return {}


def save_sample(b):
    data = [r for r in rows("samples_truth") if r["sample"] != b["sample"]]
    data.append({"sample": b["sample"], "response": b["response"], "outcomes": " ".join(b["outcomes"]),
                 "note": b.get("note", ""), "updated": now()})
    data.sort(key=lambda r: r["sample"])
    write("samples_truth", SAMPLE_FIELDS, data)
    return {}


PAGE = r"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>M8 测量：盲标</title>
<style>
body{margin:0;font:14px/1.5 system-ui,"Microsoft YaHei",sans-serif;background:#16181d;color:#e6e6e6}
#wrap{display:flex;height:100vh}#left{flex:0 0 60%;padding:12px;box-sizing:border-box;display:flex;flex-direction:column;gap:8px}
#right{flex:1;overflow-y:auto;padding:12px;box-sizing:border-box;border-left:1px solid #333}
video{width:100%;background:#000;border-radius:4px}.bar{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
button{background:#2b2f38;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 9px;cursor:pointer;font:inherit}
button:hover{background:#373c47}button.on{background:#c9a24a;color:#111;border-color:#c9a24a}
#now{font:15px monospace;padding:6px 10px;background:#0f1115;border-radius:4px}#warn{color:#ff8a7a;font-weight:bold}
.tabs button{font-size:15px;padding:5px 14px}.card{border:1px solid #333;border-radius:6px;padding:10px;margin-bottom:10px;background:#1c1f26}
.card.sel{border-color:#c9a24a}.card h3{margin:0 0 4px;font-size:15px}.muted{color:#999;font-size:12px}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0}td,th{border-bottom:1px solid #2c2f37;padding:2px 4px;text-align:left}
.opts{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}.opts label{background:#262a33;border:1px solid #3a3f4a;border-radius:4px;padding:1px 7px;cursor:pointer}
.opts input{margin-right:3px}input[type=text]{background:#0f1115;color:#e6e6e6;border:1px solid #444;border-radius:4px;padding:3px 6px;width:96%}
.saved{color:#8fbf8f;font-size:12px}#form{border:1px dashed #555;padding:8px;border-radius:6px;margin:6px 0}
</style></head><body><div id="wrap"><div id="left">
<video id="v" preload="auto" controls></video>
<div id="now">录像 <span id="tv">0:00.00</span>　<span id="rel"></span>　<span id="warn"></span></div>
<div class="bar">速度 <button data-r="0.1">0.1×</button><button data-r="0.25">0.25×</button><button data-r="0.5">0.5×</button><button data-r="1" class="on">1×</button>
 　<button id="b1s">−1 秒</button><button id="bf">−1 帧</button><button id="pp">播放/暂停</button><button id="ff">+1 帧</button><button id="f1s">+1 秒</button></div>
<div class="muted">键盘：J 点按记一下，退格 撤销刚记的，空格 播放/暂停，← → 逐帧，Shift+← → 一秒，A 在当前时刻手动加一下。录像里的时间。</div>
</div><div id="right">
<div class="bar tabs"><button id="t1" class="on">① 连续段（先做）</button><button id="t2">② 样本（后做）</button></div>
<div id="segs"></div><div id="samples" style="display:none"></div></div></div>
<script>
const SEG=__SEG__, SAM=__SAM__; let MARKS=__MARKS__, DONE=new Set(__DONE__), LAB=__LAB__;
const RESP=[['deflect','弹开'],['guard','格挡'],['mikiri','识破'],['lightning','雷反'],['dodge','垫步'],['jump','跳'],['prosthetic','义手忍具'],['attack','进攻'],['guard_up','举刀'],['none','没观察到应对'],['unsure','看不清']];
const OUTS=[['damage','掉血'],['posture_break','被打崩'],['death','死亡'],['both_recoil','双方震开'],['contact','碰到没掉血'],['no_contact','没接触'],['unsure','看不清']];
const TYPES=[['melee','刀'],['shot','飞行物'],['both','刀和飞行物分不开'],['unsure','看不清']];
const v=document.getElementById('v'); let rec=null, seg=null, sam=null, editing=null;
const fmt=t=>{const m=Math.floor(t/60);return m+':'+(t-m*60).toFixed(2).padStart(5,'0')};
const zh=(L,c)=>(L.find(x=>x[0]==c)||[c,c])[1];
function useRec(r){ if(rec!==r){ rec=r; v.src='/video/'+encodeURIComponent(r); } }
function radios(name,L,val){return '<div class="opts">'+L.map(([c,z])=>`<label><input type="radio" name="${name}" value="${c}" ${val==c?'checked':''}>${z}</label>`).join('')+'</div>'}
function checks(name,L,vals){return '<div class="opts">'+L.map(([c,z])=>`<label><input type="checkbox" name="${name}" value="${c}" ${vals.includes(c)?'checked':''}>${z}</label>`).join('')+'</div>'}
function picked(sel){return [...document.querySelectorAll(sel)].filter(x=>x.checked).map(x=>x.value)}
async function post(url,body){const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();if(!j.ok)alert(j.error);return j}
function renderSegs(){
  document.getElementById('segs').innerHTML = '<p class="muted"><b>两遍</b>：① 点"点按"，录像从段开头 0.25 倍慢放，Boss 主动出招的<b>每一下</b>（每一刀、突刺、射击、抓、雷；被弹开、格挡、识破、躲开、离你太远挥空的都算；连段每一刀分开算；刀和剑气同时出来的算一下）都按一下 <b>J</b>，按在刀挥到你所在位置、飞行物飞到或飞过你的那一刻。他弹开你的刀、走动、出招中途被打断都不算。时刻自动记下，不用停、不用逐帧（差个零点几秒没关系，按先后顺序配对）；按错了按<b>退格键</b>撤销最后一个。② 播完后逐个点"标"，它会从前 1.5 秒慢放重播，选应对和结果（类型默认是刀，飞行物才要改）。拿不准有没有这一下的，勾"不确定有没有"。这一页不显示程序的任何结果。</p>' +
  SEG.map(s=>{const ms=MARKS.filter(m=>m.segment==s.id).sort((a,b)=>a.video_t-b.video_t);
   return `<div class="card ${seg&&seg.id==s.id?'sel':''}" id="seg${s.id}"><h3>段 ${s.id}：${s.boss_zh}第 ${s.fight} 场，录像 ${fmt(s.video_start)}–${fmt(s.video_end)}</h3>
   <div class="bar"><button data-tap="${s.id}">▶ 点按（从段开头 0.25×）</button><button data-go="${s.id}">跳到段开头</button><button data-add="${s.id}">在当前时刻加一下</button>
   <button data-done="${s.id}" class="${DONE.has(s.id)?'on':''}">${DONE.has(s.id)?'这一段标完了 ✓':'这一段标完了'}</button> <span class="muted">已记 ${ms.length} 下，待标 ${ms.filter(m=>!m.response).length} 下</span><span id="flash" style="color:#f0c75e;font-weight:bold"></span></div>
   ${editing&&editing.segment==s.id?formHTML():''}
   <table><tr><th>录像</th><th>类型</th><th>应对</th><th>结果</th><th>不确定</th><th>备注</th><th></th></tr>
   ${ms.map(m=>`<tr><td><a href="#" data-jump="${m.video_t}">${fmt(+m.video_t)}</a></td><td>${zh(TYPES,m.type)}</td><td>${m.response?zh(RESP,m.response):'<span style="color:#ff8a7a">待标</span>'}</td><td>${(m.outcomes||'').split(' ').filter(x=>x).map(x=>zh(OUTS,x)).join('、')}</td><td>${m.uncertain=='1'?'是':''}</td><td>${m.note||''}</td>
   <td><button data-edit="${s.id}:${m.mark}">${m.response?'改':'标'}</button><button data-del="${s.id}:${m.mark}">删</button></td></tr>`).join('')}</table></div>`}).join('');
}
function formHTML(){const e=editing;return `<div id="form"><b>${e.mark?'改第 '+e.mark+' 下':'新的一下'}</b>　时刻 <span id="ft">${fmt(e.video_t)}</span> <button id="fnow">改成当前时刻</button>
 <div>类型 ${radios('ftype',TYPES,e.type)}</div><div>应对 ${radios('fresp',RESP,e.response)}</div><div>结果（可多选）${checks('fout',OUTS,(e.outcomes||'').split(' '))}</div>
 <label><input type="checkbox" id="func" ${e.uncertain=='1'?'checked':''}> 不确定有没有这一下</label> <input type="text" id="fnote" placeholder="备注" value="${(e.note||'').replace(/"/g,'&quot;')}">
 <div class="bar"><button id="freplay">▶ 重播（前 1.5 秒，0.25×）</button><button id="fsave">保存</button><button id="fnext">保存并标下一下</button><button id="fcancel">取消</button></div></div>`}
function renderSamples(){
  const el=document.getElementById('samples');
  if(SEG.some(s=>!DONE.has(s.id))){el.innerHTML='<p class="muted">先把所有连续段标完（每段点"这一段标完了"），再做样本。</p>';return}
  const n=SAM.filter(s=>LAB[s.id]).length;
  el.innerHTML=`<p class="muted">每个样本是程序找到的一下：时间、招式、动画里第几下告诉你是哪一下，不告诉你程序的判断。标你看到的应对和结果；看录像判断不了的选"看不清"。已标 ${n}/${SAM.length}。</p>`+
  SAM.map(s=>{const l=LAB[s.id]||{};return `<div class="card ${sam&&sam.id==s.id?'sel':''}" id="sam${s.id}"><h3>${s.id}　${s.boss_zh}第 ${s.fight} 场　录像 ${fmt(s.video_t0)}</h3>
  <div>招式：${s.move}　${s.hit}</div><div class="bar"><button data-play="${s.id}">▶ 从前 2 秒播放</button><button data-slow="${s.id}">▶ 0.25× 慢放</button></div>
  <div>应对 ${radios('r'+s.id,RESP,l.response)}</div><div>结果（可多选）${checks('o'+s.id,OUTS,(l.outcomes||'').split(' '))}</div>
  <input type="text" id="n${s.id}" placeholder="备注" value="${(l.note||'').replace(/"/g,'&quot;')}"> <button data-save="${s.id}">保存</button> <span class="saved">${l.updated?'已存 '+l.updated.slice(11):''}</span></div>`}).join('');
}
function rate(r){v.playbackRate=r;document.querySelectorAll('[data-r]').forEach(b=>b.classList.toggle('on',+b.dataset.r===r))}
function selSeg(id){seg=SEG.find(s=>s.id==id);sam=null;useRec(seg.recording)}
let tapping=null, tapStack=[];
async function tap(){if(!seg)return;const t=v.currentTime;const j=await post('/api/mark',{segment:seg.id,mark:null,video_t:t,type:'melee',response:'',outcomes:[],uncertain:false,note:''});
 MARKS.push({segment:String(seg.id),mark:String(j.mark),video_t:t,type:'melee',response:'',outcomes:'',uncertain:'0',note:''});tapStack.push([seg.id,j.mark]);renderSegs();
 const f=document.getElementById('flash');if(f){f.textContent='　● 记下 '+fmt(t)}}
async function untap(){const last=tapStack.pop();if(!last)return;await post('/api/mark',{segment:last[0],mark:last[1],delete:true});MARKS=MARKS.filter(x=>!(x.segment==String(last[0])&&x.mark==String(last[1])));renderSegs()}
function openMark(s,m){selSeg(+s);editing=Object.assign({},MARKS.find(x=>x.segment==String(s)&&x.mark==String(m)));editing.video_t=+editing.video_t;renderSegs();replay()}
function replay(){if(!editing)return;v.currentTime=Math.max(0,editing.video_t-1.5);rate(0.25);v.play();stopAt=editing.video_t+0.6}
let stopAt=null;
async function saveForm(){const e=editing;const type=picked('[name=ftype]')[0],resp=picked('[name=fresp]')[0],outs=picked('[name=fout]');
   if(!type||!resp||!outs.length){alert('类型、应对、结果都要选（看不清也算一个选项）');return false}
   const body={segment:e.segment,mark:e.mark,video_t:e.video_t,type,response:resp,outcomes:outs,uncertain:document.getElementById('func').checked,note:document.getElementById('fnote').value};
   const j=await post('/api/mark',body);const row={segment:String(e.segment),mark:String(j.mark),video_t:e.video_t,type,response:resp,outcomes:outs.join(' '),uncertain:body.uncertain?'1':'0',note:body.note};
   MARKS=MARKS.filter(x=>!(x.segment==row.segment&&x.mark==row.mark));MARKS.push(row);editing=null;renderSegs();return true}
function addMark(id){selSeg(id);v.pause();editing={segment:id,mark:null,video_t:v.currentTime,type:'melee',response:'',outcomes:'',uncertain:'0',note:''};renderSegs();document.getElementById('form').scrollIntoView({block:'nearest'})}
document.addEventListener('click',async ev=>{const b=ev.target.closest('button,a');if(!b)return;const d=b.dataset;
 if(b.id=='t1'||b.id=='t2'){document.getElementById('segs').style.display=b.id=='t1'?'':'none';document.getElementById('samples').style.display=b.id=='t2'?'':'none';document.getElementById('t1').classList.toggle('on',b.id=='t1');document.getElementById('t2').classList.toggle('on',b.id=='t2');if(b.id=='t2')renderSamples();return}
 if(d.r)rate(+d.r);
 if(d.go){selSeg(+d.go);v.currentTime=seg.video_start;renderSegs()}
 if(d.tap){selSeg(+d.tap);editing=null;tapping=seg.id;tapStack=[];v.currentTime=seg.video_start;rate(0.25);stopAt=seg.video_end+0.5;v.play();renderSegs()}
 if(d.add)addMark(+d.add);
 if(d.done){const id=+d.done,on=!DONE.has(id);const todo=MARKS.filter(m=>m.segment==String(id)&&!m.response).length;
   if(on&&todo&&!confirm('还有 '+todo+' 下没标应对，确定这一段标完了？'))return;
   await post('/api/done',{segment:id,done:on});on?DONE.add(id):DONE.delete(id);renderSegs()}
 if(d.jump){ev.preventDefault();v.pause();v.currentTime=+d.jump-0.5}
 if(d.edit){const [s,m]=d.edit.split(':');openMark(s,m)}
 if(b.id=='freplay')replay();
 if(b.id=='fnext'){const segId=editing.segment;if(await saveForm()){const next=MARKS.filter(x=>x.segment==String(segId)&&!x.response).sort((a,b)=>a.video_t-b.video_t)[0];if(next)openMark(segId,next.mark)}}
 if(d.del){const [s,m]=d.del.split(':');if(confirm('删掉这一下？')){await post('/api/mark',{segment:+s,mark:+m,delete:true});MARKS=MARKS.filter(x=>!(x.segment==s&&x.mark==m));renderSegs()}}
 if(b.id=='fnow'){editing.video_t=v.currentTime;document.getElementById('ft').textContent=fmt(editing.video_t)}
 if(b.id=='fcancel'){editing=null;renderSegs()}
 if(b.id=='fsave')await saveForm();
 if(d.play||d.slow){sam=SAM.find(s=>s.id==(d.play||d.slow));seg=null;useRec(sam.recording);v.currentTime=Math.max(0,sam.video_t0-2);rate(d.slow?0.25:1);v.play();document.querySelectorAll('#samples .card').forEach(c=>c.classList.toggle('sel',c.id=='sam'+sam.id))}
 if(d.save){const id=d.save,resp=picked(`[name=r${id}]`)[0],outs=picked(`[name=o${id}]`);if(!resp||!outs.length){alert('应对和结果都要选（看不清也算一个选项）');return}
   const note=document.getElementById('n'+id).value;await post('/api/sample',{sample:id,response:resp,outcomes:outs,note});LAB[id]={response:resp,outcomes:outs.join(' '),note,updated:new Date().toISOString()};renderSamples()}
 if(b.id=='pp')v.paused?v.play():v.pause();if(b.id=='bf'){v.pause();v.currentTime-=1/60}if(b.id=='ff'){v.pause();v.currentTime+=1/60}
 if(b.id=='b1s')v.currentTime-=1;if(b.id=='f1s')v.currentTime+=1;
});
document.addEventListener('keydown',ev=>{if(ev.target.tagName==='INPUT'&&ev.target.type==='text')return;
 if(ev.key===' '){ev.preventDefault();v.paused?v.play():v.pause()}
 else if(ev.key==='ArrowLeft'){ev.preventDefault();v.pause();v.currentTime-=ev.shiftKey?1:1/60}
 else if(ev.key==='ArrowRight'){ev.preventDefault();v.pause();v.currentTime+=ev.shiftKey?1:1/60}
 else if((ev.key==='a'||ev.key==='A')&&seg)addMark(seg.id)
 else if((ev.key==='j'||ev.key==='J')&&seg){ev.preventDefault();tap()}
 else if(ev.key==='Backspace'&&seg&&tapStack.length){ev.preventDefault();untap()}});
(function tick(){const t=v.currentTime;document.getElementById('tv').textContent=fmt(t);
 if(stopAt!==null&&t>=stopAt&&!v.paused){v.pause();stopAt=null}
 if(seg){document.getElementById('rel').textContent='段 '+seg.id+' 内 '+(t-seg.video_start).toFixed(2)+' 秒';document.getElementById('warn').textContent=(t<seg.video_start||t>seg.video_end)?'不在这一段里':''}
 else if(sam){document.getElementById('rel').textContent='相对这一下的判定开始 '+(t-sam.video_t0>=0?'+':'')+(t-sam.video_t0).toFixed(2)+' 秒';document.getElementById('warn').textContent=''}
 requestAnimationFrame(tick)})();
if(SEG.length){selSeg(SEG[0].id);v.currentTime=SEG[0].video_start} renderSegs();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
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
                j = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
                labels = {r["sample"]: r for r in rows("samples_truth")}
                page = (PAGE.replace("__SEG__", j(load("segments"))).replace("__SAM__", j(load("samples")))
                        .replace("__MARKS__", j(rows("segments_truth"))).replace("__DONE__", j(state()["done"]))
                        .replace("__LAB__", j(labels)))
                return self._send(200, page, "text/html; charset=utf-8")
            m = re.fullmatch(r"/video/(.+)", path)
            if m:
                from urllib.parse import unquote
                return self.video(VIDEOS[unquote(m.group(1))])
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
        handlers = {"/api/mark": save_mark, "/api/done": save_done, "/api/sample": save_sample}
        if self.path not in handlers:
            return self._send(404, "not found", "text/plain")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8"))
            self._send(200, json.dumps({"ok": True, **handlers[self.path](body)}), "application/json")
        except Exception as ex:  # noqa: BLE001
            self._send(400, json.dumps({"ok": False, "error": str(ex)}, ensure_ascii=False), "application/json")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 8792
    print(f"M8 测量盲标: http://127.0.0.1:{port}  (标注存到 {OUT})", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
