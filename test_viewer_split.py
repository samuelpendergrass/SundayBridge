"""The phone page cuts text into short rows, left to right, so finished rows never change as a line grows."""
import json, shutil, subprocess, sys
import server

def run_js(body):
    h = server.VIEWER_HTML
    js = h[h.index("var MAXW="):h.index("// A batch is a set of rows")] + body
    return subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.strip()

def main():
    if not shutil.which("node"):
        print("skipped (node not installed)"); return 0
    t = ("And so that's kind of set the stage for our time together tonight in such a great way. "
         "And I love the songs that Landon picked. It's a very... thick night related to God's goodness "
         "and related to our stories. So in just a few moments, I'm going to invite you can see some chairs behind me.")
    rows = json.loads(run_js("console.log(JSON.stringify(rowsOf(%s.split(' '),true)))" % json.dumps(t)))
    assert len(rows) >= 6, rows
    assert all(len(r) <= 8 for r in rows), rows
    assert " ".join(w for r in rows for w in r) == t, "cutting must not change the words"
    # growing text: every row but the last stays exactly as it was
    words = t.split(" ")
    prev = None
    for n in range(1, len(words) + 1):
        cur = json.loads(run_js("console.log(JSON.stringify(rowsOf(%s,false)))" % json.dumps(words[:n])))
        if prev is not None:
            assert cur[:len(prev) - 1] == prev[:-1], (n, prev, cur)
            assert cur[len(prev) - 1][:len(prev[-1])] == prev[-1] or len(cur) > len(prev), (n, prev, cur)
        prev = cur
    assert run_js("console.log(rowsOf([],true).length)") == "0"
    # "English row length": the same words in shorter or longer rows; Spanish is cut as before
    short, spanish = json.loads(run_js(
        "enWords=5;var w=%s.split(' ');console.log(JSON.stringify([rowsOf(w,true),rowsOf(w,true,true)]))" % json.dumps(t)))
    assert all(len(r) <= 6 for r in short) and len(short) > len(rows), short
    assert " ".join(w for r in short for w in r) == t and spanish == rows, (short, spanish)
    counts = []
    for n in range(3, 11):
        cut = json.loads(run_js("enWords=%d;console.log(JSON.stringify(rowsOf(%s.split(' '),true)))" % (n, json.dumps(t))))
        assert " ".join(w for r in cut for w in r) == t and max(map(len, cut)) <= n + 3, (n, cut)
        counts.append(len(cut))
    assert counts == sorted(counts, reverse=True) and counts[0] > counts[-1], counts
    # a Mac that had "Short rows for English" on keeps rows of 5
    import os, tempfile
    path = os.path.join(tempfile.mkdtemp(), "settings.json")
    for saved, words in (({"short_rows": True}, 5), ({"short_rows": False}, 8), ({}, 8),
                         ({"short_rows": True, "row_words": 7}, 7)):
        with open(path, "w") as f:
            json.dump(saved, f)
        assert server.Settings(path).d["row_words"] == words, saved
    print("viewer split ok"); return 0

if __name__ == "__main__":
    sys.exit(main())
