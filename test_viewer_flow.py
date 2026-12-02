"""
The phone page shows the line being spoken only once two previews agree on the words, lets it grow
but never shrink, confirms it in place with the final text, and drops it only if the final is empty.
Runs the real page in headless Chrome with a scripted event stream. Skipped without Chrome.
Run: python test_viewer_flow.py
"""
import html, json, os, re, shutil, subprocess, sys, tempfile
import server

DRIVE = """<script>
setTimeout(function(){
var out=[];function snap(){out.push(Array.prototype.map.call(document.getElementById('log').children,function(p){return p.className.replace(/\\bnow\\b/,'').trim()+'|'+(p.children.length?Array.prototype.map.call(p.children,function(c){return c.textContent}).join(' '):p.textContent)}))}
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
var pre=document.createElement('pre');pre.id='res';pre.textContent=JSON.stringify(out);document.body.appendChild(pre);
},50);
</script>"""
STUB = "<script>window.EventSource=function(){window.__es=this;var s=this;setTimeout(function(){if(s.onopen)s.onopen()},0)};</script>"


def main():
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
    if not chrome:
        print("skipped (no Chrome)"); return 0
    h = server.VIEWER_HTML.replace("<script>", STUB + "<script>", 1).replace("</body>", DRIVE + "</body>", 1)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "page.html")
        open(path, "w", encoding="utf-8").write(h)
        dom = subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu",
                              "--virtual-time-budget=3000", "--dump-dom", "file://" + path],
                             capture_output=True, text=True, timeout=60).stdout
    m = re.search(r'<pre id="res">(.*?)</pre>', dom, re.S)
    assert m, "the page did not run: " + dom[-300:]
    s = json.loads(html.unescape(m.group(1)))
    assert s[0] == [], s[0]                                           # the first preview only seeds
    assert s[1] == ["prov|so in just"], s[1]                          # two previews agree: shown
    assert s[2] == ["prov|so in just a few moments"], s[2]            # it grows
    assert s[3] == s[2], s[3]                                         # a disagreement does not shrink it
    assert len(s[4]) == 1 and s[4][0].startswith("|So in just a few moments"), s[4]   # final: same line, confirmed
    assert s[5] == s[4], s[5]                                         # a late preview of a posted line is ignored
    assert len(s[6]) == 2 and s[6][1].startswith("prov|and then"), s[6]   # next line starts below it
    assert s[7] == s[4], s[7]                                         # an empty final removes only its preview
    assert len(s[8]) == 2 and s[8][1].startswith("|No preview"), s[8]
    print("viewer flow ok"); return 0


if __name__ == "__main__":
    sys.exit(main())
