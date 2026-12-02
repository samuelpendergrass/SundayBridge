"""The viewer page splits long finished lines into short display lines (display only)."""
import shutil, subprocess, sys
import server

def run_js(body):
    h = server.VIEWER_HTML
    js = h[h.index("var MAXW=14"):h.index("function setLines")] + body
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.strip()

def main():
    if not shutil.which("node"):
        print("skipped (node not installed)"); return 0
    t = ("And so that's kind of set the stage for our time together tonight in such a great way. "
         "And I love the songs that Landon picked. It's a very... thick night related to God's goodness "
         "and related to our stories. So in just a few moments, I'm going to invite you can see some chairs behind me.")
    out = run_js("var t=%r;var l=splitLines(t);console.log(JSON.stringify(l));" % t)
    import json
    lines = json.loads(out)
    assert len(lines) >= 4, lines
    assert all(len(x.split()) <= 18 for x in lines), lines
    assert " ".join(lines) == t, "splitting must not change the words"
    assert run_js("console.log(splitLines('Jesus people are a testifying people.').length)") == "1"
    assert run_js("console.log(splitLines('').length)") == "0"
    print("viewer split ok"); return 0

if __name__ == "__main__":
    sys.exit(main())
