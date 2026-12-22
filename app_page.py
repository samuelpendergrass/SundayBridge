"""
SundayBridge, the Mac app's window: Dashboard, Schedule (with past services) and Settings, served at /app on the operator port.
It talks to the same /api addresses as the operator page, which stays for the detailed settings.
Everything from Planning Center or the captions is put on the page as text, never as HTML.
"""

import app_settings

APP_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>SundayBridge</title>
<link rel="icon" href="data:,">
<style>
:root{color-scheme:dark;--bg:#08060d;--panel:rgba(14,9,24,.86);--line:#3a2a5c;--soft:rgba(255,255,255,.08);--ink:#fff;--dim:#c3b8d9;--red:#f4676b;
--grad:linear-gradient(90deg,#7b2ff0,#c0489a,#f2a043);--btn:linear-gradient(90deg,#6c27d9,#a8438f,#b4562c)}
*{box-sizing:border-box}
html,body{margin:0;height:100%}
/* the soft purple glow the phone page uses */
body{background:radial-gradient(90% 55% at 100% 0%,rgba(109,40,217,.34),transparent 62%),radial-gradient(70% 50% at 0% 100%,rgba(124,58,237,.26),transparent 60%),var(--bg);color:var(--ink);font:13px/1.35 -apple-system,BlinkMacSystemFont,Inter,sans-serif;display:flex;flex-direction:column;overflow:hidden}
header{display:flex;gap:10px;align-items:center;padding:10px 16px;background:rgba(30,22,46,.82);border-bottom:1px solid #0009}
header>div{flex:1 1 90px;min-width:0}
header strong{display:block;text-align:right;text-wrap:balance}
#brandLogo{display:block;height:30px;max-width:100%;object-fit:contain;object-position:left}
#brandLogo.plate{background:#fff;padding:3px 8px;border-radius:6px;box-sizing:content-box;height:26px;max-width:calc(100% - 16px)}
#brandLogo[hidden],header strong[hidden]{display:none}
#campus{display:block;text-align:right}
.right{display:flex;gap:10px;align-items:center;justify-content:flex-end}
.right>div:first-child{min-width:0}
header nav{display:flex;gap:2px;padding:2px;border-radius:8px;background:#0006}
.seg button{height:28px;padding:0 18px;border:0;border-radius:6px;background:transparent;color:var(--ink);font:inherit;cursor:pointer}
.seg button[aria-pressed=true]{background:#ffffff2e;font-weight:600}
main{flex:1;min-height:0;overflow:auto;padding:16px;display:flex;flex-direction:column;gap:12px}
main>section.page{display:none;flex:1 0 auto;flex-direction:column;gap:12px}
main>section.page.on{display:flex}
h1{margin:0;font-size:17px}
h2{margin:0;font-size:11px;font-weight:600;color:var(--dim)}
.dim{color:var(--dim)}
.box{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 12px;display:flex;flex-direction:column;gap:6px}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.between{justify-content:space-between}
.btn{height:28px;padding:0 12px;border-radius:6px;border:1px solid #ffffff24;background:#ffffff17;color:var(--ink);font:inherit;font-weight:500;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center}
.btn:disabled{opacity:.45;cursor:default}
.pill{height:36px;padding:0 18px;border-radius:18px;border:1px solid transparent;background:var(--btn);color:#fff;font:inherit;font-size:14px;font-weight:600;cursor:pointer}
a.pill{display:inline-flex;align-items:center;text-decoration:none}
.big{font-size:22px;font-weight:600}
#note{display:none;padding:8px 12px;border-radius:8px;border:1px solid var(--red);background:rgba(90,14,32,.55)}
.hero{display:flex;flex-wrap:wrap;gap:28px;align-items:center;padding:8px 6px}
.ring{flex:none;width:150px;height:150px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:#ffffff1f}
.ring>div,.ring>.face-in{width:132px;height:132px;border-radius:50%;background:#0b0715;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:6px}
.ring b{font-size:27px;line-height:1.1}
button.ring{border:0;padding:0;color:var(--ink);font:inherit;cursor:pointer}
.ring .now,.ring .then{display:flex;flex-direction:column;align-items:center;gap:2px}
.ring .then,.ring.stop:hover .now,.ring.stop:focus-visible .now{display:none}
.ring.stop:hover .then,.ring.stop:focus-visible .then{display:flex;gap:8px}
.ring.stop:hover>.face-in,.ring.stop:focus-visible>.face-in{background:#1d1130}
.ring .then i{width:22px;height:22px;border-radius:5px;background:#fff}
.heroText{flex:1 1 260px;display:flex;flex-direction:column;gap:12px}
.aside{flex:none;margin-left:auto;display:flex;flex-direction:column;align-items:flex-end;gap:14px}
.switch{display:flex;align-items:center;gap:9px;cursor:pointer;font-size:13px;color:var(--dim)}
.switch input[type=checkbox]{appearance:none;-webkit-appearance:none;width:36px;height:20px;margin:0;border-radius:10px;background:#ffffff2e;position:relative;cursor:pointer}
.switch input[type=checkbox]::after{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:#fff;transition:left .15s}
.switch input[type=checkbox]:checked{background:var(--btn)}
.switch input[type=checkbox]:checked::after{left:18px}
.switches{display:flex;flex-direction:column;align-items:flex-end;gap:10px;margin-left:auto}
.pill.plain{background:#ffffff17;border-color:#ffffff38}
#onPhones .head{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-bottom:8px;border-bottom:1px solid #ffffff24}
#watchCount b{color:var(--ink);font-variant-numeric:tabular-nums}
/* each language runs on its own, as it does on a phone */
#feeds{flex:1 1 140px;min-height:120px;display:flex}
.feed{flex:1 1 0;min-width:0;display:flex;flex-direction:column}
.feed+.feed{border-left:1px solid #ffffff1f;margin-left:8px;padding-left:8px}
.feed h3{margin:0;padding:2px 0 0 16px;font-size:11px;font-weight:600;color:var(--dim)}
.feed h3 span{font-weight:400;font-variant-numeric:tabular-nums;opacity:.8}
.feed iframe{flex:1;width:100%;border:0;-webkit-mask-image:linear-gradient(transparent,#000 40px);mask-image:linear-gradient(transparent,#000 40px)}
#heard{flex:1 1 120px;min-height:0;display:flex;flex-direction:column;gap:6px}
.slim{background:var(--panel);border-radius:14px;overflow:hidden;border-top:3px solid transparent;border-image:var(--grad) 1}
.slim>div{display:flex;flex-wrap:wrap;gap:18px;align-items:center;padding:14px 18px}
.ring,.dot{transition:box-shadow .12s linear}
.dot{width:10px;height:10px;border-radius:50%;background:#c0489a;display:inline-block}
#soundText{flex:1 1 auto;font-size:15px}
.heroText .pill{align-self:flex-start}
#warnings{color:#f2c14e;font-weight:600}
#captions{flex:1 1 120px;min-height:80px;overflow:auto;display:flex;flex-direction:column}
.line{display:flex;gap:14px;padding:6px 0;border-bottom:1px solid #ffffff12}
.line time{width:62px;flex:none;color:var(--dim);font-variant-numeric:tabular-nums}
.line .en{flex:1 1 0;min-width:0;overflow-wrap:anywhere}
.line .es{flex:1 1 0;min-width:0;overflow-wrap:anywhere}
#langs{display:none;border-bottom:0;padding:0;font-size:11px;font-weight:600;color:var(--dim)}
.edge{border:1.5px solid transparent;border-radius:14px;padding:16px;background:linear-gradient(#140d24,#140d24) padding-box,var(--grad) border-box;display:flex;flex-wrap:wrap;gap:18px;align-items:center}
.art{flex:none;width:200px;max-width:100%;aspect-ratio:16/9;border-radius:8px;background:linear-gradient(110deg,#2c0f63,#5b1fa6 55%,#8e2f8c);object-fit:cover}
.times{display:flex;gap:8px;flex-wrap:wrap;list-style:none;margin:0;padding:0}
.times li{padding:4px 12px;border-radius:14px;border:1px solid #ffffff38;font-size:14px;font-weight:600}
.names{flex:1 0 100%;display:flex;flex-direction:column;gap:8px;padding-top:12px;border-top:1px solid #ffffff1a}
.chip{display:flex;align-items:center;gap:8px;padding:4px 6px 4px 4px;border-radius:999px;border:1px solid #ffffff2e;background:#ffffff0f}
.chip button{background:transparent;border:0;color:var(--ink);font:inherit;cursor:pointer;text-align:left;padding:0}
.chip .x{width:24px;height:24px;border-radius:50%;color:var(--dim);font-size:16px;text-align:center}
.add{height:40px;padding:0 16px;border-radius:999px;border:1px dashed #ffffff59;background:transparent;color:var(--ink);font:inherit;font-weight:600;cursor:pointer}
.face{flex:none;width:30px;height:30px;border-radius:50%;overflow:hidden;background:var(--btn);display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700}
.face img{width:100%;height:100%;object-fit:cover}
.who span{display:block;line-height:1.2}
.who small{display:block;font-size:11px;color:var(--dim)}
.item{display:flex;flex-wrap:wrap;gap:12px;align-items:center;padding:8px 0;border-bottom:1px solid #ffffff14}
.item:last-child{border-bottom:0}
.item .k{width:170px;font-weight:600}
.item .v{flex:1 1 220px;color:var(--dim)}
#wordNew{flex:1 1 220px}
#wordBox.names{gap:0}
#wordHead{display:flex;align-items:center;gap:10px;width:100%;min-height:28px;padding:0;border:0;background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
#wordHead .k{font-size:11px;font-weight:600;color:var(--dim);white-space:nowrap}
#wordHead .sum{flex:1;min-width:0;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#wordHead[aria-expanded=true] .sum{visibility:hidden}
#wordFlag{color:#f2c14e;white-space:nowrap}
#wordHead .chev{font-size:18px;line-height:1;color:var(--dim);transform:rotate(90deg)}
#wordHead[aria-expanded=true] .chev{transform:rotate(-90deg)}
#wordBody{display:flex;flex-direction:column;gap:10px;padding-top:8px}
#wordBody[hidden],#wordRemoved:empty{display:none}
#wordBody .end{display:flex;gap:14px;align-items:center;margin-left:auto}
.wordDate{width:110px;padding:0;border:0;background:none;color:var(--ink);font:inherit;font-weight:700;text-align:left;text-decoration:underline;text-underline-offset:3px;cursor:pointer}
input[type=date],input[type=text],input[type=search],input[type=number],input[type=time],select{height:30px;padding:0 10px;border-radius:7px;border:1px solid #ffffff2e;background:#00000059;color:var(--ink);font:inherit}
input[type=checkbox]{width:16px;height:16px;accent-color:#7b2ff0}
input[type=number]{width:80px}
code{background:#00000059;padding:1px 5px;border-radius:5px;overflow-wrap:anywhere}
.week label{display:flex;gap:4px;align-items:center}
a.btn[aria-disabled=true]{opacity:.45;pointer-events:none}
#veil{position:fixed;inset:0;background:#000a;display:none;align-items:center;justify-content:center;padding:24px 16px;z-index:5}
#dialog{width:440px;max-width:100%;max-height:100%;overflow:auto;border:1.5px solid transparent;border-radius:14px;background:linear-gradient(#140d24,#140d24) padding-box,var(--grad) border-box;padding:16px;display:flex;flex-direction:column;gap:8px}
/* a yes-or-no question: small and quiet */
#dialog.ask{width:340px;padding:18px 20px 16px;gap:6px}
.ask h1{font-size:14px;font-weight:600}
.ask p{margin:0;color:var(--dim);overflow-wrap:anywhere}
.ask .row{justify-content:flex-end;gap:8px;margin-top:12px}
.ask .btn{min-width:78px;justify-content:center}
#finished .btn.go,.reader .btn.go,.ask .btn.go{background:var(--btn);border-color:transparent;color:#fff}
/* the plan picker: one fixed size, so opening a folder does not move the window */
#dialog.picker{width:480px;height:520px;padding:18px 20px 16px;gap:10px}
.picker h1{font-size:15px;font-weight:600}
#addList{flex:1;min-height:0;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:4px}
.node{display:flex;gap:8px;align-items:center;width:100%;min-height:34px;padding:6px 10px;border:0;border-radius:6px;background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
.node:hover:not(:disabled){background:var(--soft)}
.node:disabled{opacity:.5;cursor:default}
.node .name{flex:1;min-width:0;overflow-wrap:anywhere}
.node .chev{width:12px;flex:none;text-align:center;font-size:16px;line-height:1;color:var(--dim);transition:transform .12s}
.node[aria-expanded=true] .chev{transform:rotate(90deg)}
.node .tag{font-size:11px;color:var(--dim)}
.node.plan b{font-weight:500;margin-right:8px}
.node.plan[aria-pressed=true]{background:#ffffff24;box-shadow:inset 0 0 0 1px #ffffff40}
.quiet{display:flex;flex-direction:column;align-items:flex-start;gap:8px;padding:8px 10px;color:var(--dim)}
#dialog.picker #foundList{flex:1;min-height:0;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:4px}
#foundList h2{padding:8px 8px 2px}
.found{display:flex;gap:10px;align-items:center;padding:4px 8px}
.found input[type=checkbox]{flex:none;width:16px;height:16px;accent-color:#7b2ff0}
.found input[type=text]{flex:none;width:160px}
.found span{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#bFoundAdd{background:var(--btn);border-color:transparent;color:#fff}
#bFoundAdd:disabled{opacity:.5}
.picker .said{color:var(--red)}
.picker .said:empty{display:none}
.foot{display:flex;gap:12px;align-items:center;justify-content:space-between}
.foot .textlink{margin:0}
.foot .pill:disabled{opacity:.4;cursor:default}
#schedLine:empty,#logNote:empty{display:none}
/* past services: the numbers, and the log of each one */
#past{display:flex;flex-direction:column;gap:12px}
#past[hidden],#comingBox[hidden]{display:none}
#past .end{display:flex;flex-wrap:wrap;gap:10px;margin-left:auto}
#pick{position:fixed;z-index:6;display:flex;flex-direction:column;min-width:130px;padding:4px;border:1px solid var(--line);border-radius:8px;background:#1d1130;box-shadow:0 8px 24px #000a}
#pick button{padding:7px 10px;border:0;border-radius:6px;background:none;color:var(--ink);font:inherit;text-align:left;cursor:pointer}
#pick button:hover,#pick button:focus-visible{background:#ffffff24;outline:none}
#logNums{overflow-x:auto}
#logNums table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
#logNums th{padding:4px 8px;font-size:11px;font-weight:600;color:var(--dim);text-align:right}
#logNums td{padding:8px;text-align:right;border-top:1px solid #ffffff14}
#logNums th:first-child,#logNums td:first-child{padding-left:0;text-align:left}
#logNums tr.all td{font-weight:700;border-top:1px solid #ffffff40}
.weekHead{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;padding:14px 0 6px;font-size:11px;font-weight:600;color:var(--dim)}
.weekHead:first-child{padding-top:2px}
.svc .at{width:145px}
.svc .what{flex:1 1 200px;min-width:0;overflow-wrap:anywhere}
.svc .seen{width:150px;font-variant-numeric:tabular-nums}
#dialog.reader{width:820px;height:640px;padding:18px 20px 16px;gap:10px}
#readList{flex:1;min-height:0;overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:2px 12px;-webkit-user-select:text;user-select:text}
#readList .line time{width:74px}
/* a service has finished: sits in the corner and waits, over nothing that needs a click */
#finished{position:fixed;right:16px;bottom:16px;z-index:4;width:360px;max-width:calc(100% - 32px);border:1.5px solid transparent;border-radius:14px;background:linear-gradient(#140d24,#140d24) padding-box,var(--grad) border-box;padding:14px 16px;display:flex;flex-direction:column;gap:10px;box-shadow:0 10px 30px #000a}
#finished[hidden],main:has(#sched.on #past:not([hidden]))~#finished{display:none}   /* past services have the same buttons */
#finished .one{display:flex;gap:12px;align-items:center;justify-content:space-between}
#finished .one>span{min-width:0;overflow-wrap:anywhere}
#finished .one .dim{display:block}
#finished .btn{flex:none}
__SETTINGS_CSS__</style>
</head>
<body>
<header>
  <div><img id="brandLogo" alt="" hidden><strong id="brandName" style="text-align:left">SundayBridge</strong></div>
  <nav class="seg" aria-label="Main">
    <button data-tab="dash" aria-pressed="true">Dashboard</button>
    <button data-tab="sched" aria-pressed="false">Schedule</button>
  </nav>
  <div class="right"><div><strong id="church"></strong><span class="dim" id="campus"></span></div>__GEAR__</div>
</header>
<main>
  <div id="note" role="alert"></div>

  <section class="page on" id="dash">
    <div id="heroBox"></div>
    <div id="nextCard"></div>
    <div id="warnings" role="status"></div>
    <div class="box" id="onPhones" style="flex:1 1 160px">
      <div class="head"><h2><span id="onPhonesTitle">On phones now</span><span id="watchCount"> · <b id="phones">0</b> watching</span></h2><button class="btn" id="bClear">Clear screen</button></div>
      <div id="feeds">
        <div class="feed"><h3>English<span id="countEn"></span><span id="lagEn"></span></h3><iframe id="feedEn" title="English, as phones show it"></iframe></div>
        <div class="feed" id="feedEsBox"><h3>Español<span id="countEs"></span><span id="lagEs"></span></h3><iframe id="feedEs" title="Español, as phones show it"></iframe></div>
      </div>
      <div id="heard">
        <div class="line" id="langs" aria-hidden="true"><time></time><span class="en">English</span><span class="es">Español</span></div>
        <div id="captions"></div>
      </div>
    </div>
  </section>

  <section class="page" id="sched">
    <div class="row between"><h1>Schedule</h1><label class="row" style="gap:8px"><input type="checkbox" id="autoOn">Start and stop automatically</label></div>
    <div class="dim" id="schedLine"></div>
    <div id="planCard"></div>
    <div class="row"><button class="pill" id="bAdd" title="Add times from Planning Center or weekly times">Add</button><button class="btn" id="bRefresh">Refresh times</button><span class="dim" id="pcoRead"></span><button class="btn" id="bPast" style="margin-left:auto" aria-expanded="false" aria-controls="past">Past services</button></div>
    <div id="wordHome"><div id="wordBox" class="box">
      <button type="button" id="wordHead" aria-expanded="false" aria-controls="wordBody"><span class="k" id="wordTitle">Words for captions</span><span class="sum" id="wordSum"></span><span id="wordFlag"></span><span class="chev" aria-hidden="true">›</span></button>
      <div id="wordBody" hidden>
        <div class="row" id="wordChips"></div>
        <div class="row" id="wordRemoved"></div>
        <div class="row"><input type="text" id="wordNew" placeholder="Add an author, name or place" aria-label="Words to add"><button class="btn" id="bWordAdd">Add</button></div>
        <div class="row"><button class="pill" id="bWordSend">Send to all campuses</button><span class="dim" id="wordState" role="status"></span><span class="dim" id="wordRoom"></span><span class="end"><button type="button" class="textlink" id="bWordBack" hidden>Back to the next service</button><button class="btn" id="bManuscript" hidden>Read manuscript…</button><button class="btn" id="bGeneral">General vocabulary →</button></span></div>
      </div>
    </div></div>
    <div class="box" id="comingBox"><h2>Coming up · caption times · pick a date to edit its words</h2><div id="coming"></div></div>
    <div id="past" hidden>
      <div class="row"><h1>Past services</h1><span class="end"><select id="logCampus" aria-label="Campus" hidden></select>
        <select id="logDays" aria-label="Period"><option value="28">Last 4 weeks</option><option value="91">Last 3 months</option><option value="0">All</option></select>
        <button class="btn" id="bLogRead" hidden>Read all campuses</button></span></div>
      <div class="dim" id="logNote" role="status"></div>
      <div class="box"><h2>Average viewers</h2><div id="logNums"></div><div class="dim" id="logHow"></div></div>
      <div class="box"><h2>Services</h2><div id="logList"></div></div>
    </div>
  </section>

__SETTINGS__
</main>
<div id="finished" role="status" hidden></div>
<div id="veil"><div id="dialog" role="dialog" aria-modal="true" aria-labelledby="dlgTitle"></div></div>

<script>
(function(){
  var S=null,P=null,level={db:-80,speaking:false},glow=0,lyricsUp=false,musicAt=0,spokeAt=0,lines=[],linesKey='',view='full',heroKey='',cardKey='',failed=0;
  try{view=localStorage.getItem('captionsView')==='slim'?'slim':'full'}catch(e){}
  function $(id){return document.getElementById(id)}
  function h(tag,attrs){
    var e=document.createElement(tag);
    Object.keys(attrs||{}).forEach(function(k){
      if(k==='text')e.textContent=attrs[k];else if(k==='on')e.onclick=attrs[k];else if(k==='class')e.className=attrs[k];else e.setAttribute(k,attrs[k]);
    });
    for(var i=2;i<arguments.length;i++){var c=arguments[i];if(c)e.appendChild(typeof c==='string'?document.createTextNode(c):c)}
    return e;
  }
  function api(path,body){
    var o=body===undefined?{}:{method:'POST',headers:{'X-Requested-With':'operator','Content-Type':'application/json'},body:JSON.stringify(body)};
    return fetch(path,o).then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.error||('HTTP '+r.status));return j})});
  }
  function note(t){$('note').textContent=t||'';$('note').style.display=t?'block':'none'}
  function fail(e){note(e.message);setTimeout(function(){note('')},8000)}
  function act(path){return api(path,{}).then(function(s){S=s;render()}).catch(fail)}
  function setting(k,v){var o={};o[k]=v;return api('/api/settings',o).then(function(s){S=s;render()}).catch(fail)}
  function pco(body){return api('/api/pco',body).then(function(p){P=p;render();load();return true}).catch(function(e){fail(e);return false})}

  // ---- times --------------------------------------------------------------
  function when(iso){return new Date(iso)}
  function clock(d){return d.toLocaleTimeString([], {hour:'numeric',minute:'2-digit'})}
  function day(d){return d.toLocaleDateString([], {weekday:'short',month:'short',day:'numeric'})}
  function left(ms){var m=Math.max(0,Math.ceil(ms/60000));return (m>=60?Math.floor(m/60)+':'+('0'+m%60).slice(-2):m+' min')+' left'}

  // ---- state --------------------------------------------------------------
  // what to show: live, ready, problem, loading or monitoring
  function kind(){
    var e=S.engine;
    if(e.state==='running')return 'live';
    if(e.state==='loading')return 'loading';
    if(e.state==='monitoring')return 'monitoring';
    if(e.error||(S.schedule.on&&S.schedule.window&&!S.schedule.held))return 'problem';
    return 'ready';
  }
  // a plan's title belongs to captions the schedule runs; started by hand they are just Live Captions
  function planTitle(){
    var c=P&&P.card,sc=S.schedule;
    if(c&&kind()!=='ready'&&sc.window&&!sc.by_hand&&!sc.held)return c.title||c.name;
    return 'Live Captions';
  }
  function blend(t){
    var s=[[123,47,240],[192,72,154],[242,160,67]],k=Math.min(Math.floor(t*2),1),f=t*2-k;
    return 'rgb('+s[k].map(function(a,i){return Math.round(a+(s[k+1][i]-a)*f)}).join(',')+')';
  }
  // off: nothing is captioned until it is turned on again
  function liveSwitch(){
    var c=h('input',{type:'checkbox',role:'switch',id:'liveOn'});c.checked=!S.settings.paused;
    c.onchange=function(){setting('paused',!c.checked)};
    return h('label',{class:'switch',title:'Keyboard shortcut: M'},h('span',{text:'Live captions'}),c);
  }
  function switches(k){return h('div',{class:'switches'},k==='live'?liveSwitch():null,lyricsSwitch())}
  // only where AbleSet is set up
  function lyricsSwitch(){
    if(!S.lyrics.on)return null;
    var c=h('input',{type:'checkbox',role:'switch',id:'lyricsOn'});c.checked=S.settings.lyrics_on!==false;
    c.onchange=function(){setting('lyrics_on',c.checked)};
    return h('label',{class:'switch',title:'Off: phones keep showing captions during songs'},h('span',{text:'Live lyrics'}),c);
  }
  function paintWatching(){
    var n=S.engine.viewers||0;
    $('phones').textContent=n;
    // beside each column; left out when an older public relay can't tell the languages apart
    var es=S.engine.viewers_es,two=S.settings.translate!=='off';
    var known=!two||typeof es==='number';
    $('countEn').textContent=known?' · '+(two?Math.max(0,n-es):n)+' watching':'';
    $('countEs').textContent=known&&two?' · '+es+' watching':'';
  }
  // the ring (the dot in the slim view) glows with the sound coming in
  function paintLevel(){
    var on=S&&S.engine.state!=='stopped';
    var v=on?Math.max(0,Math.min(1,(level.db+60)/48)):0;
    glow=v>glow?v:glow*0.75+v*0.25;  // quick to rise, slower to fall
    var e=document.querySelector('.ring')||document.querySelector('.slim .dot');
    if(e&&kind()!=='problem'){
      var size=e.classList.contains('ring')?1:0.4;
      e.style.boxShadow=glow<0.03?'none':'0 0 '+Math.round((8+36*glow)*size)+'px '+Math.round((1+11*glow)*size)+'px rgba(160,72,216,'+(0.2+0.5*glow).toFixed(2)+')';
    }
    var s=$('soundText');
    if(s)s.textContent=on?hearing():'';
  }
  // what the sound is, held for a few seconds so the words don't flicker. Only the switch turns captions off.
  function hearing(){
    var now=Date.now(),running=S.engine.state==='running';
    musicAt=level.music?(musicAt||now):0;
    if(level.speaking)spokeAt=now;
    if(running&&S.settings.paused)return 'Captions off';
    if(running&&lyricsUp)return 'Showing lyrics · captions off';
    var what=musicAt&&now-musicAt>3000?'Hearing music':(now-spokeAt<2000?'Hearing speech':'Hearing silence');
    if(!running)return what+' · captions off';
    return what+(what==='Hearing speech'?'':' · captions still on');
  }

  // only captions started by hand can be stopped
  function canStop(k){return (k==='live'||k==='loading')&&!!S.schedule.by_hand}
  function askStop(){sure('Stop captions?','Phones will stop receiving them.','Stop captions',function(){act('/api/stop')})}
  function mainButton(k){
    // the slim view has no ring, so it keeps a button
    if(canStop(k)&&view==='slim')return h('button',{class:'pill plain',id:'bStop',text:'Stop captions',on:askStop});
    if(k==='ready')return h('button',{class:'pill',id:'bStart',text:'Start now',on:function(){act('/api/start')}});
    if(k==='monitoring')return h('button',{class:'pill',text:'Start captions',on:function(){act('/api/stop').then(function(){act('/api/start')})}});
    if(k==='problem')return h('button',{class:'pill',id:'bRetry',text:'Retry now',on:function(){act('/api/start')}});
    return null;
  }
  function renderHero(){
    var k=kind(),sc=S.schedule,word={live:S.settings.paused?'Off':'Live',ready:'Ready',problem:'',loading:'Starting',monitoring:'Monitor'}[k];
    var small='',sub='',frac=0,now=when(sc.now);
    if(k==='live'&&sc.on&&sc.window){var a=when(sc.window[0]),b=when(sc.window[1]);frac=Math.max(0,Math.min(1,(now-a)/(b-a)));small=left(b-now)}
    if(k==='ready'){
      if(sc.on&&sc.next){var n=when(sc.next[0]);small=n.toLocaleDateString([], {weekday:'short'})+' '+clock(n);sub='Captions start on their own '+day(n)+' at '+clock(n)+'.'}
      else sub=sc.on?(sc.held?'Stopped by hand.':'No times scheduled yet.'):'The schedule is off.';
    }
    if(k==='loading')sub='Loading the models…';
    if(k==='problem')sub=S.engine.error||'Captions should be running but are not. They will be tried again shortly.';
    if(k==='live')sub=S.engine.warning||'';
    var key=[view,k,word,small,sub,Math.round(frac*100),planTitle(),!!S.settings.paused,S.lyrics.on,S.settings.lyrics_on,!!S.schedule.by_hand].join('|');
    if(key===heroKey){paintWatching();return}
    heroKey=key;
    var box=$('heroBox');box.textContent='';
    var hero;
    if(view==='slim'){
      var d=h('span',{class:'dot'});if(k==='problem'){d.style.cssText='background:var(--red);width:16px;height:16px';d.setAttribute('role','img');d.setAttribute('aria-label','Problem')}
      hero=h('section',{class:'slim'},h('div',{},h('span',{class:'row',style:'gap:10px'},d,h('h1',{style:'font-size:22px',text:word,id:'word'})),
        h('strong',{text:planTitle()}),h('span',{class:'dim',text:k==='ready'?small:(k==='live'?small:sub)}),h('span',{class:'dim',id:'soundText'}),mainButton(k),switches(k)));
    }else{
      var ring;
      if(canStop(k))ring=h('button',{type:'button',class:'ring stop',id:'bStop','aria-label':'Stop captions',on:askStop},h('span',{class:'face-in'},
        h('span',{class:'now'},h('b',{text:word,id:'word'}),h('span',{class:'dim',text:'Hover to stop'})),
        h('span',{class:'then'},h('i',{'aria-hidden':'true'}),h('b',{text:'Stop'}))));
      else ring=h('div',{class:'ring'},h('div',{},h('b',{text:word,id:'word'}),h('span',{class:'dim',text:small})));
      var pct=Math.round(frac*100);
      if(k==='live')ring.style.background=pct?'conic-gradient(#7b2ff0,#c0489a '+(pct/2)+'%,#f2a043 '+pct+'%,#ffffff1f '+pct+'%)':'conic-gradient(#7b2ff0,#c0489a,#f2a043,#7b2ff0)';
      if(k==='ready'||k==='loading'||k==='monitoring')ring.style.background='conic-gradient(#7b2ff0,#4a1a99,#7b2ff0)';
      if(k==='problem'){ring.style.background='conic-gradient(#e5484d,#8a1f3d,#e5484d)';ring.setAttribute('role','img');ring.setAttribute('aria-label','Problem')}
      var text=h('div',{class:'heroText'},h('h1',{style:'font-size:22px',text:planTitle()}),
        sub?h('div',{style:'font-size:14px',text:sub}):null,
        h('div',{id:'soundText'}),
        mainButton(k));
      hero=h('section',{class:'hero'},ring,text,h('div',{class:'aside'},switches(k)));
    }
    box.appendChild(k==='problem'?h('div',{role:'alert'},hero):hero);
    paintWatching();paintLevel();
  }

  // ---- the plan card, with names ---------------------------------------------
  function art(url,width){
    var a;
    if(url){a=h('img',{class:'art',alt:'Series artwork',src:url,referrerpolicy:'no-referrer'});a.onerror=function(){a.removeAttribute('src');a.alt=''}}
    else a=h('div',{class:'art','aria-hidden':'true'});
    a.style.width=width+'px';return a;
  }
  function face(p){
    var f=h('span',{class:'face'}),initials=p.name.split(' ').map(function(w){return w.charAt(0)}).slice(0,2).join('').toUpperCase();
    if(p.photo){var img=h('img',{alt:'',src:p.photo,referrerpolicy:'no-referrer'});img.onerror=function(){f.textContent=initials};f.appendChild(img)}
    else f.textContent=initials;
    return f;
  }
  function who(p,detail){return h('span',{class:'who'},h('span',{text:p.name}),h('small',{text:detail||p.position}))}
  function planBox(label,c,live,width){
    var times=h('ul',{class:'times','aria-label':'Service times'});c.times.forEach(function(t){times.appendChild(h('li',{text:t}))});
    return h('section',{class:'edge','aria-label':label},art(c.art,width),
      h('div',{style:'flex:1 1 220px'},h('div',{class:'dim row',style:'gap:8px'},live?h('span',{class:'dot'}):null,label),
        h('div',{class:'big',text:c.title||c.name}),h('div',{class:'dim',text:c.series})),times);
  }
  function timeLabels(n,keys){return n.times.filter(function(t){return keys.indexOf(t.key)>=0}).map(function(t){return t.label})}
  function namesRow(n){
    var list=h('div',{class:'row',style:'gap:8px'});
    n.chosen.forEach(function(p){
      var detail=p.position;
      if(n.times.length>1)detail+=' · '+(p.times.length===n.times.length?'all services':timeLabels(n,p.times).join(', '));
      var b=h('button',{type:'button','aria-label':'Choose services for '+p.name},who(p,detail));
      b.onclick=function(){if(n.times.length>1)askServices(n,p)};
      list.appendChild(h('span',{class:'chip'},face(p),b,h('button',{class:'x',text:'×','aria-label':'Remove '+p.name,on:function(){pco({action:'name_remove',plan:n.plan,id:p.id})}})));
    });
    if(n.times.some(function(t){return t.count<n.max}))list.appendChild(h('button',{class:'add',id:'bAddPerson',text:'+ Add person',on:function(){addPerson()}}));
    var count=n.times.map(function(t){return (n.times.length>1?t.label+': ':'')+t.count+' of '+n.max}).join(' · ');
    return h('div',{class:'names'},h('h2',{text:'Names for captions · '+count}),list,n.error?h('div',{class:'dim',text:n.error}):null);
  }
  function renderCards(){
    var c=P&&P.card,k=kind(),live=!!(S.schedule.window&&k==='live');
    var key=JSON.stringify([c,P&&P.names,live,k]);
    if(key===cardKey)return;
    cardKey=key;
    var next=$('nextCard');next.textContent='';
    if(c&&k==='ready')next.appendChild(planBox('Next service · '+c.date,c,false,300));
    var plan=$('planCard'),words=$('wordBox'),held=words.contains(document.activeElement)?document.activeElement:null;
    $('wordHome').appendChild(words);words.className='box';plan.textContent='';
    if(c){
      var box=planBox((live?'Live now · ':'Next · ')+c.date,c,live,200);
      if(P.names)box.appendChild(namesRow(P.names));
      plan.appendChild(box);
      words.className='names';box.appendChild(words);  // the words belong to this service
    }
    if(held)held.focus();
  }

  // ---- words for one weekend or day ---------------------------------------
  var W=null,wordDay='',wordKey='',sentNote='';
  function words(action,more){
    var body={action:action,date:wordDay};for(var k in more||{})body[k]=more[k];
    return api('/api/words',body).then(function(w){
      if(body.date!==wordDay)return true;  // another date was picked meanwhile
      W=w;renderWords();return true;
    }).catch(function(e){if(action!=='get')fail(e);return false});
  }
  function renderWords(){
    var key=JSON.stringify(W);
    if(key===wordKey)return;
    wordKey=key;
    var weekend=W.label.indexOf('Weekend')===0;
    $('wordTitle').textContent=(wordDay?'Words for '+W.label:weekend?'Weekend words':'Words for '+W.label)+' · '+W.words.length;
    $('wordSum').textContent=W.words.map(function(w){return w.text}).join(', ')||'Authors, names and places';
    $('bWordBack').hidden=!wordDay;
    $('bManuscript').hidden=!W.can_read;
    var box=$('wordChips');box.textContent='';
    W.words.forEach(function(w){
      box.appendChild(h('span',{class:'chip',style:'padding-left:12px'},h('span',{text:w.text+(w.here&&W.can_send===false?' · added here':'')}),
        h('button',{type:'button',class:'x',text:'×','aria-label':'Remove '+w.text,on:function(){words('remove',{text:w.text})}})));
    });
    if(!W.words.length)box.appendChild(h('span',{class:'dim',text:'No words for this date yet.'}));
    var gone=$('wordRemoved');gone.textContent='';
    if(W.removed.length){
      gone.appendChild(h('span',{class:'dim',text:'Removed on this Mac:'}));
      W.removed.forEach(function(w){gone.appendChild(h('button',{type:'button',class:'textlink',text:'Restore '+w,on:function(){words('add',{text:w})}}))});
    }
    $('wordRoom').textContent=W.room<0?'Too long: the start of your general vocabulary will be cut off. Remove some words here or there.'
      :'Room for about '+Math.floor(W.room/4)+' more names.';
    $('bWordSend').style.display=W.can_send?'':'none';
    $('wordState').textContent=W.message||sentNote;
    $('wordFlag').textContent=W.message?'Not updating':W.can_send&&W.unsent?'Not sent yet':'';
  }
  function addWords(){
    var t=$('wordNew').value;if(!t.trim())return;
    words('add',{text:t}).then(function(ok){if(ok&&$('wordNew').value===t)$('wordNew').value=''});
  }
  $('bWordAdd').onclick=addWords;
  $('wordNew').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();addWords()}});
  function openWords(open){$('wordHead').setAttribute('aria-expanded',open);$('wordBody').hidden=!open}
  function pickDate(date){wordDay=date;sentNote='';wordKey='';$('wordNew').value='';words('get')}
  $('wordHead').onclick=function(){openWords($('wordBody').hidden)};
  $('bWordBack').onclick=function(){pickDate('')};
  // the manuscript is only read for suggestions: nothing is added until it is ticked
  $('bManuscript').onclick=function(){
    var b=this,day=W.date;
    b.disabled=true;$('wordState').textContent='Choose the file, then wait a few seconds…';
    api('/api/words',{action:'manuscript',date:day}).then(function(r){
      if(r.found)showFound(r);
    }).catch(fail).then(function(){b.disabled=false;wordKey='';words('get')});
  };
  function showFound(r){
    var d=open('Words from the manuscript'),rows=[];d.className='picker';
    d.appendChild(h('div',{class:'dim',text:r.found.file+' · for '+r.label+'. Tick what to add, and fix any spelling.'}));
    var list=h('div',{id:'foundList'});
    var go=h('button',{class:'btn go',id:'bFoundAdd',on:function(){
      var picked=rows.filter(function(x){return x.tick.checked&&x.text.value.trim()}).map(function(x){return x.text.value.replace(/[,;]/g,' ').trim()});
      go.disabled=true;
      api('/api/words',{action:'add',date:r.date,text:picked.join(', ')}).then(function(){close();wordKey='';words('get')})
        .catch(function(e){go.disabled=false;said.textContent=e.message});
    }});
    function count(){
      var n=rows.filter(function(x){return x.tick.checked}).length;
      go.textContent=n?'Add '+n+' word'+(n===1?'':'s'):'Add';go.disabled=!n;
    }
    [['Names',r.found.names],['Unusual words',r.found.words]].forEach(function(g){
      if(!g[1].length)return;
      list.appendChild(h('h2',{text:g[0]}));
      g[1].forEach(function(w){
        var tick=h('input',{type:'checkbox','aria-label':'Choose '+w.text}),text=h('input',{type:'text',value:w.text,'aria-label':'Spelling of '+w.text});
        tick.addEventListener('change',count);rows.push({tick:tick,text:text});
        list.appendChild(h('div',{class:'found'},tick,text,h('span',{class:'dim',text:w.context,title:w.context})));
      });
    });
    if(!rows.length)list.appendChild(h('div',{class:'quiet',text:'Nothing new found in this file.'}));
    var said=h('div',{class:'said',role:'alert'});
    d.appendChild(list);d.appendChild(said);
    d.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},h('button',{class:'btn',text:'Cancel',on:close}),go));
    count();
  }
  $('bGeneral').onclick=function(){
    go('advanced');
    var t=document.querySelector('[data-k="prompt"]');t.scrollIntoView({block:'center'});t.focus();
  };
  $('bWordSend').onclick=function(){
    if(!W)return;
    var b=this,day=W.date;
    var list=W.words.map(function(w){return w.text}).join(', ');
    sure('Send words to all campuses?',(list?'Sends only these words for '+W.label+': '+list+'.':'Sends an empty list for '+W.label+', which clears the shared words for that date.')+
      ' No settings are sent. A campus keeps its own additions and removals.','Send',function(){
        b.disabled=true;$('wordState').textContent='Sending…';
        wordDay=day;
        words('send').then(function(ok){
          b.disabled=false;sentNote=ok?'Sent. Campuses pick it up within 5 minutes.':'';wordKey='';words('get');
        });
      });
  };

  // ---- dialogs ------------------------------------------------------------
  function close(){$('veil').style.display='none';$('dialog').textContent=''}
  function open(title){
    var d=$('dialog');d.textContent='';d.className='';
    d.appendChild(h('div',{class:'row between',style:'flex-wrap:nowrap;align-items:flex-start'},h('h1',{id:'dlgTitle',text:title}),h('button',{class:'btn',text:'Close',on:close})));
    $('veil').style.display='flex';return d;
  }
  // yes-or-no questions are drawn by the page. The Mac window's own confirm box ended the app, so
  // the browser's own confirm box must not be used here.
  function sure(title,detail,yes,run){
    var d=open(title);d.textContent='';d.className='ask';
    var no=h('button',{class:'btn',id:'sureNo',text:'Cancel',on:close});
    d.appendChild(h('h1',{id:'dlgTitle',text:title}));
    d.appendChild(h('p',{text:detail}));
    d.appendChild(h('div',{class:'row'},no,h('button',{class:'btn go',id:'sureYes',text:yes,on:function(){close();run()}})));
    no.focus();
  }
  $('veil').onclick=function(e){if(e.target===$('veil'))close()};
  document.addEventListener('keydown',function(e){
    if(e.key==='Escape')close();
    if((e.key==='m'||e.key==='M')&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)&&$('dash').className==='page on'&&S&&kind()==='live')$('liveOn').click();
  });
  // "which services?" with every service ticked for a new person
  function askServices(n,row){
    var d=open('Which services is '+row.name+' on?');
    var mine=n.chosen.filter(function(p){return p.id===row.id})[0],now=mine?mine.times:[],boxes=[];
    n.times.forEach(function(t){
      var c=h('input',{type:'checkbox',value:t.key});
      c.checked=now.length?now.indexOf(t.key)>=0:t.count<n.max;
      c.disabled=now.indexOf(t.key)<0&&t.count>=n.max;
      d.appendChild(h('label',{class:'row',style:'gap:8px'},c,t.label+(c.disabled?' (full)':'')));boxes.push(c);
    });
    d.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},h('button',{class:'pill',id:'bSaveServices',text:'Save',on:function(){
      saveName(n,row,boxes.filter(function(c){return c.checked}).map(function(c){return c.value}));
    }})));
  }
  function saveName(n,row,times){close();pco({action:'name_set',plan:n.plan,id:row.id,team:row.team,position:row.position,times:times})}
  function addPerson(){
    var n=P&&P.names;if(!n)return;
    var d=open('Add person'),search=h('input',{type:'search',placeholder:'Search','aria-label':'Search scheduled people'}),list=h('div');
    d.appendChild(h('div',{class:'dim',text:'Scheduled for '+n.title}));d.appendChild(search);d.appendChild(list);
    function fill(){
      list.textContent='';
      var want=search.value.trim().toLowerCase(),teams={},order=[];
      n.scheduled.forEach(function(p){
        if(want&&(p.name+' '+p.position+' '+p.team_name).toLowerCase().indexOf(want)<0)return;
        var t=p.team_name||'Other';if(!teams[t]){teams[t]=[];order.push(t)}teams[t].push(p);
      });
      if(!order.length)list.appendChild(h('div',{class:'dim',text:n.scheduled.length?'No match.':'Nobody is scheduled on this plan yet.'}));
      order.forEach(function(t){
        list.appendChild(h('h2',{text:t,style:'margin-top:10px'}));
        teams[t].forEach(function(p){
          var mine=n.chosen.filter(function(c){return c.id===p.id})[0],on=mine?mine.times.length:0,all=on===n.times.length;
          var b=h('button',{class:'btn',text:all?'Added':(on?'Add to more':'Add'),'aria-label':(on?'Change ':'Add ')+p.name,on:function(){
            if(n.times.length>1)askServices(n,p);else saveName(n,p,[n.times[0].key]);
          }});
          b.disabled=all||n.times.every(function(t){return t.count>=n.max});
          list.appendChild(h('div',{class:'item'},face(p),h('span',{style:'flex:1'},who(p)),b));
        });
      });
      if(n.positions.length&&!want){
        list.appendChild(h('h2',{text:'Positions filled in automatically',style:'margin-top:10px'}));
        n.positions.forEach(function(x){
          list.appendChild(h('div',{class:'item'},h('span',{style:'flex:1',text:(x.team_name?x.team_name+': ':'')+x.position}),
            h('button',{class:'btn',text:'Forget',on:function(){close();pco({action:'name_forget',type:n.type,team:x.team,position:x.position})}})));
        });
      }
    }
    search.oninput=fill;fill();search.focus();
  }

  // ---- schedule and settings ------------------------------------------------
  function renderSchedule(){
    var sc=S.schedule;
    $('autoOn').checked=sc.on;
    // the next time is already in the card and the list below; only other news is said up here
    $('schedLine').textContent=/^Next: /.test(S.schedule_status)?'':S.schedule_status;
    $('pcoRead').textContent=P&&P.signed_in?(P.error||(P.synced?'Times read '+P.synced:'')):'';
    $('bRefresh').disabled=!(P&&P.signed_in);
    var rows=[],now=when(sc.now),skipped={};
    var shown=P&&P.card&&sc.window?P.card.ids:[];  // the live plan is in the card above
    (P?P.events:[]).forEach(function(e){
      if(shown.indexOf(e.id)>=0)return;
      rows.push({a:when(e.start),b:when(e.end),name:e.title||e.name,from:'Planning Center',id:e.id,skipped:e.skipped});
    });
    sc.weekly.forEach(function(w){rows.push({a:when(w[0]),b:when(w[1]),name:'Weekly time',from:'Weekly'})});
    rows.sort(function(x,y){return x.a-y.a});
    var box=$('coming');box.textContent='';
    rows.filter(function(r){return r.b>now}).slice(0,12).forEach(function(r){
      var item=h('div',{class:'item'},h('button',{type:'button',class:'wordDate',text:day(r.a),title:'Edit the caption words for this date',on:function(){
          pickDate(r.a.getFullYear()+'-'+('0'+(r.a.getMonth()+1)).slice(-2)+'-'+('0'+r.a.getDate()).slice(-2));
          openWords(true);document.querySelector('main').scrollTop=0;
        }}),h('span',{style:'width:150px',text:clock(r.a)+' – '+clock(r.b)}),
        h('span',{style:'flex:1 1 180px'},r.name,h('span',{class:'dim',text:' · '+r.from+(r.skipped?' · skipped':'')})),
        r.id?h('button',{class:'btn',text:r.skipped?'Restore':'Skip',on:function(){pco({action:r.skipped?'unskip':'skip',id:r.id})}}):null);
      if(r.skipped)item.style.opacity=.55;
      box.appendChild(item);
    });
    if(!box.children.length)box.appendChild(h('div',{class:'dim',text:'Nothing scheduled.'}));
  }
  function link(){return S.public_url||(S.viewer_url?S.viewer_url+'/':'')}
  function renderRest(){
    var e=S.engine,relay=S.relay_status;
    $('church').textContent=S.settings.church_name||'';
    var mine=!!S.settings.logo_type,logo=$('brandLogo'),src='/logo?v='+S.settings.logo_ver;
    if(mine&&logo.getAttribute('src')!==src)logo.src=src;
    logo.alt=S.settings.church_name||'Logo';logo.className=S.settings.logo_plate?'plate':'';
    logo.hidden=!mine;$('brandName').hidden=mine;
    $('campus').textContent=S.settings.campus_name||'';
    var bad=[];
    if(S.mic_problem)bad.push(S.mic_problem);
    if(S.update&&S.update.available)bad.push('Version '+S.update.available+' is available under Settings, About.');
    else if(S.update&&S.update.error&&S.update.error.indexOf("didn't install")>0)bad.push(S.update.error);
    if(!S.settings.publish)bad.push('Captions are not being sent to phones. Turn on Publish to viewers under Settings, Public link and relay.');
    if(S.public_url&&relay.indexOf('not connected')===0)bad.push('The public link is offline.');
    if(P&&P.error)bad.push('Planning Center: '+P.error);
    else if(P&&!P.signed_in&&P.links.length)bad.push('Planning Center is signed out.');
    $('warnings').textContent=bad.join(' ');
    renderPlanning();renderWeekly();renderSettings();
    renderLyrics();
    var shown=!!S.settings.publish;
    renderLines();
    $('onPhonesTitle').textContent=shown?'On phones now':'Not sent to phones · captions heard';
    $('watchCount').style.display=shown?'':'none';
    renderFeeds(shown);
    $('onPhones').style.display=(kind()==='ready')?'none':'flex';
    $('vFull').setAttribute('aria-pressed',view==='full');$('vSlim').setAttribute('aria-pressed',view==='slim');
  }
  // the track names stay listed before AbleSet answers, so it is clear what will be listened to
  // only tracks AbleSet has sent can be picked; the saved choice stays listed when it is not among them
  function trackList(id,names,saved,using){
    var sel=$(id),here=names.filter(function(t){return sameTrack(t,saved)})[0];
    var value=saved&&here?(names.indexOf(saved)>=0?saved:here):saved;
    var key=JSON.stringify([names,saved,using]);
    // a list in use is left alone, unless it has no tracks yet (tabbing on from the address lands here)
    if(sel.getAttribute('data-for')===key||(document.activeElement===sel&&sel.options.length>2))return;
    sel.setAttribute('data-for',key);sel.textContent='';
    sel.appendChild(h('option',{value:'',text:'Automatic'+(!saved&&using?' ('+using+')':'')}));
    names.forEach(function(t){sel.appendChild(h('option',{value:t,text:t}))});
    if(saved&&!here)sel.appendChild(h('option',{value:saved,text:saved+(names.length?' (not found)':'')}));
    sel.value=value;
  }
  $('lyricsTrack').onchange=function(){setting('lyrics_track',this.value)};
  $('lyricsEs').onchange=function(){setting('lyrics_track_es',this.value)};
  function sameTrack(a,b){
    function plain(t){return t.toLowerCase().replace(/\+lyrics/g,'').replace(/\s+/g,' ').trim()}
    return plain(a)===plain(b);
  }
  function renderLyrics(){
    var ly=S.lyrics,tracks=ly.connected?ly.tracks:[],found=tracks.length;
    var en=S.settings.lyrics_track||'',es=S.settings.lyrics_track_es||'';
    $('lyricsNote').textContent=ly.note;
    trackList('lyricsTrack',tracks,en,found?ly.track:'');
    trackList('lyricsEs',tracks,es,found?ly.track_es:'');
    $('lyricsTrack').disabled=$('lyricsEs').disabled=!found&&!en&&!es;
    var wait=!ly.on?'Enter the AbleSet address to see its tracks.':ly.connected?'Waiting for AbleSet to send its tracks.':'Connect to AbleSet to see its tracks.';
    function missing(want){return want&&!tracks.some(function(t){return sameTrack(want,t)})}
    function warning(want){return 'Warning: AbleSet has no track called “'+want+'”. Pick another or choose Automatic.'}
    $('lyricsEnNote').textContent=!found?wait:missing(en)?warning(en):ly.track?'Listening to: '+ly.track:'No track picked.';
    $('lyricsEsNote').textContent=!found?wait:missing(es)?warning(es):(ly.track_es?'Listening to: '+ly.track_es+'. ':'')+ly.note_es;
    $('lyricsEnNote').style.color=found&&missing(en)?'var(--red)':'';
    $('lyricsEsNote').style.color=found&&missing(es)?'var(--red)':'';
  }
  function render(){if(!S)return;renderRest();renderHero();renderCards();renderSchedule();renderFinished()}

  // ---- services: captions and viewers -----------------------------------------
  var L=null,logKey='',logAsk=0;
  function num(n){return n===null||n===undefined?'–':String(Math.round(n))}
  function people(n){return num(n)+(num(n)==='1'?' viewer':' viewers')}
  function services(action){
    var mine=++logAsk;
    return api('/api/services',{action:action,days:+$('logDays').value}).then(function(r){
      if(mine===logAsk){L=r;renderLog()}
    });
  }
  // past services take the place of what is coming up, and the same button goes back
  function showPast(on){
    $('past').hidden=!on;$('comingBox').hidden=$('wordHome').hidden=on;
    $('bPast').textContent=on?'Upcoming schedule':'Past services';$('bPast').setAttribute('aria-expanded',on);
    if(!on)return;
    openLog().then(function(){$('bPast').parentNode.scrollIntoView({block:'start'})});
  }
  $('bPast').onclick=function(){showPast($('past').hidden)};
  // what this Mac has shows at once; the other campuses are read from the server after it
  function openLog(){
    return services('list').then(function(){if(L.can_all)readAll()}).catch(fail);
  }
  function readAll(){
    $('bLogRead').disabled=true;$('logNote').textContent='Reading every campus from the server…';
    services('refresh').catch(fail).then(function(){$('bLogRead').disabled=false;noteLog()});
  }
  function noteLog(){
    if(!L)return;
    $('logNote').textContent=L.problem||(L.can_all?(L.read?'All campuses read '+day(when(L.read))+' at '+clock(when(L.read))+'.':''):
      'Shows this Mac’s services. A Mac set up for the server (Settings, Campuses) shows every campus.');
  }
  function weekLabel(iso){
    var p=iso.split('-'),a=new Date(+p[0],p[1]-1,+p[2]),b=new Date(+p[0],p[1]-1,+p[2]+6),o={month:'short',day:'numeric'};
    return 'Week of '+a.toLocaleDateString([],o)+' – '+b.toLocaleDateString([],o);
  }
  function renderLog(){
    noteLog();$('bLogRead').hidden=!L.can_all;
    var sel=$('logCampus'),want=sel.value;
    var key=JSON.stringify([L,want]);
    if(key===logKey)return;
    logKey=key;
    sel.textContent='';sel.appendChild(h('option',{value:'*',text:'All campuses'}));
    L.campuses.forEach(function(c){sel.appendChild(h('option',{value:c.key,text:c.name}))});
    sel.hidden=L.campuses.length<2;
    sel.value=want&&L.campuses.some(function(c){return c.key===want})?want:'*';
    var body=h('tbody'),many=L.campuses.length>1;
    function row(name,a,cls){
      body.appendChild(h('tr',{class:cls||''},h('td',{text:name}),h('td',{text:num(a.avg)}),h('td',{text:num(a.en)}),h('td',{text:num(a.es)}),
        h('td',{text:num(a.peak)}),h('td',{text:String(a.services)}),h('td',{text:num(a.week)})));
    }
    L.campuses.forEach(function(c){row(c.name,c)});
    if(many)row('Combined',L.combined,'all');
    var head=h('tr');['Campus','Per service','English','Español','Most at once','Services','Per week'].forEach(function(t){head.appendChild(h('th',{text:t,scope:'col'}))});
    var nums=$('logNums');nums.textContent='';
    if(L.campuses.length)nums.appendChild(h('table',{},h('thead',{},head),body));
    else nums.appendChild(h('div',{class:'dim',text:'No services logged yet. Counting starts with the next one.'}));
    $('logHow').textContent=!L.campuses.length?'':'Per week adds up the average of every service from Monday to Sunday'+(many?'; Combined adds up all campuses':'')+
      '. Someone at two services counts twice. A week counts once it is over. Captions started by hand are listed below but not averaged.';
    var box=$('logList'),week='';box.textContent='';
    L.services.forEach(function(r){
      if(sel.value!=='*'&&r.campus!==sel.value)return;
      if(r.week!==week){
        week=r.week;var w=L.weeks[week];
        box.appendChild(h('div',{class:'weekHead'},h('span',{text:weekLabel(week)}),
          w&&sel.value==='*'?h('span',{text:'Combined '+num(w.total)+' viewers · '+w.services+(w.services===1?' service':' services')+(many?' · '+w.campuses.join(', '):'')}):null));
      }
      var t=when(r.start),info=[many?r.name:'',r.live?'live now':r.earlier?'before services were logged':r.scheduled?'':'started by hand'].filter(Boolean).join(' · ');
      box.appendChild(h('div',{class:'item svc'},h('span',{class:'at',text:day(t)+', '+clock(t)}),
        h('span',{class:'what'},r.title,info?h('span',{class:'dim',text:' · '+info}):null),
        h('span',{class:'seen dim',text:r.live?'':r.avg===null?'Viewers not counted':people(r.avg)+' · '+num(r.peak)+' at most'}),
        h('button',{class:'btn',text:'View','aria-label':'View captions of '+r.title+', '+day(t)+' '+clock(t),on:function(){readService(r)}}),
        h('button',{class:'btn',text:'Download ▾','aria-label':'Download captions of '+r.title+', '+day(t)+' '+clock(t),on:function(){download(r,this)}})));
    });
    if(!box.children.length)box.appendChild(h('div',{class:'dim',text:'Nothing in this period.'}));
  }
  // Download opens a small menu: which language. It is drawn over everything, so no box cuts it off.
  function unpick(){var m=$('pick');if(m)m.remove()}
  function download(r,button){
    var again=$('pick')&&$('pick').from===button;
    unpick();if(again)return;
    var m=h('div',{id:'pick',role:'menu','aria-label':'Download'});m.from=button;
    [['en','English'],['es','Español'],['both','Both']].forEach(function(x){
      m.appendChild(h('button',{type:'button',role:'menuitem',text:x[1],lang:x[0]==='es'?'es':'en',on:function(){unpick();saveLog(r,x[0],button)}}));
    });
    document.body.appendChild(m);
    var b=button.getBoundingClientRect();m.at=b.top;
    var w=m.offsetWidth,t=m.offsetHeight;
    m.style.left=Math.max(8,b.right-w)+'px';
    m.style.top=(b.bottom+4+t>innerHeight-8?b.top-4-t:b.bottom+4)+'px';
    m.firstChild.focus({preventScroll:true});
  }
  document.addEventListener('click',function(e){var m=$('pick');if(m&&!m.contains(e.target)&&!m.from.contains(e.target))unpick()},true);
  document.addEventListener('scroll',function(){var m=$('pick');if(m&&Math.abs(m.from.getBoundingClientRect().top-m.at)>4)unpick()},true);
  window.addEventListener('resize',unpick);
  document.addEventListener('keydown',function(e){
    var m=$('pick');if(!m)return;
    if(e.key==='Escape'){e.stopPropagation();unpick();m.from.focus()}
    if(e.key==='Tab')unpick();
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){
      e.preventDefault();
      var all=Array.prototype.slice.call(m.children),i=all.indexOf(document.activeElement);
      all[(i+(e.key==='ArrowDown'?1:all.length-1))%all.length].focus();
    }
  },true);
  function saveLog(r,lang,button){
    button.disabled=true;
    return api('/api/services',{action:'save',lang:lang,campus:r.campus||'',id:r.id}).then(function(f){
      if(f.text!==undefined){  // in a browser
        var a=h('a',{href:URL.createObjectURL(new Blob([f.text],{type:'text/plain'})),download:f.name});
        document.body.appendChild(a);a.click();a.remove();
      }
      if(f.saved||f.text!==undefined)load();
    }).catch(fail).then(function(){button.disabled=false});
  }
  function readService(r){
    var d=open(r.title),t=when(r.start);d.className='reader';
    d.appendChild(h('div',{class:'dim',text:[r.name,day(t)+', '+clock(t),r.avg===null?'':num(r.avg)+' viewers on average ('+num(r.en)+' English, '+num(r.es)+' Español), '+num(r.peak)+' at most'].filter(Boolean).join(' · ')}));
    var list=h('div',{id:'readList'},h('div',{class:'quiet',text:'Reading…'}));d.appendChild(list);
    d.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},h('button',{class:'btn go',text:'Download ▾',on:function(){download(r,this)}})));
    api('/api/services',{action:'captions',campus:r.campus||'',id:r.id}).then(function(c){
      list.textContent='';
      var two=c.lines.some(function(l){return l.es});
      if(two)list.appendChild(h('div',{class:'line dim'},h('time',{text:''}),h('span',{class:'en',text:'English'}),h('span',{class:'es',text:'Español'})));
      c.lines.forEach(function(l){
        list.appendChild(h('div',{class:'line'},h('time',{text:l.t?new Date(l.t*1000).toLocaleTimeString([], {hour:'numeric',minute:'2-digit'}):''}),
          h('span',{class:'en',text:l.en}),two?h('span',{class:'es',lang:'es',text:l.es}):null));
      });
      if(!c.lines.length)list.appendChild(h('div',{class:'quiet',text:c.too_long?'Too long to send to the server. The captions are on that campus’s Mac.':'No captions were logged.'}));
    }).catch(function(e){list.textContent='';list.appendChild(h('div',{class:'quiet',text:e.message}))});
  }
  $('logDays').onchange=function(){services('list').catch(fail)};
  $('logCampus').onchange=function(){if(L)renderLog()};
  $('bLogRead').onclick=readAll;
  // offered when captions end. Out of the way while the next service is live; back after it.
  var finishedKey='';
  function renderFinished(){
    var list=S.finished||[],box=$('finished'),show=list.length&&(kind()==='ready'||kind()==='problem');
    box.hidden=!show;
    var key=JSON.stringify(list);
    if(!show||key===finishedKey)return;
    finishedKey=key;box.textContent='';
    box.appendChild(h('div',{class:'row between',style:'flex-wrap:nowrap'},h('strong',{text:list.length===1?'Service finished':list.length+' services finished'}),
      h('button',{class:'btn',id:'bFinishedClose',text:'Not now',title:'The logs stay under Schedule, Past services',on:function(){
        box.hidden=true;api('/api/services',{action:'put_away',ids:list.map(function(s){return s.id})}).then(load).catch(fail);
      }})));
    list.forEach(function(s){
      var t=when(s.start);
      box.appendChild(h('div',{class:'one'},h('span',{},s.title,h('span',{class:'dim',text:day(t)+', '+clock(t)+(s.avg===null?'':' · '+num(s.avg)+' viewers on average')})),
        h('button',{class:'btn go',text:'Download ▾','aria-label':'Download log of '+s.title,on:function(){download(s,this)}})));
    });
  }
  // what phones show comes from the phone page itself; what is only heard is listed here instead
  function renderFeeds(shown){
    var two=S.settings.translate!=='off';
    $('feeds').style.display=shown?'':'none';$('heard').style.display=shown?'none':'';
    $('feedEsBox').style.display=two?'':'none';
    if(!shown||kind()==='ready')return;
    if(!$('feedEn').getAttribute('src'))$('feedEn').src='phone?embed=en';
    if(two&&!$('feedEs').getAttribute('src'))$('feedEs').src='phone?embed=es';
  }
  // latency: from a line's last words being heard to it being posted, over the last few lines
  var delays={en:[],es:[]};
  function addDelay(k,v){
    if(typeof v!=='number')return;
    delays[k].push(v);while(delays[k].length>5)delays[k].shift();
    showDelays();
  }
  function showDelays(){
    ['en','es'].forEach(function(k){
      var d=delays[k],n=d.length;
      $(k==='en'?'lagEn':'lagEs').textContent=n?' · Latency '+(d.reduce(function(a,b){return a+b},0)/n).toFixed(1)+'s':'';
    });
  }
  function renderLines(){
    var box=$('captions'),two=!!(S&&S.settings.translate!=='off');
    var key=JSON.stringify([two,lines]);
    $('langs').style.display=two?'flex':'none';
    if(key===linesKey)return;       // leave the scroll position alone while nothing changes
    linesKey=key;box.textContent='';
    lines.forEach(function(l,i){
      var dim=i<lines.length-1?' dim':'';
      box.appendChild(h('div',{class:'line'},h('time',{text:l.t}),h('span',{text:l.text,class:'en'+dim}),
        two?h('span',{text:l.es,class:'es'+dim,lang:'es'}):null));
    });
    box.scrollTop=box.scrollHeight;
  }

  // ---- Planning Center and weekly times --------------------------------------
  function renderPlanning(){
    var on=!!(P&&P.signed_in);
    var me=(on&&P.profile)||{},who=[me.name,me.organization].filter(Boolean).join(' · ');
    $('pcoText').textContent=!P?'':on?(P.error||(who||'Connected')+(P.synced?' · times read '+P.synced:'')):'Not connected';
    var pic=$('pcoFace');pic.textContent='';if(on&&me.name)pic.appendChild(face({name:me.name,photo:me.photo}));
    renderNameList();
    $('pcoConnect').style.display=on?'none':'';$('pcoOff').style.display=on?'':'none';
    $('pcoAdd').disabled=$('pcoOne').disabled=!on;
    var box=$('pcoLinks');box.textContent='';
    if(!P)return;
    var row=function(text,body){box.appendChild(h('div',{class:'item'},h('span',{style:'flex:1',text:text}),
      h('button',{class:'btn',text:'Remove','aria-label':'Remove '+text,on:function(){pco(body)}})))};
    P.links.forEach(function(x){row((x.id.indexOf('folder:')===0?'Folder: ':'Service type: ')+x.name,{action:'unlink',id:x.id})});
    (P.plans||[]).forEach(function(x){row('One-off: '+x.name,{action:'remove_plan',id:x.id})});
    if(on&&!box.children.length)box.appendChild(h('div',{class:'dim',text:'Nothing linked yet.'}));
  }
  var nameKey='';
  function renderNameList(){
    var n=P&&P.names,key=JSON.stringify(n||null);
    if(key===nameKey)return;
    nameKey=key;var box=$('nameList');box.textContent='';
    if(!n){box.appendChild(h('div',{class:'dim',text:'No upcoming plan.'}));return}
    box.appendChild(h('div',{class:'item'},h('span',{class:'k',text:'Next service'}),
      h('span',{class:'v',text:n.chosen.map(function(p){return p.name}).join(', ')||'Nobody picked yet'})));
    n.positions.forEach(function(x){
      var label=(x.team_name?x.team_name+': ':'')+x.position;
      box.appendChild(h('div',{class:'item'},h('span',{class:'k',text:'Filled in'}),h('span',{class:'v',text:label}),
        h('button',{class:'btn',text:'Forget','aria-label':'Forget '+label,on:function(){pco({action:'name_forget',type:n.type,team:x.team,position:x.position})}})));
    });
  }
  function choice(list,text,button,run,depth){
    list.appendChild(h('div',{class:'item',style:'padding-left:'+(depth||0)*18+'px'},h('span',{style:'flex:1',text:text}),
      button?h('button',{class:'btn',text:button,'aria-label':button+' '+text,on:run}):null));
  }
  // the folders and service types in Planning Center, indented
  function walk(list,t,parent,depth,folder,type){
    var known={};t.folders.forEach(function(f){known[f.id]=1});
    var here=function(x){return parent?x.parent===parent:!known[x.parent]};
    t.folders.filter(here).forEach(function(f){
      choice(list,'Folder: '+f.name,folder&&'Add whole folder',folder&&function(){folder(f)},depth);
      if(depth<8)walk(list,t,f.id,depth+1,folder,type);
    });
    t.types.filter(here).forEach(function(s){choice(list,s.name,type.label,function(){type.run(s)},depth)});
  }
  function browse(title,then){
    var d=open(title),list=h('div',{},h('div',{class:'dim',text:'Reading Planning Center…'}));d.appendChild(list);
    api('/api/pco/tree').then(function(t){list.textContent='';then(list,t)}).catch(function(e){list.textContent=e.message});
  }
  $('pcoAdd').onclick=function(){browse('Add service type or folder',function(list,t){
    var add=function(kind,x){close();pco({action:'link',id:kind+':'+x.id,name:x.name})};
    walk(list,t,'',0,function(f){add('folder',f)},{label:'Add',run:function(s){add('st',s)}});
  })};
  $('pcoOne').onclick=function(){browse('Add a one-off plan',function(list,t){
    walk(list,t,'',0,null,{label:'Show plans',run:function(s){
      list.textContent='Reading plans…';
      api('/api/pco/plans?type='+encodeURIComponent(s.id)).then(function(r){
        list.textContent='';
        r.plans.forEach(function(p){
          var name=s.name+', '+p.dates+(p.title?' · '+p.title:'');
          choice(list,name,'Add',function(){close();pco({action:'add_plan',id:p.id,type:s.id,name:name})});
        });
        if(!r.plans.length)choice(list,'No upcoming plans.');
      }).catch(function(e){list.textContent=e.message});
    }});
  })};
  $('pcoOff').onclick=function(){sure('Disconnect Planning Center?','Its scheduled times are removed.','Disconnect',function(){pco({action:'disconnect'})})};
  $('pcoRedirect').textContent='http://localhost:'+(location.port||80)+'/pco/callback';

  var DAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],weekSeen=null,weekDirty=false;
  function weekNote(t){$('weekNote').textContent=t||''}
  function weekEdited(){weekDirty=true;$('bWeekSave').disabled=false;weekNote('Not saved yet.')}
  function weekRow(entry){
    var row=h('div',{class:'item week'});
    DAYS.forEach(function(name,i){
      var c=h('input',{type:'checkbox',value:i});c.checked=entry.days.indexOf(i)>=0;c.onchange=weekEdited;
      row.appendChild(h('label',{},c,name));
    });
    ['start','stop'].forEach(function(k){
      var t=h('input',{type:'time',class:k});t.value=entry[k]||'';t.oninput=weekEdited;
      row.appendChild(h('label',{},k,t));
    });
    row.appendChild(h('button',{class:'btn',text:'Remove',on:function(){row.remove();weekEdited()}}));
    $('weekRows').appendChild(row);
  }
  function renderWeekly(){
    var saved=JSON.stringify(S.settings.schedule||[]);
    if(weekDirty||saved===weekSeen)return;   // never overwrite edits that are not saved
    weekSeen=saved;$('weekRows').textContent='';
    (S.settings.schedule||[]).forEach(weekRow);
  }
  $('bWeekAdd').onclick=function(){weekRow({days:[6],start:'',stop:''});weekEdited()};
  $('bWeekSave').onclick=function(){
    var list=[],problem='';
    Array.prototype.forEach.call($('weekRows').children,function(row,i){
      var e={days:Array.prototype.map.call(row.querySelectorAll('input[type=checkbox]:checked'),function(c){return +c.value}),
        start:row.querySelector('.start').value,stop:row.querySelector('.stop').value};
      var why=!e.days.length?'choose a day':(!e.start||!e.stop)?'fill in both times, including AM/PM':e.start===e.stop?'start and stop must differ':'';
      if(why&&!problem)problem='Not saved. Row '+(i+1)+': '+why+'.';
      list.push(e);
    });
    if(problem){weekNote(problem);return}
    $('bWeekSave').disabled=true;weekNote('Saving…');
    api('/api/settings',{schedule:list}).then(function(s){
      weekDirty=false;weekSeen=null;S=s;render();
      weekNote(s.settings.schedule_on?'Saved.':'Saved, but the schedule is off. Turn on Start and stop automatically on Schedule.');
    }).catch(function(e){$('bWeekSave').disabled=false;weekNote('Not saved: '+e.message)});
  };
  window.addEventListener('beforeunload',function(e){if(weekDirty){e.preventDefault();e.returnValue=''}});
  // pick one plan: folders and service types open in place, everything starts closed
  $('bAdd').onclick=function(){
    var d=open('Add caption times');d.className='picker';
    var list=h('div',{id:'addList'}),said=h('div',{class:'said',role:'status'}),picked=null,pickedRow=null;
    var weekly=h('button',{class:'textlink',id:'bAddWeekly',text:'Add a weekly time instead',on:function(){addWeekly()}});
    var go=h('button',{class:'pill',id:'bAddPlan',text:'Add',on:function(){
      go.disabled=true;go.textContent='Adding…';said.textContent='';
      api('/api/pco',picked).then(function(p){P=p;close();render();load()})
        .catch(function(e){go.disabled=false;go.textContent='Add';said.textContent=e.message});
    }});
    go.disabled=true;
    var connected=!!(P&&P.signed_in);
    if(connected)d.appendChild(h('div',{class:'dim',text:'Choose a plan from Planning Center.'}));
    d.appendChild(list);d.appendChild(said);
    d.appendChild(h('div',{class:'foot'},weekly,connected?go:null));
    if(!connected){
      list.appendChild(h('div',{class:'quiet'},h('div',{text:'Planning Center is not connected.'}),
        h('a',{class:'btn',href:'/pco/login',text:'Connect Planning Center'})));
      return;
    }
    var have={};
    (P.plans||[]).concat((P.events||[]).map(function(e){return {id:e.plan}})).forEach(function(x){have[x.id]=1});
    function quiet(box,text,depth){box.appendChild(h('div',{class:'quiet',style:'padding-left:'+(depth*18+30)+'px',text:text}))}
    // a row that opens and closes; fill(box) runs the first time it is opened
    function branch(box,name,kind,depth,fill){
      var inner=h('div',{}),done=false;inner.hidden=true;
      var row=h('button',{class:'node '+kind,'aria-expanded':'false',style:'padding-left:'+(depth*18+10)+'px'},
        h('span',{class:'chev','aria-hidden':'true',text:'›'}),h('span',{class:'name',text:name}),
        h('span',{class:'tag',text:kind==='folder'?'Folder':''}));
      row.onclick=function(){
        inner.hidden=!inner.hidden;row.setAttribute('aria-expanded',String(!inner.hidden));
        if(!done){done=true;fill(inner,function(){done=false})}
      };
      box.appendChild(row);box.appendChild(inner);
    }
    function plans(box,type,depth,again){
      box.textContent='';quiet(box,'Reading plans…',depth);
      api('/api/pco/plans?type='+encodeURIComponent(type.id)).then(function(r){
        box.textContent='';
        r.plans.forEach(function(p){
          var text=p.dates+(p.title?' · '+p.title:'');
          var row=h('button',{class:'node plan','aria-pressed':'false',style:'padding-left:'+(depth*18+30)+'px'},
            h('span',{class:'name'},h('b',{text:p.dates}),p.title?h('span',{class:'dim',text:p.title}):null),
            h('span',{class:'tag',text:have[p.id]?'On schedule':''}));
          row.disabled=!!have[p.id];
          row.onclick=function(){
            if(pickedRow)pickedRow.setAttribute('aria-pressed','false');
            pickedRow=row;row.setAttribute('aria-pressed','true');
            picked={action:'add_plan',id:p.id,type:type.id,name:type.name+', '+text};
            go.disabled=false;said.textContent='';
          };
          box.appendChild(row);
        });
        if(!r.plans.length)quiet(box,'No upcoming plans.',depth);
      }).catch(function(e){box.textContent='';quiet(box,e.message,depth);again()});
    }
    function tree(t){
      list.textContent='';
      var known={};t.folders.forEach(function(f){known[f.id]=1});
      function level(box,parent,depth){
        var here=function(x){return parent?x.parent===parent:!known[x.parent]};
        var folders=t.folders.filter(here),types=t.types.filter(here);
        folders.forEach(function(f){branch(box,f.name,'folder',depth,function(inner){if(depth<8)level(inner,f.id,depth+1)})});
        types.forEach(function(s){branch(box,s.name,'type',depth,function(inner,again){plans(inner,s,depth+1,again)})});
        if(!folders.length&&!types.length)quiet(box,parent?'Nothing in this folder.':'No service types found.',depth);
      }
      level(list,'',0);
    }
    quiet(list,'Reading Planning Center…',0);
    api('/api/pco/tree').then(tree).catch(function(e){list.textContent='';quiet(list,e.message,0)});
  };
  function addWeekly(){
    var d=open('Add a weekly time');
    if(weekDirty){d.appendChild(h('div',{text:'There are unsaved weekly times under Settings, Schedule. Save them there first.'}));return}
    var days=h('div',{class:'row week'});
    DAYS.forEach(function(name,i){var c=h('input',{type:'checkbox',value:i});c.checked=i===6;days.appendChild(h('label',{},c,name))});
    var start=h('input',{type:'time',id:'addStart'}),stop=h('input',{type:'time',id:'addStop'}),said=h('div',{style:'color:var(--red)',role:'status'});
    d.appendChild(days);
    d.appendChild(h('div',{class:'row week'},h('label',{},'start',start),h('label',{},'stop',stop)));
    d.appendChild(h('div',{class:'dim',text:'Uses this Mac’s clock, so start a few minutes early.'}));
    d.appendChild(said);
    var save=h('button',{class:'pill',id:'bAddSave',text:'Save',on:function(){
      var e={days:Array.prototype.map.call(days.querySelectorAll('input:checked'),function(c){return +c.value}),start:start.value,stop:stop.value};
      var why=!e.days.length?'Choose a day.':(!e.start||!e.stop)?'Fill in both times, including AM/PM.':e.start===e.stop?'Start and stop must differ.':'';
      if(why){said.textContent=why;return}
      save.disabled=true;
      api('/api/settings',{schedule:(S.settings.schedule||[]).concat([e])}).then(function(s){S=s;weekSeen=null;close();render()})
        .catch(function(err){save.disabled=false;said.textContent=err.message});
    }});
    d.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},save));
  }
  $('bToSchedule').onclick=function(){tabTo('sched')};

__SETTINGS_JS__
  // ---- controls -----------------------------------------------------------
  each('[data-tab]',function(b){b.onclick=function(){tabTo(b.getAttribute('data-tab'))}});
  function health(){return S&&S.public_url?S.public_url+'mac-health':''}
  each('[data-copy]',function(b){
    b.onclick=function(){
      var text=b.getAttribute('data-copy')==='health'?health():link();
      var done=function(){var old=b.textContent;b.textContent='Copied';setTimeout(function(){b.textContent=old},1500)};
      var by=function(){var t=h('textarea');t.value=text;document.body.appendChild(t);t.select();var ok=document.execCommand('copy');t.remove();ok?done():fail(new Error('Copy this link: '+text))};
      if(navigator.clipboard)navigator.clipboard.writeText(text).then(done,by);else by();
    };
  });
  $('bClear').onclick=function(){lines=[];renderLines();act('/api/clear')};
  $('autoOn').onchange=function(){setting('schedule_on',this.checked)};
  $('bRefresh').onclick=function(){$('pcoRead').textContent='Reading…';pco({action:'sync'})};
  function setView(v){view=v;try{localStorage.setItem('captionsView',v)}catch(e){}heroKey='';render()}
  $('vFull').onclick=function(){setView('full')};$('vSlim').onclick=function(){setView('slim')};

  // other screens link back here: /app#sched, /app#planning and so on
  go(area);tabTo('dash');
  var want=location.hash.slice(1);
  if(want==='sched')tabTo('sched');else if(want==='log'){tabTo('sched');showPast(true)}else if(document.querySelector('[data-area="'+want+'"]'))go(want);

  // ---- feed ---------------------------------------------------------------
  function load(){
    api('/api/state').then(function(s){S=s;lyricsUp=s.lyrics.live;if(failed>1)note('');failed=0;render()}).catch(function(){if(++failed>1)note('The captions program is not answering.')});
    api('/api/pco').then(function(p){P=p;render()}).catch(function(){});
    words('get');
  }
  var es=new EventSource('events');
  es.onmessage=function(m){
    var ev;try{ev=JSON.parse(m.data)}catch(e){return}
    if(ev.type==='level'){level=ev;if(S)meter(ev)}
    else if(ev.type==='dropped'){dropped(ev)}
    else if(ev.type==='lyrics'){lyricsUp=ev.live}
    else if(ev.type==='ask_quit'){askQuit()}
    else if(ev.type==='state'&&S){var was=S.engine.state;S.engine=ev;if(was!==ev.state){load();if(ev.state!=='running'){delays={en:[],es:[]};showDelays()}}render()}
    else if(ev.type==='final'&&ev.text){
      // the same line again means the page reconnected: don't list it twice
      if(lines.some(function(l){return l.seq===ev.seq&&l.text===ev.text}))return;
      addDelay('en',ev.delay);
      lines.push({seq:ev.seq,text:ev.text,es:'',t:new Date().toLocaleTimeString([], {hour:'numeric',minute:'2-digit',second:'2-digit'}).replace(/\s?[AP]M$/i,'')});
      while(lines.length>40)lines.shift();renderLines();
    }else if(ev.type==='translation'&&ev.keys){
      addDelay('es',ev.delay);
      // one sentence over several lines is translated as a whole: it sits beside the first
      ev.keys.forEach(function(k,i){lines.forEach(function(l){if(l.seq===k)l.es=i?'':ev.es})});
      renderLines();
    }
  };
  setInterval(function(){if(S)paintLevel()},120);
  setInterval(load,4000);
  load();
})();
</script>
</body>
</html>
"""
for _mark, _text in (("__GEAR__", app_settings.GEAR), ("__SETTINGS_CSS__", app_settings.CSS),
                     ("__SETTINGS__", app_settings.HTML), ("__SETTINGS_JS__", app_settings.JS)):
    APP_HTML = APP_HTML.replace(_mark, _text)
