"""
The phone page: words two previews agree on are confirmed (white, growing, never shrinking) and the rest are
guesses (purple, below, no bar). The final confirms the line in place; an empty final removes it. The newest
confirmed row settles at a fixed spot and the bar sits exactly on it. Runs the real page in headless Chrome
with a scripted event stream. Skipped without Chrome.   Run: python test_viewer_flow.py
"""
import html, json, os, re, shutil, subprocess, sys, tempfile
import server

DRIVE = """<script>
setTimeout(function(){
var out=[];
function rowsText(p){return Array.prototype.map.call(p.querySelectorAll('.ln'),function(l){return l.textContent}).join(' / ')}
function snap(){out.push({log:Array.prototype.map.call(document.getElementById('log').children,rowsText),
  guess:Array.prototype.map.call(document.getElementById('partial').children,function(l){return l.textContent}).join(' / ')})}
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
send({type:'status',live:true});
send({type:'partial',id:1,text:'so in just'});snap();
send({type:'partial',id:1,text:'so in just a few moments'});snap();
send({type:'partial',id:1,text:'so in just a few moments I am going'});snap();
send({type:'partial',id:1,text:'so on just a few moments'});snap();
send({type:'final',id:1,seq:1,text:"So in just a few moments, I'm going to invite you."});snap();
send({type:'partial',id:1,text:'so in just a few'});snap();
send({type:'partial',id:2,text:'and then'});send({type:'partial',id:2,text:'and then we will'});snap();
send({type:'final',id:2,seq:2,text:''});snap();
send({type:'final',id:3,seq:2,text:'No preview was shown for this one at all today.'});snap();
for(var i=0;i<14;i++)send({type:'final',id:10+i,seq:10+i,text:'Line number '+i+' of the long history that fills the screen well past the slot.'});
send({type:'partial',id:30,text:'still guessing here'});
setTimeout(function(){
  var cur=document.querySelector('#log .ln.cur'),bar=document.getElementById('bar');
  var c=cur.getBoundingClientRect(),b=bar.getBoundingClientRect();
  out.push({cur_top:c.top,slot:window.innerHeight*0.56,bar_top:b.top,bar_h:b.height,cur_h:c.height,
    bar_opacity:getComputedStyle(bar).opacity,cur_text:cur.textContent,
    guess_top:document.getElementById('partial').getBoundingClientRect().top,
    guess_has_bar:!!document.querySelector('#partial .cur')});
  var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
},2500);
},50);
</script>"""
# reduced motion on: the page snaps to its position and skips animations, so the geometry can be measured
STUB = ("<script>window.EventSource=function(){window.__es=this;var s=this;setTimeout(function(){if(s.onopen)s.onopen()},0)};"
        "var _mm=window.matchMedia;window.matchMedia=function(q){return /reduce/.test(q)?{matches:true,addListener:function(){}}:_mm.call(window,q)};</script>"
        "<style>*{transition:none!important}</style>")


ES_DRIVE = """<script>
setTimeout(function(){
var out=[];
function snap(){out.push({log:Array.prototype.map.call(document.querySelectorAll('#log p'),function(p){return p.className+'|'+p.textContent+'|'+p.style.display}),guess:document.getElementById('partial').textContent})}
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
send({type:'status',live:true,translate:true});
send({type:'partial',id:1,text:'hello there'});snap();
send({type:'final',id:1,seq:1,text:'Hello there everyone today.'});snap();
send({type:'translation',keys:[1],seq:1,text:'Hola a todos hoy.'});snap();
var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
},50);
</script>"""


def main():
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        print("skipped (no Chrome)"); return 0
    h = server.VIEWER_HTML.replace("<script>", STUB + "<script>", 1).replace("</body>", DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "page.html")
        open(path, "w", encoding="utf-8").write(h)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu",
                              "--window-size=430,880", "--virtual-time-budget=8000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the page did not run: " + dom[-300:]
    s = json.loads(html.unescape(m.group(1)))
    assert s[0] == {"log": [], "guess": "so in just"}, s[0]                 # a first preview is only a guess
    assert s[1] == {"log": ["so in just"], "guess": "a few moments"}, s[1]  # two agree: confirmed, the rest guessed
    assert s[2] == {"log": ["so in just a few moments"], "guess": "I am going"}, s[2]
    assert s[3]["log"] == s[2]["log"], s[3]                                # a disagreement never shrinks it
    assert s[4]["log"] == ["So in just a few moments, / I'm going to invite you."] and s[4]["guess"] == "", s[4]
    assert s[5]["log"] == s[4]["log"], s[5]                                # a late preview of a posted line is ignored
    assert s[6]["log"][1] == "and then" and s[6]["guess"] == "we will", s[6]
    assert s[7]["log"] == s[4]["log"] and s[7]["guess"] == "", s[7]        # an empty final removes only its preview
    assert len(s[8]["log"]) == 2 and s[8]["log"][1].startswith("No preview"), s[8]
    g = s[9]
    assert abs(g["cur_top"] - g["slot"]) <= 2, g                           # the current row settles at the slot
    assert abs(g["bar_top"] - g["slot"]) <= 2 and abs(g["bar_h"] - g["cur_h"]) <= 2, g   # the bar is on it
    assert g["bar_opacity"] == "1" and g["cur_text"].startswith("that fills"), g
    assert g["guess_top"] > g["slot"] and not g["guess_has_bar"], g        # guesses sit below, never with a bar
    # Spanish: dots while speaking, English dimmed until the Spanish arrives, then the Spanish
    h2 = server.VIEWER_HTML.replace("<script>", STUB.replace("<script>", "<script>localStorage.setItem('lang','es');", 1) + "<script>", 1).replace("</body>", ES_DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "es.html")
        open(path, "w", encoding="utf-8").write(h2)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=430,880",
                              "--virtual-time-budget=4000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the Spanish page did not run: " + dom[-300:]
    e = json.loads(html.unescape(m.group(1)))
    assert e[0]["guess"] == "\u2026" and e[0]["log"] == [], e[0]
    assert e[1]["log"][0].startswith("wait|Hello there everyone today.") and e[1]["guess"] == "", e[1]
    assert e[2]["log"][0].startswith("|Hola a todos hoy."), e[2]
    print("viewer flow ok"); return 0


if __name__ == "__main__":
    sys.exit(main())
