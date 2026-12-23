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
send({type:'final',id:5,seq:5,text:'They asked why he eats with those people?'});
send({type:'partial',id:6,text:'and their friends'});send({type:'partial',id:6,text:'and their friends'});
send({type:'final',id:6,seq:5,rejoin:true,text:'They asked why he eats with those people and their friends.'});
var again={rows:rowsText(document.getElementById('log').lastChild),n:document.getElementById('log').children.length};
send({type:'final',id:6,seq:5,rejoin:true,text:'They asked why he eats with those people and their friends.'});
again.same=again.n===document.getElementById('log').children.length&&again.rows===rowsText(document.getElementById('log').lastChild);
for(var i=0;i<14;i++)send({type:'final',id:10+i,seq:10+i,text:'Line number '+i+' of the long history that fills the screen well past the slot.'});
send({type:'partial',id:30,text:'still guessing here'});
setTimeout(function(){
  var curs=document.querySelectorAll('#log .ln.cur'),cur=curs[curs.length-1],bar=document.getElementById('bar');
  var c=cur.getBoundingClientRect(),b=bar.getBoundingClientRect();
  var ck=cur.parentNode,kids=ck.querySelectorAll('.ln'),k0=kids[0].getBoundingClientRect();
  out.push({cur_top:c.top,slot:window.innerHeight*0.75,bar_top:b.top,bar_h:b.height,bar_bottom:b.bottom,cur_h:c.height,cur_bottom:c.bottom,chunk_rows:kids.length,chunk_cur:ck.querySelectorAll('.ln.cur').length,chunk_top:k0.top,cur_total:document.querySelectorAll('#log .ln.cur').length,
    bar_opacity:getComputedStyle(bar).opacity,cur_text:cur.textContent,
    guess_top:document.getElementById('partial').getBoundingClientRect().top,
    guess_has_bar:!!document.querySelector('#partial .cur')});
  out.push(again);
  var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
},2500);
},50);
</script>"""
# reduced motion on: the page snaps to its position and skips animations, so the geometry can be measured
STUB = ("<script>window.EventSource=function(){window.__es=this;var s=this;setTimeout(function(){if(s.onopen)s.onopen()},0)};"
        "var _mm=window.matchMedia;window.matchMedia=function(q){return /reduce/.test(q)?{matches:true,addListener:function(){}}:_mm.call(window,q)};</script>"
        "<style>*{transition:none!important}</style>")


STUB_ANIM = ("<script>window.EventSource=function(){window.__es=this;var s=this;setTimeout(function(){if(s.onopen)s.onopen()},0)};</script>"
             "<style>*{transition:none!important}</style>")
ANIM_DRIVE = """<script>
setTimeout(function(){
var out=[];
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
function info(p){return {rows:p.querySelectorAll('.ln').length,anim:p.querySelectorAll('.ln.e').length,words:p.querySelectorAll('.w').length}}
var ps=function(){return document.querySelectorAll('#log p')};
send({type:'status',live:true});
var t1='one two three four five six seven eight';
send({type:'partial',id:1,text:t1});send({type:'partial',id:1,text:t1+' nine ten'});
out.push(info(ps()[0]));
var t2='next line starts here now going on for a good time';
send({type:'partial',id:2,text:t2});send({type:'partial',id:2,text:t2});
out.push(info(ps()[0]));
send({type:'final',id:1,seq:1,text:t1+' nine ten eleven twelve.'});
send({type:'final',id:2,seq:2,text:t2+' longer.'});
out.push({first:info(ps()[0]),second:info(ps()[1])});
var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
},50);
</script>"""


STABLE_DRIVE = """<script>
setTimeout(function(){
var out=[];
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
function texts(p){return Array.prototype.map.call(p.querySelectorAll('.ln'),function(l){return l.textContent})}
send({type:'status',live:true});
var w='one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen';
send({type:'partial',id:1,text:w});send({type:'partial',id:1,text:w});
var p=document.querySelector('#log p');
Array.prototype.forEach.call(p.querySelectorAll('.ln'),function(l){l.__mark=1});
out.push({rows:texts(p)});
// the final words a white row differently: the row is corrected in place, and the rest is added
send({type:'final',id:1,seq:1,text:'One two three FOR five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen.'});
out.push({rows:texts(p),marked:Array.prototype.filter.call(p.querySelectorAll('.ln'),function(l){return l.__mark}).length});
// status refreshes must not rebuild rows
send({type:'status',live:true});send({type:'status',live:true});
out.push({rows:texts(p),marked:Array.prototype.filter.call(p.querySelectorAll('.ln'),function(l){return l.__mark}).length});
// the bar covers exactly the newest batch, and the batch is the rows added by the final
var cur=document.querySelectorAll('#log .ln.cur'),bar=document.getElementById('bar').getBoundingClientRect();
var f=cur[0].getBoundingClientRect(),l=cur[cur.length-1].getBoundingClientRect();
out.push({cur:Array.prototype.map.call(cur,function(c){return c.textContent}),top_off:bar.top-f.top,bottom_off:bar.bottom-l.bottom});
var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
},50);
</script>"""


CUT_DRIVE = """<script>
setTimeout(function(){
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
send({type:'status',live:true,show_guess:false});
var w='one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen';
send({type:'partial',id:1,text:w});
var hidden=document.getElementById('partial').textContent;
send({type:'partial',id:1,text:w});
// the line is then cut after "eight": the second row of white words belongs to the next line
send({type:'final',id:1,seq:1,text:'One two three four five six seven eight.'});
send({type:'partial',id:2,text:'nine ten eleven'});
send({type:'final',id:2,seq:2,text:'Nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen.'});
var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify({hidden:hidden,
  text:Array.prototype.map.call(document.querySelectorAll('#log .ln'),function(l){return l.textContent}).join(' ')});
document.body.appendChild(pre);
},50);
</script>"""


EARLY_DRIVE = """<script>
setTimeout(function(){
var out=[];
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
function rows(){return Array.prototype.map.call(document.querySelectorAll('#log .ln'),function(l){return l.textContent})}
send({type:'status',live:true,show_guess:false,row_words:5,early_rows:true});
send({type:'partial',id:1,text:'one two three four five six'});out.push(rows());
send({type:'partial',id:1,text:'one two three four five six seven'});out.push(rows());
var first=document.querySelector('#log .ln');
send({type:'partial',id:1,text:'one two three four five six seven eight nine ten eleven twelve'});out.push(rows());
send({type:'partial',id:1,text:'one two three four'});out.push(rows());
out.push(document.querySelector('#log .ln')===first);
send({type:'final',id:1,seq:1,text:'One two tree four five, six seven eight nine ten eleven.'});out.push(rows());
send({type:'clear'});
// made-up speech, misheard at random in the previews and cut at random: what ends up on screen is always the finished text
var seed=7,said=[],n=0,id=100,seq=2,shown=[];
function rnd(k){seed=(seed*1103515245+12345)%2147483648;return Math.floor(seed/65536)%k}
// some words are misheard now and then, and every 13th the same way in every preview of the line
function misheard(w){return w.map(function(x){return +x.slice(1)%13===0?'same':rnd(12)?x:'wrong'+rnd(9)}).join(' ')}
[true,false].forEach(function(sooner){
send({type:'clear'});said=[];
send({type:'status',live:true,show_guess:false,row_words:5,early_rows:sooner});
for(var line=0;line<200;line++,id++){
  var len=6+rnd(16),over=rnd(3)?0:rnd(7),w=[];
  for(var i=0;i<len+over;i++)w.push('w'+(n+i));
  for(var h=3+rnd(5);h<=len+over;h+=3+rnd(6))send({type:'partial',id:id,text:misheard(w.slice(0,h))});
  if(over)send({type:'partial',id:id,text:misheard(w)});
  var fin=w.slice(0,len);said=said.concat(fin);n+=len;
  send({type:'final',id:id,seq:seq++,text:fin.join(' ')});
}
shown.push({said:said.join(' '),shown:rows().join(' ')});
});
var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify({steps:out,ways:shown});
document.body.appendChild(pre);
},50);
</script>"""


ES_DRIVE = """<script>
setTimeout(function(){
var out=[];
function snap(){out.push({log:Array.prototype.map.call(document.querySelectorAll('#log p'),function(p){return p.className+'|'+p.textContent+'|'+p.style.display}),guess:document.getElementById('partial').textContent})}
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
send({type:'status',live:true,translate:true});
send({type:'partial',id:1,text:'hello there'});snap();
send({type:'final',id:1,seq:1,text:'Hello there everyone today.'});snap();
send({type:'translation',keys:[1],seq:1,text:'Hola a todos hoy.'});snap();
send({type:'status',live:true,translate:true,show_guess_es:false});
send({type:'partial',id:2,text:'and more'});snap();
send({type:'status',live:true,translate:true,spanish_breaks:'rows'});
var en='This morning we are going to read from the first chapter of John, where the light shines.';
send({type:'final',id:3,seq:3,text:en});
var count=function(){var p=document.querySelectorAll('#log p');return Array.prototype.map.call(p[p.length-1].children,function(d){return d.textContent})};
send({type:'translation',keys:[3],seq:3,text:'Esta ma\u00f1ana vamos a leer del primer cap\u00edtulo de Juan, donde la luz brilla en las tinieblas.'});
var matched=count();
send({type:'status',live:true,translate:true,spanish_breaks:'natural'});
out.push({matched:matched,natural:count()});
var all=function(){return document.querySelectorAll('#log p')};
send({type:'final',id:4,seq:4,text:'A line whose Spanish never comes.'});
setTimeout(function(){
  var p=all()[all().length-1];
  out.push({late:p.className+'|'+p.textContent+'|'+p.style.display,guess:document.getElementById('partial').textContent});
  send({type:'final',id:5,seq:5,text:'we begin'});
  send({type:'translation',keys:[5],seq:5,text:'Uno dos tres cuatro cinco seis siete ocho.'});
  var q=all()[all().length-1],first=q.children[0];
  send({type:'final',id:6,seq:6,text:'and go on.',cont:true});
  send({type:'translation',keys:[5,6],seq:5,text:'Uno dos tres cuatro cinco seis siete ocho. Nueve diez once.'});
  out.push({same:q.children[0]===first,rows:Array.prototype.map.call(q.children,function(d){return d.textContent}),batches:Array.prototype.map.call(q.children,function(d){return +d.dataset.b}),shown:q.style.display});
  var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
},3700);
},50);
</script>"""


TRIM_DRIVE = """<script>
setTimeout(function(){
var slid=[],real=Element.prototype.animate,main=document.querySelector('main');
Element.prototype.animate=function(k){if(this===main)slid.push(parseFloat(k[0].transform.slice(11)));return real.apply(this,arguments)};
function send(o){window.__es.onmessage({data:JSON.stringify(o)})}
function slides(o){main.getAnimations().forEach(function(a){a.cancel()});slid.length=0;send(o);return slid.slice()}
send({type:'status',live:true,translate:true});
var out=[];
// Spanish, past 400 lines: a line still waiting for its Spanish must not move the page, and the
// Spanish arriving must only ever slide it up
for(var i=1;i<=406;i++){
  var heard=slides({type:'final',id:i,seq:i,text:'x'});
  var came=slides({type:'translation',keys:[i],seq:i,text:i%3?'Vino a los que eran suyos. Los suyos no lo recibieron.':'Dios les dio.'});
  if(i>400)out.push({heard:heard,came:came,kept:document.querySelectorAll('#log p').length});
}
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
    assert s[1] == {"log": [], "guess": "so in just a few moments"}, s[1]   # two agree, but the row is still open: all guess
    assert s[2] == {"log": [], "guess": "so in just a few moments I am / going"}, s[2]
    assert s[3]["log"] == s[2]["log"], s[3]                                # a disagreement never shrinks it
    assert s[4]["log"] == ["So in just a few moments, / I'm going to invite you."] and s[4]["guess"] == "", s[4]
    assert s[5]["log"] == s[4]["log"], s[5]                                # a late preview of a posted line is ignored
    assert len(s[6]["log"]) == 1 and s[6]["guess"] == "and then we will", s[6]
    assert s[7]["log"] == s[4]["log"] and s[7]["guess"] == "", s[7]        # an empty final removes only its preview
    assert len(s[8]["log"]) == 2 and s[8]["log"][1].startswith("No preview"), s[8]
    g = s[9]
    assert abs(g["cur_top"] - g["slot"]) <= 2, g                           # the current row settles at the slot
    assert g["chunk_rows"] >= 2 and g["chunk_cur"] == g["chunk_rows"] and g["cur_total"] == g["chunk_rows"], g   # the whole newest line is white, nothing else
    assert abs(g["bar_top"] - g["chunk_top"]) <= 2 and abs(g["bar_bottom"] - g["cur_bottom"]) <= 2, g   # the bar spans every row of it
    assert g["bar_opacity"] == "1" and g["cur_text"].startswith("that fills"), g
    assert g["guess_top"] > g["slot"] and not g["guess_has_bar"], g        # guesses sit below, never with a bar
    a = s[10]   # the last words of a line that was cut are put into that line, and leave no line of their own
    assert a["rows"].replace(" / ", " ") == "They asked why he eats with those people and their friends." and a["same"], a
    assert a["n"] == 3, a
    # Spanish: dots while speaking, English dimmed until the Spanish arrives, then the Spanish
    h2 = server.VIEWER_HTML.replace("<script>", STUB.replace("<script>", "<script>localStorage.setItem('lang','es');", 1) + "<script>", 1).replace("</body>", ES_DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "es.html")
        open(path, "w", encoding="utf-8").write(h2)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=430,880",
                              "--virtual-time-budget=9000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the Spanish page did not run: " + dom[-300:]
    e = json.loads(html.unescape(m.group(1)))
    assert e[0]["guess"] == "\u2026" and e[0]["log"] == [], e[0]
    # no English first: the line is held back, with the "\u2026" standing in, until the Spanish is here
    assert e[1]["log"] == ["||none"] and e[1]["guess"] == "\u2026", e[1]
    assert e[2]["guess"] == "", e[2]
    assert e[2]["log"][0].startswith("|Hola a todos hoy."), e[2]
    assert e[3]["guess"] == "", e[3]   # the Spanish "…" has its own setting
    m = e[4]  # "Match English rows": as many rows as the English, no words lost, and back again
    assert len(m["matched"]) == 3 != len(m["natural"]), m   # the English of this line makes 3 rows
    assert " ".join(m["matched"]) == " ".join(m["natural"]) and m["matched"] != m["natural"], m
    assert e[5] == {"late": "wait|A line whose Spanish never comes.|", "guess": ""}, e[5]
    assert e[6]["same"] and e[6]["shown"] == "" and len(e[6]["rows"]) == 2 and e[6]["batches"][1] > e[6]["batches"][0], e[6]   # old rows stay, new ones rise
    # A white row is only changed by a finished line that differs: refreshes leave rows alone, and the bar
    # covers exactly the newest batch of rows
    h4 = server.VIEWER_HTML.replace("<script>", STUB + "<script>", 1).replace("</body>", STABLE_DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "stable.html")
        open(path, "w", encoding="utf-8").write(h4)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=430,880",
                              "--virtual-time-budget=4000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the stability page did not run: " + dom[-300:]
    q = json.loads(html.unescape(m.group(1)))
    first = q[0]["rows"]
    assert len(first) >= 1 and first[0].startswith("one two three four five six seven eight"), q[0]
    assert " ".join(q[1]["rows"]) == ("One two three FOR five six seven eight nine ten eleven twelve thirteen fourteen "
                                          "fifteen sixteen."), q[1]   # the finished line always wins
    assert len(q[1]["rows"]) >= len(first) and q[1]["rows"][-1].endswith("sixteen."), q[1]   # the rest was added
    assert q[2] == {"rows": q[1]["rows"], "marked": q[1]["marked"]}, q[2]                  # refreshes rebuild nothing
    assert q[3]["cur"] == q[1]["rows"], q[3]                                       # the bar covers every white row of the line
    assert abs(q[3]["top_off"]) <= 2 and abs(q[3]["bottom_off"]) <= 2, q[3]            # and sits exactly on it
    # Guesses hidden, and words that turned white past the cut are not written again by the next line
    h5 = server.VIEWER_HTML.replace("<script>", STUB + "<script>", 1).replace("</body>", CUT_DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "cut.html")
        open(path, "w", encoding="utf-8").write(h5)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=430,880",
                              "--virtual-time-budget=4000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the cut page did not run: " + dom[-300:]
    c = json.loads(html.unescape(m.group(1)))
    assert c["hidden"] == "", c
    got = [w.strip(".").lower() for w in c["text"].split()]
    assert got == ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                   "fifteen sixteen seventeen eighteen").split(), c
    # "Show rows sooner": a full row shows after one preview, less the last two words, and is corrected in place
    h7 = server.VIEWER_HTML.replace("<script>", STUB + "<script>", 1).replace("</body>", EARLY_DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "early.html")
        open(path, "w", encoding="utf-8").write(h7)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=430,880",
                              "--virtual-time-budget=4000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the early rows page did not run: " + dom[-300:]
    r = json.loads(html.unescape(m.group(1)))
    one, two = "one two three four five", "six seven eight nine ten"
    assert r["steps"][:5] == [[], [one], [one, two], [one, two], True], r["steps"]
    assert " ".join(r["steps"][5]) == "One two tree four five, six seven eight nine ten eleven.", r["steps"][5]
    for way in r["ways"]:   # with the setting on, and off
        wrong = [(a, b) for a, b in zip(way["shown"].split(), way["said"].split()) if a != b]
        assert way["shown"] == way["said"], (len(wrong), wrong[:5])
    # Animation (reduced motion off): a new row rises in as one block, and an older line never animates
    h3 = server.VIEWER_HTML.replace("<script>", STUB_ANIM + "<script>", 1).replace("</body>", ANIM_DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "anim.html")
        open(path, "w", encoding="utf-8").write(h3)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=430,880",
                              "--virtual-time-budget=4000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=90).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the animation page did not run: " + dom[-300:]
    a = json.loads(html.unescape(m.group(1)))
    assert a[0] == {"rows": 1, "anim": 1, "words": 0}, a[0]                # a finished row rises in whole, with no per-word spans
    assert a[1] == {"rows": 1, "anim": 1, "words": 0}, a[1]                # a later line starts; the first one is left alone
    assert a[2]["first"] == {"rows": 2, "anim": 1, "words": 0}, a[2]       # its final text arrives late: the new row appears, no animation
    assert a[2]["second"] == {"rows": 2, "anim": 2, "words": 0}, a[2]      # the newest line still rises in, row by row together
    # A long service: dropping the oldest line does not shift the page
    es = STUB_ANIM.replace("<script>", "<script>localStorage.setItem('lang','es');", 1)
    h6 = server.VIEWER_HTML.replace("<script>", es + "<script>", 1).replace("</body>", TRIM_DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "trim.html")
        open(path, "w", encoding="utf-8").write(h6)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--window-size=430,880",
                              "--virtual-time-budget=8000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=180).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the long page did not run: " + dom[-300:]
    long = json.loads(html.unescape(m.group(1)))
    for t in long:
        assert t["kept"] == 400 and all(abs(d) <= 2 for d in t["heard"]), t
        assert t["came"] and all(d > 0 for d in t["came"]), t
    print("viewer flow ok"); return 0


if __name__ == "__main__":
    sys.exit(main())
