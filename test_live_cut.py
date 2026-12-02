#!/usr/bin/env python3
"""Checks that a forced cut lands on the quietest moment. Run: python test_live_cut.py"""
import types

import numpy as np

import live

SR = live.SR
rng = np.random.default_rng(1)


def loud():
    return (rng.standard_normal(SR // 10) * 0.1).astype(np.float32)


def quiet():
    return (rng.standard_normal(SR // 10) * 0.002).astype(np.float32)


def main():
    # 7.0 s of speech with a short dip (0.2 s) at 5.6 s: the cut should fall there
    chunks = [loud() for _ in range(70)]
    chunks[56] = quiet()
    chunks[57] = quiet()
    j = live.quietest_split(chunks, 2.5)
    assert 56 <= j <= 58, j

    # nothing quiet at all: still returns a valid index inside the window
    j = live.quietest_split([loud() for _ in range(70)], 2.5)
    assert j is not None and 70 - 26 <= j < 70, j

    # window disabled / too little audio
    assert live.quietest_split(chunks, 0) is None
    assert live.quietest_split(chunks[:3], 2.5) is None

    # the search never reaches back more than 40% of the audio
    j = live.quietest_split(chunks[:10] + [quiet()] + chunks[:9], 8.0)  # dip at 1.0 s of 2.0 s
    assert j is None or j >= 12 - 1, j  # window is 0.8 s of 2.0 s: the dip at 1.0 s is outside

    # end to end: 20 s of continuous speech with dips; max_utt 7 -> several cuts at dips
    src = []
    for i in range(200):
        src.append(quiet() if i in (52, 53, 118, 119, 184, 185) else loud())
    finals = []

    class Tx:
        def submit_final(self, uid, audio):
            finals.append((uid, len(audio) / SR))

        def submit_partial(self, uid, audio):
            pass

        def wait_idle(self):
            pass

    args = types.SimpleNamespace(threshold_db=-45.0, hangover=0.7, preroll=0.3,
                                 min_speech=0.2, max_utt=7.0, partial_every=999,
                                 cut_search=2.5)
    live.run(iter(src), args, Tx())
    assert len(finals) >= 3, finals
    assert [f[0] for f in finals] == sorted({f[0] for f in finals}), finals  # new id per piece
    total = sum(d for _, d in finals)
    assert 19 <= total <= 21, total  # nothing lost or duplicated
    assert all(d <= 7.3 for _, d in finals), finals
    # previous line as context for Whisper
    assert live.build_prompt("Hint.", "one two three four five", 1.0, 3) == "Hint. three four five"
    assert live.build_prompt("Hint.", "one two", 1.0, 30) == "Hint. one two"
    assert live.build_prompt("Hint.", "one two", 1.0, 0) == "Hint."          # off
    assert live.build_prompt("Hint.", "", 1.0, 30) == "Hint."               # nothing yet
    assert live.build_prompt("Hint.", "one two", 99.0, 30) == "Hint."       # too old
    assert live.build_prompt("", "one two", 1.0, 30) == "one two"

    # the transcriber tells the function about each finished line, not previews
    told = []

    class Fn:
        def __call__(self, audio):
            return "text"

        def remember(self, t):
            told.append(t)

    out = []
    tx = live.Transcriber(Fn(), out.append)
    tx.submit_partial(1, np.zeros(SR, dtype=np.float32))
    tx.wait_idle()
    assert told == [], told
    tx.submit_final(1, np.zeros(SR, dtype=np.float32))
    tx.wait_idle()
    tx.close()
    assert told == ["text"], told

    # bench_cuts.replay: the same pipeline over a (fake) file, one fresh function per run
    import bench_cuts
    live.file_source = lambda path, start, speed, stop=None: (c for c in src)
    seen = []

    class Fn2:
        def __call__(self, audio):
            seen.append(len(audio) / SR)
            return "line %d" % len(seen)

        def remember(self, t):
            pass

    lines = bench_cuts.replay("x.wav", 0, 20, {
        "threshold_db": -45.0, "hangover": 0.7, "preroll": 0.3, "min_speech": 0.2,
        "max_utt": 7.0, "cut_search": 2.5}, Fn2())
    assert lines == ["line %d" % (i + 1) for i in range(len(finals))], (lines, finals)
    print("ok", [round(d, 1) for _, d in finals])


if __name__ == "__main__":
    main()
