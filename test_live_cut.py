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


def check_head_start():
    """A pause starts the transcription early; if the line ends there, that result is used, not a second run."""
    ran, out, dropped = [], [], []

    def fn(audio):
        ran.append(audio)
        tx.held.append((f"noise {len(ran)}", "why")) if tx.kind == "ahead" else None
        return f"text {len(ran)}"

    tx = live.Transcriber(fn, out.append)
    tx.on_held = lambda *a: dropped.append(a)
    sent = []
    final = tx.submit_final
    tx.submit_final = lambda uid, audio, cont=False: (tx.wait_idle(), sent.append(audio), final(uid, audio, cont))
    ahead = tx.submit_ahead
    tx.submit_ahead = lambda uid, audio: (ahead(uid, audio), tx.wait_idle())
    args = types.SimpleNamespace(threshold_db=-45.0, hangover=0.7, preroll=0.3, min_speech=0.2,
                                 max_utt=7.0, partial_every=999, cut_search=2.5)
    # speech, a 0.4 s breath, more speech, then a pause that ends the line
    src = [loud()] * 20 + [quiet()] * 4 + [loud()] * 15 + [quiet()] * 12
    live.run(iter(src), args, tx)
    tx.close()
    assert len(sent) == 1 and len(ran) == 2, (len(sent), len(ran))    # the breath, the end; no third run
    assert np.array_equal(ran[1], sent[0])                            # exactly the audio of the finished line
    assert [e["text"] for e in out if e["type"] == "final"] == ["text 2"], out
    assert [e["text"] for e in out if e["type"] == "partial"] == ["text 1", "text 2"], out
    assert dropped == [("noise 2", "why")], dropped                   # only what the finished line lost

    # other audio, or another line, is transcribed again
    tx = live.Transcriber(lambda a: str(len(a)), out.append)
    for uid, n in ((1, 9000), (2, 8000)):
        out.clear()
        tx.submit_ahead(1, np.zeros(8000, dtype=np.float32))
        tx.wait_idle()
        tx.submit_final(uid, np.ones(n, dtype=np.float32))
        tx.wait_idle()
        assert out[-1]["text"] == str(n) and tx.ahead is None, out
    tx.close()


def check_preview_pace():
    """Previews come less often while the Spanish is waiting, and none starts during a pause."""
    now = [0.0]
    real, live.time = live.time, types.SimpleNamespace(time=lambda: now[0])
    try:
        def previews(waiting, chunks):
            at = []

            class T:
                def submit_final(self, uid, audio, cont=False):
                    pass

                def submit_partial(self, uid, audio):
                    at.append(round(now[0], 1))

                def wait_idle(self):
                    pass

            def src():
                for c in chunks:
                    now[0] += 0.1
                    yield c
            now[0] = 0.0
            live.run(src(), types.SimpleNamespace(
                threshold_db=-45.0, hangover=0.7, preroll=0.3, min_speech=0.2, max_utt=30.0,
                partial_every=1.5, cut_search=2.5, previews_yield=lambda: waiting), T())
            return at
        talk = [loud()] * 100
        assert len(previews(False, talk)) == 6 and len(previews(True, talk)) == 3
        assert all(t < 1.65 or t > 2.25 for t in previews(False, [loud()] * 16 + [quiet()] * 6 + [loud()] * 30))
    finally:
        live.time = real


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
    # a steady band: no pause ever comes, so lines run to the limit. With band_max_utt they are cut shorter.
    got = []

    class BandTx:
        def submit_final(self, uid, audio, cont=False):
            got.append(len(audio) / SR)

        def submit_partial(self, uid, audio):
            pass

        def wait_idle(self):
            pass

    def run_band(src_chunks, band_max):
        got.clear()
        a = types.SimpleNamespace(threshold_db=-45.0, hangover=0.7, preroll=0.3, min_speech=0.2,
                                  max_utt=7.0, partial_every=999, cut_search=2.5, cut_grace=2.0,
                                  band_max_utt=band_max, band_gap_db=6.0, band_min_level_db=-32.0)
        live.run(iter(src_chunks), a, BandTx())
        return list(got)

    def tone(k):
        return (0.1 * np.sin(2 * np.pi * 220 * (np.arange(SR // 10) + k * (SR // 10)) / SR)
                + rng.standard_normal(SR // 10) * 0.005).astype(np.float32)
    band_src = [tone(k) for k in range(300)]           # 30 s, steady, about -23 dB, no dips
    long_lines, short_lines = run_band(band_src, 0.0), run_band(band_src, 4.0)
    assert max(long_lines) > 8.0, long_lines            # without it: 7 s plus the wait for a pause
    assert max(short_lines) <= 5.6, short_lines         # with it: about 4 s plus a short wait
    assert abs(sum(short_lines) - 30) < 1.0, short_lines  # nothing lost
    # speech with dips is not a band: its lines still run to the normal limit
    spoken = [quiet() if i % 7 == 6 else loud() for i in range(120)]   # 12 s of words, single 0.1 s dips
    assert run_band(spoken, 4.0)[0] >= 6.9, "speech was treated as a band"

    # a real pause is two quiet chunks in a row; one quiet chunk (a consonant) is not
    one = [loud() for _ in range(70)]
    one[56] = quiet()
    assert live.pause_split(one, 2.5, -45.0) is None
    two = list(one)
    two[60], two[61] = quiet(), quiet()
    j = live.pause_split(two, 2.5, -45.0)
    assert j == 61, j                       # head ends with the first quiet chunk, tail begins with the second
    assert live.pause_split(two, 0, -45.0) is None
    assert live.pause_split(two[:5], 2.5, -45.0) is None

    def replay_lines(chunks, **kw):
        out = []

        class T:
            def submit_final(self, uid, audio, cont=False):
                out.append((round(len(audio) / SR, 1), cont))

            def submit_partial(self, uid, audio):
                pass

            def wait_idle(self):
                pass

        a = types.SimpleNamespace(threshold_db=-45.0, hangover=0.7, preroll=0.3,
                                  min_speech=0.2, max_utt=7.0, partial_every=999,
                                  cut_search=2.5, **kw)
        live.run(iter(chunks), a, T())
        return out

    # 14 s of speech: single-chunk dips (consonants) at 5.5 s and 6.5 s, a real pause at 8.0 s.
    # The cut must wait for the real pause, not land on a dip.
    sp = [loud() for _ in range(140)]
    sp[55] = sp[65] = quiet()
    sp[80] = sp[81] = quiet()
    got = replay_lines(sp, cut_grace=2.0)
    assert got[0][0] == 8.1, got            # first line ends at the pause (8.0 s + one quiet chunk)
    assert got[0][1] is False and all(c for _, c in got[1:]), got
    # with no grace it cuts at the limit, at the quietest dip it can find
    got0 = replay_lines(sp, cut_grace=0.0)
    assert got0[0][0] <= 7.1, got0
    # no real pause within the grace period: falls back to the quietest chunk (at limit+grace)
    flat = [loud() for _ in range(140)]
    flat[70] = quiet()
    gotf = replay_lines(flat, cut_grace=2.0)
    assert gotf[0][0] == 7.1 and gotf[1][0] == 6.9, gotf     # the lone dip is the best it can do
    assert abs(sum(d for d, _ in gotf) - 14.0) < 0.5, gotf   # nothing lost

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

    # a pause right at the length limit: the cut leaves only silence, which is not transcribed
    one_line = replay_lines([loud() for _ in range(65)] + [quiet() for _ in range(25)])
    assert len(one_line) == 1, one_line

    # words added over silence: the real case from a recording ("...the lives" + pause -> "of Jesus")
    def word(t, a, b, p):
        return {"word": " " + t, "start": a, "end": b, "probability": p}

    audio = np.concatenate([loud() for _ in range(29)] + [quiet() for _ in range(5)])
    heard = [word("to", 0, .14, .68), word("change", .14, .92, 1), word("the", .92, 1.76, 1),
             word("lives", 1.76, 2.58, 1), word("of", 2.58, 2.88, .54), word("Jesus.", 2.9, 3.18, .05)]
    seg = [{"text": "to change the lives of Jesus.", "start": 0, "end": 3.18, "words": heard}]
    gone = []
    out = live.trim_added_words(audio, seg, -45.0, lambda: " To change the lives.", lambda t, r: gone.append(t))
    assert [o["text"] for o in out] == ["to change the lives"] and gone == ["of Jesus."], (out, gone)
    # a second pass that differs elsewhere only costs the word over silence
    out = live.trim_added_words(audio, seg, -45.0, lambda: "something else entirely")
    assert out[0]["text"] == "to change the lives of", out
    # an unsure word WITH sound under it is real: kept, and no second pass is made
    def never():
        raise AssertionError("second pass not needed")

    real = [{"text": "around us.", "words": [word("around", 0, .6, .08), word("us.", .6, 1.1, 1)]}]
    assert live.trim_added_words(audio, real, -45.0, never) == real
    low_end = [{"text": "us.", "words": [word("us.", 1.0, 1.6, .08)]}]
    assert live.trim_added_words(audio, low_end, -45.0, never) == low_end
    # a sure word is kept even over silence; segments without word times are left alone
    sure = [{"text": "Amen.", "words": [word("Amen.", 3.0, 3.3, .9)]}]
    assert live.trim_added_words(audio, sure, -45.0, never) == sure
    assert live.trim_added_words(audio, [{"text": "Hi."}], -45.0, never) == [{"text": "Hi."}]
    # a segment made only of added words disappears
    two = seg[:1] + [{"text": "Amen.", "words": [word("Amen.", 3.0, 3.3, .1)]}]
    two = [{"text": "to change", "words": heard[:2]}, two[1]]
    assert [o["text"] for o in live.trim_added_words(audio, two, -45.0)] == ["to change"]

    # the real check only removes: captions come from the normal pass, whatever the timed pass says
    normal = [{"text": "To change the lives of Jesus."}]
    timed = [dict(seg[0], seek=0), {"text": "and the rest of the day.", "seek": 320,
                                    "words": [word("day.", 3.2, 3.3, .1)]}]
    gone = []
    out = live.remove_added_words(audio, normal, -45.0, lambda: timed, lambda: "to change the lives",
                                  lambda t, r: gone.append(t))
    assert [o["text"] for o in out] == ["To change the lives"] and gone == ["of Jesus."], (out, gone)
    # invented text in the timed pass never reaches the caption
    clean = [{"text": "To change the lives."}]
    assert live.remove_added_words(audio, clean, -45.0, lambda: timed, lambda: "to change the lives") == clean
    # no quiet near the end: no second pass at all
    busy = np.concatenate([loud() for _ in range(30)])
    assert live.remove_added_words(busy, normal, -45.0, never) == normal

    # what was just said, as context for Whisper: whole lines, newest last
    said = [["one two", 0.0], ["three", 20.0], ["four five", 35.0]]
    assert live.context_text(said, 40.0, 1) == "four five"
    assert live.context_text(said, 40.0, 2) == "three four five"
    assert live.context_text(said, 40.0, 4) == "three four five"      # the first is over 30 s old
    assert live.context_text(said, 29.0, 3) == "one two three four five"
    assert live.context_text(said, 99.0, 3) == live.context_text([], 0.0, 3) == live.context_text(said, 40.0, 0) == ""
    long = [[" ".join(f"{n}{i}" for i in range(40)), 0.0] for n in "abc"]
    assert live.context_text(long, 1.0, 1).split() == [f"c{i}" for i in range(10, 40)]   # one line: 30 words, as before
    several = live.context_text(long, 1.0, 3).split()
    assert len(several) == 60 and several[0] == "b20" and several[-1] == "c39", several

    # a line that starts by repeating its context is transcribed again without it
    ctx_text = ("Secondly Colossians four be wise. And the way that you act toward outsiders "
                "and outsiders would simply be another way of saying unconvinced.")
    assert live.copies_context("And the way that you act toward the people in your world", ctx_text)
    assert not live.copies_context("people in your world. Make the most of every opportunity.", ctx_text)
    assert not live.copies_context("And the way", ctx_text)               # too short to judge
    assert not live.copies_context("Make the most of it", "")             # no context

    import sys
    fake = types.ModuleType("mlx_whisper")
    calls, script = [], []

    def transcribe(audio, path_or_hf_repo, language, initial_prompt,
                   condition_on_previous_text, temperature, **kw):
        calls.append(initial_prompt)
        return {"segments": [{"text": script.pop(0), "no_speech_prob": 0.0,
                              "avg_logprob": -0.2, "start": 0.0, "end": 1.0}]}

    fake.transcribe = transcribe
    sys.modules["mlx_whisper"] = fake
    reported = []
    fn = live.make_whisper_fn("m", "en", {"prompt": "Hint.", "context_lines": 1,
                                          "silent_text": False},
                              on_drop=lambda t, r: reported.append((t, r)))
    z = np.zeros(SR, dtype=np.float32)
    fn.remember(ctx_text)
    script[:] = ["And the way that you act toward the people in your world, make the most.",
                 "People in your world. Make the most."]
    assert fn(z) == "People in your world. Make the most."
    assert len(calls) == 2 and "outsiders" in calls[0] and calls[1] == "Hint.", calls
    assert reported and "repeated what was just said" in reported[0][1], reported
    assert reported[0][0].startswith("And the way"), reported
    # an ordinary line: one call, nothing reported
    calls.clear(), reported.clear()
    script[:] = ["Make the most of every opportunity."]
    assert fn(z) == "Make the most of every opportunity."
    assert len(calls) == 1 and not reported, (calls, reported)
    # the speaker really repeated himself: same text either way, one retry, nothing dropped
    calls.clear(), reported.clear()
    fn.remember("that you may declare the praises of him who called you.")
    script[:] = ["That you may declare the praises of him who called you.",
                 "That you may declare the praises of him who called you."]
    assert fn(z) == "That you may declare the praises of him who called you."
    assert len(calls) == 2 and not reported, (calls, reported)
    # several lines: all of them go in the prompt after the hint, and a corrected line counts once
    calls.clear()
    fn = live.make_whisper_fn("m", "en", {"prompt": "Hint.", "context_lines": 3, "silent_text": False})
    for line in ("Too old to matter.", "And so", "pastor jon said"):
        fn.remember(line)
    fn.correct("Pastor John said")
    fn.remember("that grace")
    script[:] = ["is enough."]
    assert fn(z) == "is enough." and calls == ["Hint. And so Pastor John said that grace"], calls
    # a loop across many short segments is kept once; a real double stays
    seg = lambda x: {"text": x, "no_speech_prob": 0.0, "avg_logprob": -0.3}
    rep = []
    out = live.filter_segments([seg("We are the first.")] * 26 + [seg("What a Savior.")], {},
                               lambda t, r: rep.append(r))
    assert out == "We are the first. What a Savior.", out
    assert rep and "26 times" in rep[0], rep
    assert live.filter_segments([seg("Amen."), seg("Amen."), seg("Thank you, Jesus.")], {}) == \
        "Amen. Amen. Thank you, Jesus."

    # over a band, shaky text is dropped; clear speech with pauses, and a quiet room, are not touched
    band = (0.1 * np.sin(2 * np.pi * 220 * np.arange(3 * SR) / SR)).astype(np.float32)   # steady, about -23 dB
    speech = band.copy()
    speech[SR // 2:SR] = 0                                  # a pause: the quietest tenth is silence
    speech[int(1.8 * SR):int(2.3 * SR)] = 0
    quiet3 = (0.005 * np.sin(2 * np.pi * 220 * np.arange(3 * SR) / SR)).astype(np.float32)  # steady but -49 dB
    sg = [{"text": "sure", "avg_logprob": -0.2}, {"text": "guess", "avg_logprob": -0.7}]
    why = []
    out = live.drop_unsure_over_band(band, sg, 6.0, -32.0, -0.45, lambda t, r: why.append(r))
    assert [x["text"] for x in out] == ["sure"] and "music" in why[0], (out, why)
    assert len(live.drop_unsure_over_band(speech, sg, 6.0, -32.0, -0.45)) == 2     # pauses: not a band
    assert len(live.drop_unsure_over_band(quiet3, sg, 6.0, -32.0, -0.45)) == 2     # too quiet to be music
    assert len(live.drop_unsure_over_band(band * 0.5, sg, 6.0, -32.0, -0.45)) == 1  # same band mixed 6 dB lower: still caught
    assert len(live.drop_unsure_over_band(band * 0.2, sg, 6.0, -32.0, -0.45)) == 2  # -37 dB: under the minimum level

    # tuning stats: one record per segment, with the scores, the loudness and why it was dropped
    got = []
    fn2 = live.make_whisper_fn("m", "en", {"prompt": "Hint.", "silent_text": False,
                                           "max_no_speech": 0.6},
                               on_stats=lambda recs: got.append(recs))
    script[:] = ["Hello there everyone."]
    tone = (0.1 * np.sin(2 * np.pi * 220 * np.arange(SR) / SR)).astype(np.float32)
    assert fn2(tone) == "Hello there everyone."
    r = got[0][0]
    assert r["text"] == "Hello there everyone." and r["dropped"] == "", r
    assert -30 < r["level_db"] < -15 and r["flat"] < 0.1, r      # a pure tone is not noise-like
    del sys.modules["mlx_whisper"]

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
    tx.tail = 0.7  # the pause that ended the line was heard after its last words
    tx.submit_final(1, np.zeros(SR, dtype=np.float32))
    tx.wait_idle()
    assert told == ["text"], told
    assert 0.7 <= out[-1]["delay"] < out[-1]["lag"] + 0.8 and tx.tail == 0, out[-1]
    tx.close()

    check_head_start()
    check_preview_pace()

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
        "max_utt": 7.0, "cut_search": 2.5, "band_max_utt": 0.0}, Fn2())
    assert lines == ["line %d" % (i + 1) for i in range(len(finals))], (lines, finals)
    times = []
    seen.clear()
    bench_cuts.replay("x.wav", 100, 20, {
        "threshold_db": -45.0, "hangover": 0.7, "preroll": 0.3, "min_speech": 0.2,
        "max_utt": 7.0, "cut_search": 2.5, "band_max_utt": 0.0}, Fn2(), times)
    assert len(times) == len(finals) and all(100 <= t <= 120 for t in times) and times == sorted(times), times
    # a natural pause ends the sentence: the next line is not a continuation
    gap = [loud() for _ in range(30)] + [quiet() for _ in range(12)] + [loud() for _ in range(30)]
    finals.clear()
    live.run(iter(gap), args, Tx())
    assert [f[2] for f in finals] == [False, False], finals

    # lyrics: what was said before a song and right after it is captioned, the singing is not
    def run_song(script):
        """script: (lyric state, number of loud or quiet chunks, loud?)"""
        a = types.SimpleNamespace(**vars(args))
        heard = []

        marks = []
        a.lyrics_taken = lambda: marks.append(len(heard))

        def src():
            for state, n, on in script:
                for _ in range(n):
                    a.lyrics = state
                    yield loud() if on else quiet()

        class T(Tx):
            def submit_final(self, uid, audio, cont=False):
                heard.append(round(len(audio) / SR, 1))

            def submit_mark(self, done):
                done()

        live.run(src(), a, T())
        run_song.marks = marks
        return heard

    # talking right up to the first lyric, then 5 s of song: only the talking, at once
    heard = run_song([(None, 20, True), ("line", 50, True)])
    assert len(heard) == 1 and 1.8 <= heard[0] <= 2.2, heard
    assert run_song.marks == [1], run_song.marks  # confirmed once, after that sentence went off
    # a short gap between lines is singing too
    assert run_song([("line", 20, True), ("gap", 15, True), ("line", 20, True)]) == []
    # talking starts as the last lyric clears: the 2 s gap is part of the caption
    heard = run_song([("line", 20, True), ("gap", 20, True), (None, 20, True), (None, 15, False)])
    assert len(heard) == 1 and 4.0 <= heard[0] <= 4.5, heard
    # talking that began and ended inside the gap is captioned too
    heard = run_song([("line", 20, True), ("gap", 12, True), ("gap", 8, False), (None, 15, False)])
    assert len(heard) == 1 and 1.2 <= heard[0] <= 1.8, heard

    # the transcriber passes the mark on to the caption event
    got = []
    tx = live.Transcriber(lambda a: "hello", got.append)
    tx.submit_final(1, np.zeros(SR, dtype=np.float32), cont=True)
    tx.submit_final(2, np.zeros(SR, dtype=np.float32))
    tx.wait_idle()
    tx.close()
    assert [e.get("cont", False) for e in got] == [True, False], got

    # speech that is steady for a moment, first heard as a band after the short limit, is not cut there
    blip = [quiet() if i in (3, 10, 17, 22, 27, 32, 37) else loud() for i in range(69)]
    held = [live.band_playing(blip[:n], 6.0, -32.0) for n in range(1, 70)]
    assert not any(held[:51]) and any(held[51:60]), held.index(True)
    assert run_band(blip, 4.0) == run_band(blip, 0.0) and len(got) == 1, got

    # every finished line says what ended it, and how loud it was
    said = []
    tx = live.Transcriber(lambda audio: "words", lambda ev: said.append(ev) if ev["type"] == "final" else None)
    for src_chunks, want in ((band_src[:60], "music"), ([loud() for _ in range(100)] + [quiet()] * 10, "limit"),
                             ([loud() for _ in range(30)] + [quiet()] * 10, "pause")):
        said.clear()
        a = types.SimpleNamespace(threshold_db=-45.0, hangover=0.7, preroll=0.3, min_speech=0.2, max_utt=7.0,
                                  partial_every=999, cut_search=2.5, cut_grace=0.0,
                                  band_max_utt=4.0 if want == "music" else 0.0)
        live.run(iter(src_chunks), a, tx)
        assert said[0]["end"] == want and -40 < said[0]["db"] < 0, (want, said)
    tx.close()

    # a word or two left behind by a forced cut: the line is heard again with them, and replaces itself
    def spoken_line(secs_after, fn, **kw):
        said.clear()
        tx = live.Transcriber(fn, lambda ev: said.append(dict(ev)))
        a = types.SimpleNamespace(threshold_db=-45.0, hangover=0.7, preroll=0.3, min_speech=0.2, max_utt=6.0,
                                  partial_every=999, cut_search=2.5, cut_grace=2.0, band_max_utt=0.0, **kw)
        talk = [loud()] * 60 + [quiet()] * 2 + [loud()] * round(secs_after * 10) + [quiet()] * 10
        live.run(iter(talk), a, tx)
        tx.close()
        return [(e["type"], e["id"], e["text"], bool(e.get("rejoin"))) for e in said]

    class Ears:
        """Hears a second of sound badly, and a long line well."""
        def __init__(self, whole="we eat with them and their friends"):
            self.whole, self.log, self.kept = whole, [], []

        def __call__(self, audio):
            self.log.append(round(len(audio) / SR, 1))
            return "We eat with them." if len(audio) > 4 * SR else "Hmm."

        def rejoin(self, audio):
            self.log.append(("again", round(len(audio) / SR, 1)))
            return self.whole

        def remember(self, text):
            self.kept.append(text)

        def correct(self, text):
            self.kept[-1] = text

    ears = Ears()
    assert spoken_line(1.0, ears) == [("final", 1, "We eat with them.", False), ("final", 2, ears.whole, True)], said
    assert ears.kept == [ears.whole] and "cont" not in said[1] and said[1]["end"] == "pause", (ears.kept, said)
    assert [x for x in ears.log if isinstance(x, tuple)] == [("again", 7.5)], ears.log   # once, with all the sound
    # more than that was left, or it can't be replaced: a line of its own, as before
    assert not any(e[3] for e in spoken_line(3.0, Ears())), said
    assert [e[2] for e in spoken_line(1.0, Ears(), rejoin=lambda: False)][-1] == "Hmm.", said
    # hearing it again went wrong and lost the line: the two pieces stay as they were
    assert [e[2:] for e in spoken_line(1.0, Ears("We"))] [0::len(said) - 1] == [("We eat with them.", False), ("Hmm.", False)], said

    print("ok", [round(d, 1) for _, d, _ in finals] or "")


if __name__ == "__main__":
    main()
