"""
The website's page (monitor.py serves it): Dashboard, Schedule with past services, Viewers and Settings for every
campus. It looks like the app's window (app_page.py) and shows live captions with the phone page itself.
Everything from Planning Center or the captions is put on the page as text, never as HTML.
"""
import app_settings

_GEAR = app_settings.GEAR[app_settings.GEAR.index("<svg"):app_settings.GEAR.index("</svg>") + 6]

_HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="robots" content="noindex">
<title>SundayBridge</title>
<link rel="icon" href="data:,">
<link rel="stylesheet" href="/app.css">
</head>
"""

HTML = _HEAD + """<body>
<header>
  <div class="brand"><img id="logo" src="/logo" alt=""><strong id="brandName" hidden>SundayBridge</strong></div>
  <nav class="seg" aria-label="Main">
    <button type="button" data-tab="dashboard">Dashboard</button>
    <button type="button" data-tab="schedule">Schedule</button>
    <button type="button" data-tab="viewers">Viewers</button>
  </nav>
  <div class="right"><div class="church"><strong id="church"></strong><span class="dim">All campuses</span></div>
    <div class="gearBox"><button type="button" id="gear" aria-label="Settings" aria-haspopup="menu" aria-expanded="false">""" + _GEAR + """</button>
      <div id="gearMenu" class="menu" role="menu" hidden></div></div></div>
</header>
<main>
  <div id="note" role="alert" hidden></div>
  <section id="dashboard" hidden>
    <div class="top"><h1 id="total"></h1><span class="dim" id="totalSplit"></span><span class="dim push" id="clock"></span></div>
    <div id="cards"></div>
  </section>
  <section id="schedule" hidden>
    <div class="top"><h1>Schedule</h1><select id="schedCampus" class="push" aria-label="Campus"></select>
      <span class="seg grad" role="group" aria-label="Which services to list"><button type="button" data-side="upcoming">Upcoming</button><button type="button" data-side="past">Past</button></span></div>
    <div id="upcoming"></div>
    <div id="past" class="box" hidden>
      <div class="top"><h2>Past services</h2><select id="days" class="push" aria-label="Period"><option value="28">Last 4 weeks</option><option value="91">Last 3 months</option><option value="0">All</option></select></div>
      <div id="services"></div>
    </div>
  </section>
  <section id="viewers" hidden>
    <div class="top"><h1>Viewers</h1><select id="viewCampus" class="push" aria-label="Campus"></select>
      <select id="weeks" aria-label="Period"><option value="12">Last 12 weeks</option><option value="4">Last 4 weeks</option></select></div>
    <div class="box roomy"><div class="top"><div><h2 class="mid" id="chartTitle"></h2><div class="dim" id="readout" aria-live="polite"></div></div>
      <div class="key push"><span><i class="en"></i>English</span><span><i class="es"></i>Español</span></div></div>
      <div class="chart"><div class="scale" id="scale" aria-hidden="true"></div><div class="plotBox"><div id="plot"></div><div id="ticks" aria-hidden="true"></div></div></div></div>
    <div class="box roomy"><div class="wide"><table id="averages"></table></div>
      <p class="dim small">Per week adds up the average of every scheduled service, Monday to Sunday. Someone at two services counts twice, and a week counts once it is over.</p></div>
  </section>
  <section id="settings" hidden>
    <nav id="side" aria-label="Settings areas"></nav>
    <div id="panel">
      <h1 id="areaName"></h1>
      <div data-area="campuses"><div class="box"><h2>Show on this website</h2><p class="dim">Hidden campuses leave the dashboard, schedule and viewer totals. This only changes what you see.</p><div id="campusList"></div></div></div>
      <div data-area="sign-ins">
        <div class="box"><label class="mid" for="find">Add a person from Planning Center</label>
          <div id="allow" hidden><p class="dim">To look people up, Planning Center asks for your permission. It lasts about two hours, and only names are read.</p><a class="pill" href="/allow-search">Allow the search</a></div>
          <div id="search" hidden><input id="find" type="search" autocomplete="off" placeholder="Search by name"><div id="found"></div><div class="dim" id="findNote" role="status"></div></div></div>
        <div class="box"><h2>Who can sign in</h2><div id="people"></div></div>
      </div>
      <div data-area="mac-settings"><div class="box"><div class="wide"><table id="macs"></table></div></div><p class="dim">To change these, use the app on that campus's Mac.</p></div>
    </div>
  </section>
</main>
<div id="veil" hidden><div id="dialog" role="dialog" aria-modal="true" aria-labelledby="dlgTitle"></div></div>
<script src="/app.js"></script>
</body>
</html>
"""


def door(why):
    """The sign-in page. why: what went wrong, already safe."""
    said = f'<p class="why" role="alert">{why}</p>' if why else ""
    return _HEAD + f"""<body class="door">
<main><img src="/logo" alt="">
<h1>Captions at every campus</h1>{said}
<a class="pill" href="/login">Sign in with Planning Center</a>
<p class="dim">Only people who have been added can get in.</p></main>
</body>
</html>
"""


STYLE = """
:root{color-scheme:dark;--bg:#08060d;--panel:rgba(14,9,24,.86);--line:#3a2a5c;--ink:#fff;--dim:#c3b8d9;--red:#f4676b;--en:#8b5cf6;--es:#d97a35;
--grad:linear-gradient(90deg,#7b2ff0,#c0489a,#f2a043);--btn:linear-gradient(90deg,#6c27d9,#a8438f,#b4562c)}
*{box-sizing:border-box}
[hidden]{display:none!important}
body{margin:0;min-height:100vh;background:radial-gradient(90% 520px at 100% 0%,rgba(109,40,217,.34),transparent 62%),radial-gradient(70% 460px at 0% 100%,rgba(124,58,237,.24),transparent 60%),var(--bg);color:var(--ink);font:14px/1.45 -apple-system,BlinkMacSystemFont,Inter,"Segoe UI",Roboto,sans-serif}
:focus-visible{outline:2px solid #c9a6ff;outline-offset:2px}
header{display:flex;flex-wrap:wrap;gap:10px 20px;align-items:center;justify-content:space-between;padding:10px clamp(16px,3vw,28px);background:rgba(30,22,46,.82);border-bottom:1px solid #0009}
.brand,.right{flex:1 1 130px;min-width:0}
.brand img{display:block;height:34px;max-width:100%;object-fit:contain;object-position:left}
.right{display:flex;gap:12px;align-items:center;justify-content:flex-end}
.church{text-align:right;line-height:1.3;min-width:0}
.church strong{display:block;font-weight:600}
.dim{color:var(--dim)}
.small{font-size:13px;max-width:75ch}
.push{margin-left:auto}
.seg{display:flex;gap:2px;padding:2px;border-radius:9px;background:#0006}
.seg button{min-height:40px;padding:0 20px;border:0;border-radius:7px;background:transparent;color:var(--ink);font:inherit;cursor:pointer}
.seg button[aria-pressed=true]{background:#ffffff2e;font-weight:600}
.seg.grad{padding:3px;border-radius:23px;border:1px solid #ffffff24}
.seg.grad button{border-radius:19px;min-height:38px}
.seg.grad button[aria-pressed=true]{background:var(--btn)}
.gearBox{position:relative;flex:none}
#gear{width:40px;height:40px;padding:0;border-radius:9px;border:1px solid #ffffff24;background:#ffffff12;color:var(--ink);display:flex;align-items:center;justify-content:center;cursor:pointer}
#gear[aria-expanded=true]{background:#ffffff2e}
.menu{position:absolute;right:0;top:46px;z-index:6;min-width:190px;display:flex;flex-direction:column;padding:5px;border-radius:10px;border:1px solid var(--line);background:#1d1130;box-shadow:0 10px 30px #000a}
.menu button,#side button{min-height:40px;padding:0 14px;border:0;border-radius:6px;background:transparent;color:var(--ink);font:inherit;text-align:left;white-space:nowrap;cursor:pointer}
.menu button:hover,#side button:hover{background:#ffffff1f}
.menu hr{width:100%;border:0;border-top:1px solid #ffffff1f;margin:4px 0}
#pick{position:fixed;min-width:130px;top:auto;right:auto}
main{max-width:1160px;margin:0 auto;padding:20px clamp(16px,3vw,28px) 40px}
section{display:flex;flex-direction:column;gap:14px}
h1{margin:0;font-size:20px;line-height:1.25;font-weight:600}
h2{margin:0;font-size:14px;font-weight:600}
h3{margin:0 0 4px;font-size:12px;font-weight:600;color:var(--dim)}
.mid{font-size:16px;font-weight:600}
p{margin:0}
.top{display:flex;flex-wrap:wrap;gap:10px 14px;align-items:center}
#dashboard .top{align-items:baseline;gap:4px 14px}
#total{font-size:28px}
#note{margin-bottom:14px;padding:10px 14px;border-radius:8px;border:1px solid var(--red);background:rgba(90,14,32,.55)}
.box,.card{border-radius:12px;border:1px solid var(--line);background:var(--panel);padding:14px 20px}
.box{display:flex;flex-direction:column;gap:8px}
.box.roomy{padding:18px 24px;gap:14px}
#cards,#upcoming{display:flex;flex-direction:column;gap:14px}
/* A campus is always the same four columns, so nothing shifts when it has no button. While one campus shows its captions
   the others are .slim. Everything moves over the same time and curve, and only heights change: no text is resized. */
.card{--move:.46s cubic-bezier(.4,.1,.1,1);position:relative;padding:18px 20px;overflow-anchor:none;transition:padding var(--move),border-color .2s}
.card.problem{border-color:#e5484d}
.card .line1{display:grid;grid-template-columns:96px minmax(0,1fr) 170px 134px;column-gap:24px;align-items:center}
.ring{position:relative;justify-self:center;overflow:hidden;width:96px;height:96px;border-radius:50%;background:conic-gradient(#7b2ff0,#4a1a99,#7b2ff0);transition:width var(--move),height var(--move)}
.ring::before{content:"";position:absolute;inset:6px;border-radius:50%;background:#0b0715;transition:inset var(--move)}
.ring>div{position:absolute;top:50%;left:50%;width:84px;transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;text-align:center;font-size:12px;color:var(--dim);transition:transform var(--move),opacity .2s .16s}
.ring b{font-size:18px;line-height:1.15;color:var(--ink)}
.off .ring,.old .ring{background:#ffffff2e}
.problem .ring{background:conic-gradient(#e5484d,#8a1f3d,#e5484d)}
.problem .ring b:empty::before{content:'!';font-size:34px}
.state{min-width:0;overflow-wrap:anywhere}
.head{display:flex;gap:12px;align-items:baseline}
.head h2,.count b{font-size:20px;line-height:1.25;font-weight:600}
.brief{flex:1 1 0;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--dim);opacity:0;transition:opacity .12s}
.brief .n{display:none}
.count b{display:block}
/* opens and closes to its own height */
.fold{display:grid;grid-template-rows:1fr;transition:grid-template-rows var(--move),opacity .2s .16s,visibility 0s}
.fold>div{min-width:0;min-height:0;overflow:hidden}
.feeds{transition:grid-template-rows var(--move),opacity .2s .04s,visibility 0s}
.slim .fold.full,.fold.shut{grid-template-rows:0fr;opacity:0;visibility:hidden;transition:grid-template-rows var(--move),opacity .14s,visibility 0s .46s}
.slim{padding-top:9px;padding-bottom:9px}
.slim .ring{width:30px;height:30px}
.slim .ring::before{inset:4px}
.slim .ring>div{transform:translate(-50%,-50%) scale(.3);opacity:0;transition:transform var(--move),opacity .12s}
.slim .brief{opacity:1;transition:opacity .22s .18s}
.slim .btn::after{content:"";position:absolute;inset:0;border-radius:12px}
.act .btn{width:100%}
.act.none{visibility:hidden}
.help>div>p{margin-top:14px;padding-top:12px;border-top:1px solid #ffffff24}
.feedRow{display:flex;flex-wrap:wrap;gap:16px 0;margin-top:14px;padding-top:12px;border-top:1px solid #ffffff24}
.feed{flex:1 1 280px;min-width:0;padding-right:12px}
.feed h3{padding-left:16px;font-variant-numeric:tabular-nums}
.feed h3 span{font-weight:400}
.feed h3 span:not(:empty)::before{content:' · '}
.langs{display:none}
.feed iframe{display:block;width:100%;height:236px;border:0;color-scheme:dark;opacity:0;transition:opacity .25s;-webkit-mask-image:linear-gradient(transparent,#000 40px);mask-image:linear-gradient(transparent,#000 40px)}
.feed iframe.in{opacity:1}
@media (max-width:760px){
/* pressing anywhere on the campus works; the round button only shows which way it goes */
.card .line1{position:relative;grid-template-columns:72px minmax(0,1fr) 32px;column-gap:10px}
.card.live .line1:hover .btn{background:#ffffff26}
.act .btn{position:static;display:grid;place-items:center;width:32px;min-height:32px;padding:0;border-radius:50%}
.act .btn span{display:none}
.act .btn::before{content:"";width:8px;height:8px;border:solid var(--ink);border-width:0 2px 2px 0;transform:translateY(-2px) rotate(45deg);transition:transform var(--move)}
.act .btn[aria-expanded=true]::before{transform:translateY(2px) rotate(225deg)}
.act .btn::after,.slim .btn::after{content:"";position:absolute;inset:-9px -20px;border-radius:12px}
.act .btn:focus-visible{outline:0}
.act .btn:focus-visible::after{outline:2px solid #c9a6ff;outline-offset:-3px}
.ring{width:72px;height:72px;grid-row:1/span 2}
.ring::before{inset:5px}
.ring>div{width:62px;font-size:10px}
.ring b{font-size:15px}
.count{grid-area:2/2}
.act{grid-area:1/3/span 2}
.count>div>b{padding-top:8px;font-size:16px}
/* one language at a time, with a small switch beside the numbers: both stay in the same place, so changing moves nothing */
.feedRow{display:grid;grid-template-columns:minmax(0,1fr);padding-top:8px}
.langs{display:flex;align-items:center;font-size:12px}
.langs .seg{margin-left:auto}
.langs button{position:relative;min-height:28px;padding:0 10px;font-size:12px;font-variant-numeric:tabular-nums}
.langs button span{font-weight:400;color:var(--dim)}
.langs button::after{content:"";position:absolute;inset:-9px 0}
.feed{grid-area:2/1;padding-right:0;transition:opacity .2s,visibility 0s}
.feedRow:not(.es) .feed.es,.feedRow.es .feed.en{opacity:0;visibility:hidden;transition:opacity .2s,visibility 0s .2s}
.langs~.feed h3{display:none}
.brief .n:not(:empty){display:inline}
.brief .n::before{content:' · '}
.brief .left,.live .brief .now{display:none}
.live .brief .n::before{content:none}
.head{gap:8px}
.head h2{font-size:17px;line-height:25px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.brief{font-size:12.5px}
.slim .count{grid-template-rows:0fr;opacity:0;transition:grid-template-rows var(--move),opacity .14s}
}
.btn{min-height:40px;padding:0 16px;border-radius:8px;border:1px solid #ffffff29;background:#ffffff17;color:var(--ink);font:inherit;font-weight:500;cursor:pointer;white-space:nowrap}
.btn:hover{background:#ffffff26}
.btn:disabled{opacity:.5;cursor:default}
.pill{min-height:40px;padding:0 20px;border-radius:20px;border:0;background:var(--btn);color:#fff;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center}
select,input[type=search]{height:40px;padding:0 12px;border-radius:8px;border:1px solid #fff3;background:#140d24;color:var(--ink);font:inherit}
input[type=search]{width:100%;height:44px;font-size:16px}
.plan{border:1.5px solid transparent;border-radius:14px;background:linear-gradient(#140d24,#140d24) padding-box,var(--grad) border-box;padding:16px;display:flex;flex-direction:column;gap:14px}
.plan .line1{display:flex;flex-wrap:wrap;gap:16px;align-items:center}
.plan .what{flex:1 1 220px;min-width:0}
.plan h2{font-size:21px}
.plan .part{padding-top:12px;border-top:1px solid #ffffff1a}
.plan .words{display:flex;flex-wrap:wrap;gap:10px 32px}
.plan .words>div{flex:1 1 260px;min-width:0;overflow-wrap:anywhere;white-space:pre-line}
.art{flex:none;width:168px;max-width:100%;aspect-ratio:16/9;border-radius:8px;background:linear-gradient(110deg,#2c0f63,#5b1fa6 55%,#8e2f8c);object-fit:cover}
.times,.chips{display:flex;flex-wrap:wrap;gap:8px}
.times span{padding:4px 13px;border-radius:15px;border:1px solid #ffffff38;font-weight:600}
.chip{display:flex;gap:9px;align-items:center;padding:4px 16px 4px 4px;border-radius:21px;border:1px solid #ffffff2e;background:#ffffff0f;line-height:1.25}
.chip small{display:block;font-size:12px;color:var(--dim)}
.face{flex:none;width:34px;height:34px;border-radius:50%;background:linear-gradient(135deg,#6c27d9,#a8438f);display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:700}
.item{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;padding:9px 0;border-top:1px solid #ffffff17}
.item .at{flex:0 1 170px}
.item .what{flex:2 1 210px;min-width:0;overflow-wrap:anywhere}
.item .seen{flex:1 1 150px;color:var(--dim);font-variant-numeric:tabular-nums}
.item .who{flex:1 1 160px}
.item .who span{display:block}
.item .acts{display:flex;gap:8px}
label.item{cursor:pointer;min-height:44px}
.item input[type=checkbox]{appearance:none;-webkit-appearance:none;flex:none;width:44px;height:24px;margin:0;border-radius:12px;background:#ffffff38;position:relative;cursor:pointer}
.item input[type=checkbox]::after{content:"";position:absolute;top:2px;left:2px;width:20px;height:20px;border-radius:50%;background:#fff;transition:left .15s}
.item input[type=checkbox]:checked{background:var(--btn)}
.item input[type=checkbox]:checked::after{left:22px}
.key{display:flex;gap:18px;color:var(--dim)}
.key span{display:inline-flex;gap:7px;align-items:center}
.key i{width:10px;height:10px;border-radius:3px}
i.en,.bar .en{background:var(--en)}
i.es,.bar .es{background:var(--es)}
.chart{display:flex;gap:10px}
.scale{flex:none;width:28px;height:200px;display:flex;flex-direction:column;justify-content:space-between;text-align:right;font-size:12px;line-height:0;color:var(--dim);font-variant-numeric:tabular-nums}
.plotBox{flex:1;min-width:0}
#plot{height:200px;display:flex;border-bottom:1px solid #ffffff4d;background:linear-gradient(#ffffff1f,#ffffff1f) 0 0/100% 1px no-repeat,linear-gradient(#ffffff1f,#ffffff1f) 0 100px/100% 1px no-repeat}
.bar{flex:1;min-width:0;height:200px;padding:0;border:0;background:transparent;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:2px;cursor:default}
.bar:hover,.bar:focus-visible{background:#ffffff14}
.bar span{width:min(24px,64%)}
.bar span:first-child{border-radius:4px 4px 0 0}
#ticks{display:flex;padding-top:8px;font-size:12px;color:var(--dim)}
#ticks span{flex:1;min-width:0;text-align:center;white-space:nowrap}
.wide{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
#averages{min-width:620px}
th,td{padding:11px 12px 11px 0;text-align:left;border-bottom:1px solid #ffffff17}
#averages th:not(:first-child),#averages td{text-align:right}
thead th{font-size:13px;font-weight:600;color:var(--dim);border-bottom-color:#fff3}
tbody th{font-weight:500}
tbody tr:last-child>*{border-bottom:0}
tr.sum>*{font-weight:700}
#macs{min-width:560px}
#macs td{color:#e6def4}
#settings{flex-flow:row wrap;gap:20px 24px;align-items:flex-start}
#side{flex:1 1 170px;display:flex;flex-direction:column;gap:2px}
#side button[aria-current=page]{background:#ffffff2e;font-weight:600}
#panel{flex:999 1 520px;min-width:0;display:flex;flex-direction:column;gap:14px}
#panel>div{display:flex;flex-direction:column;gap:14px}
#allow,#search{display:flex;flex-direction:column;align-items:flex-start;gap:10px}
#found{width:100%}
#veil{position:fixed;inset:0;z-index:5;padding:20px 16px;background:#000a;display:flex;align-items:center;justify-content:center}
#dialog{width:820px;max-width:100%;max-height:100%;padding:18px 20px 16px;border:1.5px solid transparent;border-radius:14px;background:linear-gradient(#140d24,#140d24) padding-box,var(--grad) border-box;display:flex;flex-direction:column;gap:10px}
#dialog.ask{width:360px}
#dialog.ask .top{justify-content:flex-end;margin-top:8px}
.reader{height:640px}
#lines,#vocab{overflow:auto;padding:4px 14px;border:1px solid var(--line);border-radius:8px;background:var(--panel)}
#lines{flex:1;min-height:0}
#vocab{flex:none;max-height:45%;display:flex;flex-direction:column;gap:10px;padding:12px 14px;overflow-wrap:anywhere;white-space:pre-line}
.said{display:flex;flex-wrap:wrap;gap:2px 14px;padding:7px 0;border-bottom:1px solid #ffffff12}
.said:last-child{border-bottom:0}
.said time{flex:none;width:74px;color:var(--dim);font-variant-numeric:tabular-nums}
.said span{flex:1 1 220px;min-width:0;overflow-wrap:anywhere}
.door{display:flex;align-items:center;justify-content:center}
.door main{max-width:412px;display:flex;flex-direction:column;gap:14px;text-align:center}
.door img{height:56px;max-width:240px;object-fit:contain;margin:0 auto 6px}
.door h1{font-size:24px}
.door .pill{min-height:52px;border-radius:26px;font-size:16px}
.why{padding:12px 14px;border-radius:10px;border:1px solid var(--red);background:rgba(90,14,32,.55)}
@media (max-width:640px){header>nav{order:3;width:100%}header>nav button{flex:1;padding:0 6px}.box.roomy{padding:16px}#dialog.reader{height:100%}.said time{width:100%}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

SCRIPT = r"""
(function(){
  'use strict';
  var S=null,tab='',side='upcoming',area='campuses',cards={},opened=null,plansKey='',campusKey='',macsKey='',svcAsk=0,viewAsk=0,findAsk=0,failed=0;
  var AREAS=[['campuses','Campuses'],['sign-ins','Sign-ins'],['mac-settings','Mac settings']];
  try{opened=JSON.parse(localStorage.getItem('opened')||'null')}catch(e){}
  if(opened&&typeof opened==='object')opened=Object.keys(opened).filter(function(id){return opened[id]})[0]||'';  // as it was kept before
  function $(id){return document.getElementById(id)}
  function each(q,f,root){Array.prototype.forEach.call((root||document).querySelectorAll(q),f)}
  function h(tag,attrs){
    var e=document.createElement(tag);
    Object.keys(attrs||{}).forEach(function(k){
      var v=attrs[k];if(v===null||v===undefined||v===false)return;
      if(k==='text')e.textContent=v;else if(k==='on')e.onclick=v;else if(k==='class')e.className=v;else e.setAttribute(k,v===true?'':v);
    });
    for(var i=2;i<arguments.length;i++){var c=arguments[i];if(c)e.appendChild(typeof c==='string'?document.createTextNode(c):c)}
    return e;
  }
  function put(e,text){text=String(text);if(e.textContent!==text)e.textContent=text}
  function api(path,body){
    var o=body===undefined?{}:{method:'POST',headers:{'X-Requested-With':'monitor','Content-Type':'application/json'},body:JSON.stringify(body)};
    return fetch(path,o).then(function(r){
      if(r.status===401){location.href='/';throw new Error('Sign in again.')}
      return r.json().then(function(j){if(!r.ok)throw new Error(j.error||'Something went wrong.');return j});
    });
  }
  function note(t){put($('note'),t||'');$('note').hidden=!t}
  function fail(e){note(e.message);setTimeout(function(){note('')},8000)}

  // ---- times: always the church's own clock, wherever this page is open ----
  function wall(iso){return new Date(iso.slice(0,16)+':00Z')}            // a service's start, as written there
  function church(t){return new Date((t+S.offset)*1000)}
  function clock(d){return d.toLocaleTimeString([], {hour:'numeric',minute:'2-digit',timeZone:'UTC'})}
  function day(d,long){return d.toLocaleDateString([], long?{weekday:'long',month:'long',day:'numeric',timeZone:'UTC'}:{weekday:'short',month:'short',day:'numeric',timeZone:'UTC'})}
  function num(n){return n===null||n===undefined?'–':String(Math.round(n))}
  function shown(){return S.campuses.filter(function(c){return !c.hidden})}
  function named(id){var c=S.campuses.filter(function(x){return x.id===id})[0];return c?c.name:id}
  function initials(n){return n.split(' ').map(function(w){return w.charAt(0)}).slice(0,2).join('').toUpperCase()}

  // ---- dashboard ----------------------------------------------------------
  function dashboard(){
    var list=shown(),n=0,es=0,split=true;
    list.forEach(function(c){n+=c.viewers;if(c.viewers_es===null)split=false;else es+=c.viewers_es});
    put($('total'),n+' watching');put($('totalSplit'),split?'English '+(n-es)+' · Español '+es:'');
    put($('clock'),day(church(S.t),true)+', '+clock(church(S.t)));
    if(opened===null){  // the first visit: the first campus that is live is open
      var live=list.filter(function(c){return c.kind==='live'})[0];
      if(live)opened=live.id;
    }
    var at=list.filter(function(c){return c.kind==='live'&&c.id===opened})[0];
    var box=$('cards'),want={};
    list.forEach(function(c,i){
      want[c.id]=1;
      var k=cards[c.id]||(cards[c.id]=card(c.id));
      paint(k,c,at);
      if(box.children[i]!==k.box)box.insertBefore(k.box,box.children[i]||null);
    });
    Object.keys(cards).forEach(function(id){if(!want[id]){cards[id].box.remove();delete cards[id]}});
    var none=$('noCampus');
    if(!list.length&&!none)box.appendChild(h('div',{id:'noCampus',class:'box',text:S.campuses.length?'Every campus is hidden. Show them again under Settings, Campuses.':'No campuses are set up yet.'}));
    if(list.length&&none)none.remove();
  }
  // on a phone, which language shows; the same for every campus, and remembered
  var lang='en';try{if(localStorage.getItem('captions')==='es')lang='es'}catch(e){}
  function speak(l){
    if(l){lang=l;try{localStorage.setItem('captions',l)}catch(e){}}
    Object.keys(cards).forEach(function(id){
      var row=cards[id].row,both=row.querySelectorAll('.langs button');
      row.classList.toggle('es',lang==='es'&&both.length>0);
      both.forEach(function(b){b.setAttribute('aria-pressed',b.lang===lang)});
    });
  }
  function fold(cls,a,b){return h('div',{class:'fold '+cls},h('div',{},a,b))}
  function card(id){
    var k={id:id};
    k.word=h('b');k.small=h('span');k.ring=h('div',{class:'ring',role:'img'},h('div',{},k.word,k.small));
    k.name=h('h2');k.title=h('div');k.note=h('div',{class:'dim'});
    k.now=h('span',{class:'now'});k.left=h('span',{class:'left'});k.n=h('span',{class:'n'});
    k.count=h('b');k.split=h('div',{class:'dim'});
    k.says=h('span');k.show=h('button',{type:'button',class:'btn',on:function(){
      opened=k.on?'':id;try{localStorage.setItem('opened',JSON.stringify(opened))}catch(e){}
      follow(k.box);dashboard();
    }},k.says);
    k.helpText=h('p');k.help=fold('help full',k.helpText);
    k.row=h('div',{class:'feedRow'});k.feeds=fold('feeds shut',k.row);
    k.box=h('article',{class:'card'},h('div',{class:'line1'},k.ring,
      h('div',{class:'state'},h('div',{class:'head'},k.name,h('div',{class:'brief','aria-hidden':'true'},k.now,k.left,k.n)),fold('full',k.title,k.note)),
      fold('count',k.count,fold('full',k.split)),k.act=fold('act',k.show)),k.help,k.feeds);
    return k;
  }
  // While cards change height, scrolls just enough to keep the one that was pressed in sight, frame by frame with them.
  var following=0;
  function follow(box){
    var me=++following,t0=0,before=null;
    function over(){
      var r=box.getBoundingClientRect(),low=r.bottom+14-window.innerHeight,up=r.top-14;
      return up<0||low>up?Math.min(up,0)||up:Math.max(low,0);
    }
    before=over();
    ['wheel','touchmove','keydown'].forEach(function(e){window.addEventListener(e,function(){if(me===following)following++},{once:true,passive:true})});
    requestAnimationFrame(function step(t){
      if(me!==following)return;
      t0=t0||t;
      var p=Math.min(1,(t-t0)/480),left=before*Math.pow(1-p,3),by=over()-left;
      if(Math.abs(by)>=1)window.scrollBy(0,by);
      if(p<1)requestAnimationFrame(step);
    });
  }
  function paint(k,c,at){
    var can=c.kind==='live',on=k.on=!!at&&at.id===k.id;
    var cls='card '+c.kind+(at&&!on?' slim':'');if(k.box.className!==cls)k.box.className=cls;
    put(k.word,c.word);put(k.small,c.small);
    k.ring.setAttribute('aria-label',[c.word||(c.kind==='problem'?'Problem':'No information'),c.small].filter(Boolean).join(', '));
    var pct=Math.round(c.frac*100);
    k.ring.style.background=c.kind!=='live'?'':pct?'conic-gradient(#7b2ff0,#c0489a '+(pct/2)+'%,#f2a043 '+pct+'%,#ffffff1f '+pct+'%)':'conic-gradient(#7b2ff0,#c0489a,#f2a043,#7b2ff0)';
    put(k.name,c.name);put(k.title,c.title);put(k.note,c.note);
    var counts=c.kind!=='old';
    var waiting=!c.connected;
    var n=!counts?'':waiting?(c.viewers?c.viewers+(c.viewers===1?' phone waiting':' phones waiting'):''):c.viewers+' watching';
    put(k.count,n);put(k.n,c.viewers||can?n:'');
    put(k.now,c.word&&c.connected?c.word:c.title);put(k.left,c.word&&c.connected&&c.small?' · '+c.small:'');
    put(k.split,!counts||waiting||c.viewers_es===null?'':'English '+(c.viewers-c.viewers_es)+' · Español '+c.viewers_es);
    if(c.help)put(k.helpText,c.help);k.help.classList.toggle('shut',!c.help);
    k.act.classList.toggle('none',!can);put(k.says,on?'Hide captions':'Show captions');k.show.setAttribute('aria-expanded',on);
    k.show.setAttribute('aria-label',(on?'Hide captions, ':'Show captions, ')+c.name);
    k.feeds.classList.toggle('shut',!on);
    var want=on&&tab==='dashboard'?(c.two?'en es':'en'):'';
    clearTimeout(k.later);
    if(k.have&&!on&&tab==='dashboard')k.later=setTimeout(function(){k.have='';k.row.textContent='';k.head=null},500);  // once it has closed
    else if(k.have!==want){  // the phone page itself, one for each language; gone when not looked at
      k.have=want;k.row.textContent='';k.head={};
      k.fast={};
      if(want==='en es')k.row.appendChild(h('div',{class:'langs'},k.fast.label=h('span',{class:'dim',text:'Latency'}),h('div',{class:'seg',role:'group','aria-label':'Language'},
        h('button',{type:'button',lang:'en','aria-label':'English',on:function(){speak('en')}},'EN',k.fast.en=h('span')),
        h('button',{type:'button',lang:'es','aria-label':'Español',on:function(){speak('es')}},'ES',k.fast.es=h('span')))));
      (want?want.split(' '):[]).forEach(function(l){
        k.head[l]=h('span');
        var name=l==='es'?'Español':'English';
        var page=h('iframe',{src:'/live/'+k.id+'/phone?embed='+l,title:c.name+', '+name+' captions'});
        page.addEventListener('load',function(){page.className='in'});
        k.row.appendChild(h('div',{class:'feed '+l},h('h3',{},h('b',{text:name}),k.head[l]),page));
      });
      speak();
    }
    if(k.head)['en','es'].forEach(function(l){
      if(!k.head[l])return;
      // both from the moment the words were heard, so Español includes the English before it
      var lag=l==='es'?c.lag_es:c.lag,known=lag!==null&&lag!==undefined;
      put(k.head[l],known?'Latency '+lag.toFixed(1)+'s':'');
      if(k.fast[l])put(k.fast[l],known?' '+lag.toFixed(1)+'s':'');
      if(k.fast.label&&l==='en')k.fast.label.hidden=!known;
    });
  }

  // ---- schedule -----------------------------------------------------------
  function fillCampuses(){
    var list=shown(),key=JSON.stringify(list.map(function(c){return [c.id,c.name]}));
    if(key===campusKey)return;campusKey=key;
    ['schedCampus','viewCampus'].forEach(function(id){
      var s=$(id),was=s.value;s.textContent='';
      s.appendChild(h('option',{value:'',text:'All campuses'}));
      list.forEach(function(c){s.appendChild(h('option',{value:c.id,text:c.name}))});
      s.value=was;if(s.selectedIndex<0)s.value='';
    });
  }
  function upcoming(){
    var ids=shown().map(function(c){return c.id}),only=$('schedCampus').value;
    var list=S.plans.filter(function(p){return ids.indexOf(p.id)>=0&&(!only||p.id===only)});
    var silent=shown().filter(function(c){return (!only||c.id===only)&&!list.some(function(p){return p.id===c.id})}).map(function(c){return c.name});
    var key=JSON.stringify([list,silent]);if(key===plansKey)return;plansKey=key;
    var box=$('upcoming');box.textContent='';
    list.forEach(function(p){
      var art;
      if(p.art){art=h('img',{class:'art',alt:'',src:p.art,referrerpolicy:'no-referrer'});art.onerror=function(){art.removeAttribute('src')}}
      else art=h('div',{class:'art','aria-hidden':'true'});
      var times=h('div',{class:'times'});p.times.forEach(function(t){times.appendChild(h('span',{text:t}))});
      var people=h('div',{class:'chips'});
      p.people.forEach(function(w){people.appendChild(h('span',{class:'chip'},h('span',{class:'face','aria-hidden':'true',text:initials(w.name)}),h('span',{},w.name,h('small',{text:w.role}))))});
      if(!p.people.length)people.appendChild(h('span',{class:'dim',text:'None picked'}));
      function part(name,text){return h('div',{},h('h3',{text:name}),h('div',{class:text?'':'dim',text:text||'None'}))}
      box.appendChild(h('article',{class:'plan'},
        h('div',{class:'line1'},p.title?art:null,h('div',{class:'what'},h('div',{class:'dim',text:p.campus+(p.date?' · Next · '+p.date:'')}),
          h('h2',{text:p.title||'No service from Planning Center'}),h('div',{class:'dim',text:p.title?p.series:p.next})),times),
        p.title?h('div',{class:'part'},h('h3',{text:'Names for captions'}),people):null,
        h('div',{class:'part words'},part(p.word_label.indexOf('Weekend')===0?'Weekend words':'Words for '+p.word_label,p.words.join(', ')),part('General vocabulary',p.general))));
    });
    if(silent.length)box.appendChild(h('div',{class:'box dim',text:silent.join(', ')+': nothing yet. It shows here once SundayBridge is updated on that Mac and has connected.'}));
  }
  function services(){
    var mine=++svcAsk;
    return api('/api/services?days='+$('days').value).then(function(r){
      if(mine!==svcAsk)return;
      var only=$('schedCampus').value,box=$('services');box.textContent='';
      r.services.filter(function(s){return !only||s.campus===only}).forEach(function(s){
        var t=wall(s.start),at=day(t)+', '+clock(t),where=named(s.campus),what=s.title+', '+where+', '+at;
        box.appendChild(h('div',{class:'item'},h('span',{class:'at',text:at}),
          h('span',{class:'what'},s.title||'Captions',h('span',{class:'dim',text:' · '+where+(s.scheduled?'':' · started by hand')})),
          h('span',{class:'seen',text:s.avg===null?'Viewers not counted':num(s.avg)+(num(s.avg)==='1'?' viewer · ':' viewers · ')+num(s.peak)+' at most'}),
          h('span',{class:'acts'},h('button',{type:'button',class:'btn',text:'View','aria-label':'View captions of '+what,on:function(){read(s,this)}}),
            h('button',{type:'button',class:'btn',text:'Download ▾','aria-haspopup':'menu','aria-label':'Download captions of '+what,on:function(){download(s,this)}}))));
      });
      if(!box.children.length)box.appendChild(h('div',{class:'item dim',text:'Nothing in this period.'}));
    }).catch(fail);
  }
  function ask(s){return 'campus='+encodeURIComponent(s.campus)+'&id='+encodeURIComponent(s.id)}
  function unpick(){var m=$('pick');if(m)m.remove()}
  function download(s,button){
    var again=$('pick')&&$('pick').from===button;unpick();if(again)return;
    var m=h('div',{id:'pick',class:'menu',role:'menu','aria-label':'Download'});m.from=button;
    [['en','English'],['es','Español'],['both','Both']].forEach(function(x){
      m.appendChild(h('button',{type:'button',role:'menuitem',text:x[1],on:function(){
        unpick();button.disabled=true;
        fetch('/download?'+ask(s)+'&lang='+x[0]).then(function(r){
          if(!r.ok)return r.json().then(function(j){throw new Error(j.error)});
          var name=decodeURIComponent((r.headers.get('Content-Disposition')||'').split("UTF-8''")[1]||'Captions.txt');
          return r.blob().then(function(b){
            var url=URL.createObjectURL(b),a=h('a',{href:url,download:name});document.body.appendChild(a);a.click();a.remove();
            setTimeout(function(){URL.revokeObjectURL(url)},60000);
          });
        }).catch(fail).then(function(){button.disabled=false});
      }}));
    });
    document.body.appendChild(m);
    var b=button.getBoundingClientRect();
    m.style.left=Math.max(8,b.right-m.offsetWidth)+'px';
    m.style.top=(b.bottom+4+m.offsetHeight>innerHeight-8?b.top-4-m.offsetHeight:b.bottom+4)+'px';
    m.firstChild.focus({preventScroll:true});
  }
  document.addEventListener('scroll',unpick,true);window.addEventListener('resize',unpick);

  // ---- dialogs ------------------------------------------------------------
  var from=null;
  function open(title,cls,button){
    var d=$('dialog');from=button;d.textContent='';d.className=cls;
    d.appendChild(h('div',{class:'top'},h('h1',{id:'dlgTitle',text:title}),cls==='ask'?null:h('button',{type:'button',class:'btn push',text:'Close',on:close})));
    $('veil').hidden=false;return d;
  }
  function close(){if($('veil').hidden)return;$('veil').hidden=true;$('dialog').textContent='';if(from&&from.isConnected)from.focus();from=null}
  $('veil').onclick=function(e){if(e.target===$('veil'))close()};
  function read(s,button){
    var d=open(s.title||'Captions','reader',button),t=wall(s.start);
    var vocab=h('div',{id:'vocab',hidden:true}),lines=h('div',{id:'lines',tabindex:'0',text:'Reading…'});
    var show=h('button',{type:'button',class:'btn push',text:'Show custom vocabulary','aria-expanded':'false',on:function(){
      vocab.hidden=!vocab.hidden;show.setAttribute('aria-expanded',!vocab.hidden);show.textContent=(vocab.hidden?'Show':'Hide')+' custom vocabulary';
    }});
    var split=s.es===null?'':' ('+num(s.en)+' English, '+num(s.es)+' Español)';
    d.appendChild(h('div',{class:'top'},h('div',{class:'dim',text:[named(s.campus),day(t)+', '+clock(t),s.avg===null?'':num(s.avg)+' viewers on average'+split+', '+num(s.peak)+' at most'].filter(Boolean).join(' · ')}),show));
    d.appendChild(vocab);d.appendChild(lines);
    d.appendChild(h('div',{class:'top'},h('button',{type:'button',class:'pill push',text:'Download ▾',on:function(){download(s,this)}})));
    d.querySelector('button').focus();
    api('/api/captions?'+ask(s)).then(function(c){
      lines.textContent='';
      if(!c.vocab)vocab.appendChild(h('div',{class:'dim',text:'Custom vocabulary was not saved for this service.'}));
      else [['Names from Planning Center',c.vocab.names.join(', ')],['Weekend words',c.vocab.words.join(', ')],['General vocabulary',c.vocab.general]].forEach(function(x){
        vocab.appendChild(h('div',{},h('h3',{text:x[0]}),h('div',{class:x[1]?'':'dim',text:x[1]||'None'})));
      });
      var off=/([+-])(\d\d):(\d\d)$/.exec(s.start),zone=off?(off[1]==='-'?-1:1)*(off[2]*3600+off[3]*60):0;
      var two=c.lines.some(function(l){return l.es});
      c.lines.forEach(function(l){
        lines.appendChild(h('div',{class:'said'},h('time',{text:l.t?clock(new Date((l.t+zone)*1000)):''}),h('span',{text:l.en}),two?h('span',{lang:'es',text:l.es}):null));
      });
      if(!c.lines.length)lines.appendChild(h('div',{class:'said dim',text:c.too_long?'This one was too long to send. Its captions are on the Mac.':'No captions were logged.'}));
    }).catch(function(e){lines.textContent=e.message});
  }
  function sure(title,detail,yes,run,button){
    var d=open(title,'ask',button),no=h('button',{type:'button',class:'btn',text:'Cancel',on:close});
    d.appendChild(h('p',{class:'dim',text:detail}));
    d.appendChild(h('div',{class:'top'},no,h('button',{type:'button',class:'pill',text:yes,on:function(){close();run()}})));
    no.focus();
  }

  // ---- viewers ------------------------------------------------------------
  function viewers(){
    var mine=++viewAsk,only=$('viewCampus').value;
    return api('/api/viewers?weeks='+$('weeks').value+'&campus='+encodeURIComponent(only)).then(function(r){
      if(mine!==viewAsk)return;
      var most=Math.max.apply(null,r.weeks.map(function(w){return w.en+w.es}).concat(1));
      var step=[1,2,5,10,20,25,50,100,200,250,500,1000,2500,5000].filter(function(s){return s*4>=most/2})[0]||10000;
      var top=Math.ceil(most/(2*step))*2*step;
      put($('chartTitle'),(only?named(only):'All campuses')+', viewers per week');
      var plot=$('plot'),ticks=$('ticks'),scale=$('scale');plot.textContent=ticks.textContent=scale.textContent='';
      [top,top/2,0].forEach(function(v){scale.appendChild(h('span',{text:v}))});
      function say(w){
        var d=wall(w.end+'T00:00'),n=Math.round(w.en+w.es),es=Math.round(w.es);
        return 'Week ending '+d.toLocaleDateString([], {month:'short',day:'numeric',timeZone:'UTC'})+': '+(n?n+' viewers, English '+(n-es)+', Español '+es:'no services counted');
      }
      var full=r.weeks.filter(function(w){return w.en+w.es}),last=full[full.length-1]||r.weeks[r.weeks.length-1];
      function rest(){put($('readout'),say(last))}
      r.weeks.forEach(function(w,i){
        var b=h('button',{type:'button',class:'bar','aria-label':say(w)});
        [['es',w.es],['en',w.en]].forEach(function(x){if(!x[1])return;var s=h('span',{class:x[0]});s.style.height=Math.round(x[1]/top*196)+'px';b.appendChild(s)});
        b.onmouseenter=b.onfocus=function(){put($('readout'),say(w))};b.onmouseleave=b.onblur=rest;
        plot.appendChild(b);
        var show=r.weeks.length<=4||(r.weeks.length-1-i)%3===0;
        ticks.appendChild(h('span',{text:show?wall(w.end+'T00:00').toLocaleDateString([], {month:'short',day:'numeric',timeZone:'UTC'}):''}));
      });
      rest();
      var t=$('averages'),head=h('tr');t.textContent='';
      ['Campus','Per service','English','Español','Most at once','Services','Per week'].forEach(function(x){head.appendChild(h('th',{scope:'col',text:x}))});
      t.appendChild(h('thead',{},head));
      var body=h('tbody');t.appendChild(body);
      function row(name,a,cls){
        var tr=h('tr',{class:cls},h('th',{scope:'row',text:name}));
        [num(a.avg),num(a.en),num(a.es),num(a.peak),a.services,num(a.week)].forEach(function(v){tr.appendChild(h('td',{text:v}))});
        body.appendChild(tr);
      }
      r.table.forEach(function(a){row(a.name,a,'')});
      if(r.table.length)row('Combined',r.combined,'sum');
      else body.appendChild(h('tr',{},h('td',{colspan:7,class:'dim',text:'No services counted in this period yet.'})));
    }).catch(fail);
  }

  // ---- settings -----------------------------------------------------------
  function campusList(){
    var box=$('campusList'),key=JSON.stringify(S.campuses.map(function(c){return [c.id,c.name,c.hidden,c.connected,c.version]}));
    if(box.key===key)return;box.key=key;
    var held=document.activeElement&&document.activeElement.id;box.textContent='';
    S.campuses.forEach(function(c){
      var i=h('input',{type:'checkbox',role:'switch',id:'show-'+c.id,'aria-label':'Show '+c.name});i.checked=!c.hidden;
      i.onchange=function(){i.disabled=true;api('/api/hide',{campus:c.id,hidden:!i.checked}).then(poll).catch(function(e){i.disabled=false;i.checked=!i.checked;fail(e)})};
      box.appendChild(h('label',{class:'item'},h('span',{class:'who'},h('span',{text:c.name}),h('span',{class:'dim',text:[c.connected?'Connected':'Not connected',c.version].filter(Boolean).join(' · ')})),
        h('span',{class:'dim',text:c.hidden?'Hidden':'Shown'}),i));
    });
    if(held&&$(held))$(held).focus();
  }
  function macs(){
    var at=[];S.campuses.forEach(function(c,i){if(!c.hidden)at.push(i)});
    var key=JSON.stringify([at.map(function(i){return S.campuses[i].name}),S.settings]);if(key===macsKey)return;macsKey=key;
    var t=$('macs'),head=h('tr',{},h('th',{scope:'col',text:'Setting'})),body=h('tbody');t.textContent='';
    at.forEach(function(i){head.appendChild(h('th',{scope:'col',text:S.campuses[i].name}))});
    S.settings.forEach(function(r){
      var tr=h('tr',{},h('th',{scope:'row',text:r.name}));
      at.forEach(function(i){tr.appendChild(h('td',{text:r.cells[i]||'–'}))});body.appendChild(tr);
    });
    t.appendChild(h('thead',{},head));t.appendChild(body);
  }
  function people(r){
    $('allow').hidden=r.can_search;$('search').hidden=!r.can_search;
    var box=$('people');box.textContent='';
    r.people.forEach(function(p){
      var seen=p.owner?'Owner':p.seen?'Last signed in '+day(church(p.seen)):'Has not signed in yet';
      box.appendChild(h('div',{class:'item'},h('span',{class:'face','aria-hidden':'true',text:initials(p.name)}),h('span',{class:'who'},h('span',{text:p.name}),h('span',{class:'dim',text:seen})),
        p.me?null:h('button',{type:'button',class:'btn',text:'Remove','aria-label':'Remove '+p.name,on:function(){
          sure('Remove '+p.name+'?','They are signed out of this website straight away.','Remove',function(){api('/api/people',{action:'remove',id:p.id}).then(people).catch(fail)},this);
        }})));
    });
  }
  var typing=0;
  $('find').oninput=function(){clearTimeout(typing);typing=setTimeout(find,350)};
  function find(){
    var q=$('find').value.trim(),mine=++findAsk,box=$('found');
    if(q.length<2){box.textContent='';put($('findNote'),'');return}
    put($('findNote'),'Searching…');
    api('/api/find?q='+encodeURIComponent(q)).then(function(r){
      if(mine!==findAsk)return;
      box.textContent='';
      if(!r.can_search){$('allow').hidden=false;$('search').hidden=true;return}
      r.found.forEach(function(p){
        box.appendChild(h('div',{class:'item'},h('span',{class:'face','aria-hidden':'true',text:initials(p.name)}),h('span',{class:'who',text:p.name}),
          p.added?h('span',{class:'dim',text:'Can already sign in'}):h('button',{type:'button',class:'pill',text:'Add','aria-label':'Add '+p.name,on:function(){
            api('/api/people',{action:'add',id:p.id}).then(function(r){people(r);$('find').value='';find();put($('findNote'),p.name+' can sign in now. Give them this website’s address.')}).catch(fail);
          }})));
      });
      put($('findNote'),r.found.length?'':'No one in Planning Center matches that.');
    }).catch(function(e){if(mine===findAsk){box.textContent='';put($('findNote'),e.message)}});
  }

  // ---- getting around: the address says which page, so Back works ------------
  function areas(){return AREAS.filter(function(a){return a[0]!=='sign-ins'||S.owner})}
  function route(){
    var want=location.hash.slice(1)||'dashboard';
    if(want==='past'||want==='schedule'){side=want==='past'?'past':'upcoming';want='schedule'}
    if(areas().some(function(a){return a[0]===want})){area=want;want='settings'}
    if(['dashboard','schedule','viewers','settings'].indexOf(want)<0)want='dashboard';
    tab=want;unpick();close();
    ['dashboard','schedule','viewers','settings'].forEach(function(t){$(t).hidden=t!==tab});
    each('[data-tab]',function(b){b.setAttribute('aria-pressed',b.getAttribute('data-tab')===tab)});
    each('[data-side]',function(b){b.setAttribute('aria-pressed',b.getAttribute('data-side')===side)});
    $('upcoming').hidden=side!=='upcoming';$('past').hidden=side!=='past';
    var nav=$('side');nav.textContent='';
    areas().forEach(function(a){nav.appendChild(h('button',{type:'button',text:a[1],'aria-current':a[0]===area&&tab==='settings'?'page':null,on:function(){location.hash=a[0]}}))});
    each('[data-area]',function(e){e.hidden=e.getAttribute('data-area')!==area});
    put($('areaName'),AREAS.filter(function(a){return a[0]===area})[0][1]);
    render();
    if(tab==='schedule'&&side==='past')services();
    if(tab==='viewers')viewers();
    if(tab==='settings'&&area==='sign-ins')api('/api/people').then(people).catch(fail);
  }
  function render(){
    if(!S)return;
    put($('church'),S.church);$('church').hidden=!S.church;
    $('logo').hidden=!S.logo;$('brandName').hidden=S.logo;
    if(S.logo&&S.church)$('logo').alt=S.church;
    fillCampuses();dashboard();
    if(tab==='schedule')upcoming();
    if(tab==='settings'){campusList();macs()}
  }
  each('[data-tab]',function(b){b.onclick=function(){location.hash=b.getAttribute('data-tab')}});
  each('[data-side]',function(b){b.onclick=function(){location.hash=b.getAttribute('data-side')==='past'?'past':'schedule'}});
  $('schedCampus').onchange=function(){upcoming();if(side==='past')services()};
  $('days').onchange=services;$('viewCampus').onchange=viewers;$('weeks').onchange=viewers;
  function gear(on){
    var m=$('gearMenu');m.hidden=!on;$('gear').setAttribute('aria-expanded',on);
    if(!on)return;
    m.textContent='';
    areas().forEach(function(a){m.appendChild(h('button',{type:'button',role:'menuitem',text:a[1],on:function(){gear(false);location.hash=a[0]}}))});
    m.appendChild(h('hr'));
    m.appendChild(h('button',{type:'button',role:'menuitem',text:'Sign out',on:function(){api('/logout',{}).then(function(){location.href='/'}).catch(fail)}}));
  }
  $('gear').onclick=function(){if(S)gear($('gearMenu').hidden)};
  document.addEventListener('click',function(e){
    if(!$('gearMenu').hidden&&!e.target.closest('.gearBox'))gear(false);
    var m=$('pick');if(m&&!m.contains(e.target)&&!m.from.contains(e.target))unpick();
  },true);
  document.addEventListener('keydown',function(e){
    var m=$('pick')||($('gearMenu').hidden?null:$('gearMenu'));
    if(e.key==='Escape'){
      if($('pick')){var b=$('pick').from;unpick();b.focus()}
      else if(m){gear(false);$('gear').focus()}
      else close();
    }else if(m&&(e.key==='ArrowDown'||e.key==='ArrowUp')){
      e.preventDefault();
      var all=Array.prototype.slice.call(m.querySelectorAll('button')),i=all.indexOf(document.activeElement);
      all[(i+(e.key==='ArrowDown'?1:all.length-(i<0?0:1)))%all.length].focus();
    }else if(e.key==='Tab'&&!$('veil').hidden&&!m){  // stay inside the open dialog
      var f=$('dialog').querySelectorAll('button:not(:disabled),[tabindex]'),first=f[0],last=f[f.length-1];
      if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}
      else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
    }else if(e.key==='Tab')unpick();
  });
  window.addEventListener('hashchange',function(){if(S)route()});

  // ---- keeping up ---------------------------------------------------------
  function poll(){
    return api('/api/state').then(function(s){
      var first=!S;S=s;if(failed>2)note('');failed=0;
      if(first)route();else render();
    }).catch(function(e){if(++failed>2)note('Can’t reach the website right now. Trying again…')});
  }
  (function again(){
    (document.hidden&&S?Promise.resolve():poll()).then(function(){setTimeout(again,3000)});
  })();
  document.addEventListener('visibilitychange',function(){if(!document.hidden)poll()});
})();
"""
