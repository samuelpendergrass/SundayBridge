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
        def submit_final(self, uid, audio, cont=False):
            finals.append((uid, len(audio) / SR, cont))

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
    total = sum(d for _, d, _ in finals)
    assert 19 <= total <= 21, total  # nothing lost or duplicated
    assert all(d <= 7.3 for _, d, _ in finals), finals
    # every piece after a forced cut is marked as carrying on the same sentence
    assert [f[2] for f in finals] == [False] + [True] * (len(finals) - 1), finals
    # text with no sound under it ("Thank you." written over a quiet ending)
    speech = np.concatenate([loud() for _ in range(30)])               # 3.0 s of speech
    audio = np.concatenate([speech] + [quiet() for _ in range(10)])    # + 1.0 s quiet
    segs = [{"text": "Hello there my dear friend.", "start": 0.0, "end": 3.0},
            {"text": "Thank you.", "start": 3.1, "end": 3.9}]
    dropped = []
    kept = live.drop_silent_segments(audio, segs, -45.0, lambda t, r: dropped.append((t, r)))
    assert [k["text"] for k in kept] == ["Hello there my dear friend."], kept
    assert dropped and dropped[0][0] == "Thank you." and "no sound" in dropped[0][1], dropped
    # a soft real last word is kept (speech is there), and so is a short segment in loud audio
    soft = np.concatenate([speech, (rng.standard_normal(SR // 2) * 0.03).astype(np.float32)])
    segs2 = [{"text": "Hello there my dear friend", "start": 0.0, "end": 3.0},
             {"text": "you.", "start": 3.0, "end": 3.5}]
    assert len(live.drop_silent_segments(soft, segs2, -45.0)) == 2
    assert len(live.drop_silent_segments(audio, [{"text": "Short.", "start": 0.5, "end": 2.5}], -45.0)) == 1
    # a longer segment is never judged, even over silence
    segs3 = [{"text": "one two three four five six", "start": 3.1, "end": 3.9}]
    assert len(live.drop_silent_segments(audio, segs3, -45.0)) == 1
    # segments without times, or too short to judge, are kept
    assert len(live.drop_silent_segments(audio, [{"text": "Thank you."}], -45.0)) == 1
    assert len(live.drop_silent_segments(audio, [{"text": "Hm.", "start": 3.1, "end": 3.2}], -45.0)) == 1
    assert live.drop_silent_segments(audio[:SR // 4], segs, -45.0) == segs   # too little audio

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
    # a natural pause ends the sentence: the next line is not a continuation
    gap = [loud() for _ in range(30)] + [quiet() for _ in range(12)] + [loud() for _ in range(30)]
    finals.clear()
    live.run(iter(gap), args, Tx())
    assert [f[2] for f in finals] == [False, False], finals

    # the transcriber passes the mark on to the caption event
    got = []
    tx = live.Transcriber(lambda a: "hello", got.append)
    tx.submit_final(1, np.zeros(SR, dtype=np.float32), cont=True)
    tx.submit_final(2, np.zeros(SR, dtype=np.float32))
    tx.wait_idle()
    tx.close()
    assert [e.get("cont", False) for e in got] == [True, False], got

    print("ok", [round(d, 1) for _, d, _ in finals] or "")


if __name__ == "__main__":
    main()
