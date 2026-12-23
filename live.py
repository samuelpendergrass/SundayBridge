#!/usr/bin/env python3
"""
Phase 2: live transcription pipeline (terminal output).

  audio source -> level-based VAD -> utterance buffer -> Whisper -> events

Audio source is either:
  --file service.wav --start 600     replay your recording in real time
  --device "Dante Virtual Soundcard" --channel 0    live input

Useful modes:
  python live.py --list-devices
  python live.py --device "Dante Virtual Soundcard" --channel 0 --meter
  python live.py --file service.wav --start 600
  python live.py --device "Dante Virtual Soundcard" --channel 0

Every finished sentence is appended to transcript.jsonl. Phase 3 (web page)
and Phase 4 (Spanish) will consume the same events.

Install: pip install sounddevice   (mlx-whisper is already installed)

Version history (newest first; bump __version__ below on every change):
  1.9.19 When a forced cut leaves only a word or two before the speaker pauses, the line and those words are
         transcribed again as one ("rejoin"), which replaces the line. Alone, a second of sound was often misheard,
         and the line before it got a made-up ending.
  1.9.18 The shorter limit for music needs the music to have lasted BAND_HOLD seconds by then. Steady speech could
         look like a band for a moment, and past the short limit that cut the line at once, inside a word.
         Each finished line says why it ended ("end": pause, limit, music or other) and how loud it was ("db").
  1.9.17 Context for Whisper can be the last few finished lines (cfg "context_lines"), not only the one before.
         It replaces "context_words", which never reached past one line.
  1.9.16 A line's transcription starts 0.3 s into a pause instead of when the pause is long enough to end
         the line; it is the same audio, so the text is the same, sooner. No preview starts during a pause,
         and previews come less often while the Spanish has work waiting ("previews_yield").
  1.9.13 Each finished line carries "delay": seconds from when its last words were heard until it was ready.
  1.9.15 Words Whisper masks ("f***") and strong swear words are left out of the line ("mute_censored").
  1.9.14 Words for the day (cfg "week_words") are added to the vocabulary hint, after the names.
  1.9.12 Names of scheduled people (cfg "prompt_names") are added to the end of the vocabulary hint.
  1.9.11 A live input that delivers no audio for 10 s is an error (it used to wait forever, looking live).
  1.9.10 The added-words check can now only remove. Captions come from the same transcription as with
         the check off; word timings come from a second pass whose text is never shown (with them on,
         Whisper wrote nonsense over silence that 1.9.9 did not fully catch). Off by default.
  1.9.9  With word timestamps on (1.9.8) Whisper decodes the audio after the last word again, and wrote
         text over that silence. Those later segments are dropped when there is no sound there.
  1.9.8  Words Whisper adds at the end of a line over silence ("to change the lives of Jesus") are
         removed: the line is checked again without the vocabulary and context.
  1.9.7  The silent scrap left after a forced cut in a long pause is no longer transcribed
         (Whisper had nothing to hear and could repeat the context).
  1.9.6  steadiness() helper shared with the operator page's music meter.
  1.9.5  Shorter lines (band_max_utt) while a band plays under the speaker: no pause ever comes, so they ran long.
  1.9.4  Music filter compares a line's floor with its own level (band_gap_db), not a fixed dB.
  1.9.3  Over a steady band, segments below band_min_logprob are dropped: guessed lyrics.
  1.9.2  A run of 3+ identical segments in one line (Whisper looping on music) is kept once.
  1.9.1  make_whisper_fn(on_stats=...) and segment_stats() for tuning (bench_cuts --stats).
  1.9.0  A line that starts by repeating the context is transcribed again without
         context (Whisper copied "And the way that you act toward" from it).
  1.8.0  A forced cut waits for a real pause (two quiet 0.1 s chunks in a row)
         for up to --cut-grace seconds past the limit, so it does not land inside
         a word ("Testa|ment"). The single quietest chunk is often a consonant.
         Only without a pause does it fall back to the quietest chunk.
  1.7.0  Removed the quiet-ending trim of 1.6.0: it clipped soft last words
         ("people", "you"). Instead a short piece of text with no sound under it
         ("Thank you." written over a quiet ending) is dropped; no audio is cut.
  1.6.0  (removed) trimmed a quiet ending off each line.
  1.5.0  Lines that come from a forced cut are marked "cont": the speaker had not
         finished the sentence. (With context on, Whisper no longer starts such
         lines in lower case, so the text can't tell us.)
  1.4.0  The end of the previous line is given to Whisper as context
         (--context-words, default 30; 0 turns it off).
  1.3.0  A forced cut (longest-sentence limit) now happens at the quietest
         moment in the last --cut-search seconds instead of at the exact limit,
         and the audio after it starts the next sentence.
  1.2.0  Hallucination filters with reasons, optional Silero voice detection,
         pause support.
  1.1.0  Several input channels can be mixed; live-tunable prompt/ignore list;
         clean stop; level meter callback (needed by server.py).
  1.0.0  First live pipeline: capture, loudness-based speech detection,
         rolling transcription.
"""
__version__ = "1.9.19"
import argparse
import json
import re
import subprocess
import sys
import threading
import time
import zlib
from collections import deque
from math import gcd

import gpu

import numpy as np

SR = 16000  # Whisper's sample rate
TAIL_SECONDS = 0.3    # silence kept at the end of a line
YIELD_EVERY = 3.0     # at most one preview in this many seconds while the Spanish has work waiting
STALL_SECONDS = 10.0  # a live input that sends nothing for this long has failed

# Reuse the church vocabulary you edited in bench.py.
try:
    from bench import INITIAL_PROMPT
except Exception:  # noqa: BLE001
    INITIAL_PROMPT = "Sermon at a Christian church."

# Whisper tends to invent these on silence/noise. Dropped if they are the
# entire output. Add anything odd you see in your own logs.
HALLUCINATIONS = {
    "", "you", "thank you", "thanks", "thanks for watching",
    "thank you for watching", "bye", "bye bye", "subscribe",
    "please subscribe", "okay", "oh",
}


def normalize(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]+", " ", text.lower())).strip()


# --------------------------------------------------------------------------
# Audio helpers
# --------------------------------------------------------------------------
def dbfs(x):
    return 20 * np.log10(np.sqrt(np.mean(x * x) + 1e-12) + 1e-9)


def to16k(x, rate):
    if rate == SR:
        return x.astype(np.float32)
    if rate % SR == 0:  # 48k, 96k: simple and dependency-free
        f = rate // SR
        n = len(x) // f * f
        return x[:n].reshape(-1, f).mean(axis=1).astype(np.float32)
    from scipy.signal import resample_poly  # e.g. 44.1k

    g = gcd(rate, SR)
    return resample_poly(x, SR // g, rate // g).astype(np.float32)


def file_source(path, start, speed, stop=None):
    """Replay a recording as if it were live (100 ms chunks, paced)."""
    chunk = SR // 10
    cmd = ["ffmpeg", "-loglevel", "error", "-ss", str(start), "-i", path,
           "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    t0, n = time.time(), 0
    try:
        while stop is None or not stop.is_set():
            raw = p.stdout.read(chunk * 2)
            if len(raw) < chunk * 2:
                break
            n += chunk
            wait = t0 + n / SR / speed - time.time()
            if wait > 0:
                time.sleep(wait)
            yield np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    finally:
        p.kill()


def device_source(device, channels, stop=None):
    """
    channels: one 0-based index or a list of them. Several channels are
    averaged into one mono signal (e.g. [0, 1] mixes Dante channels 1 and 2).
    """
    import queue

    import sounddevice as sd

    channels = [channels] if isinstance(channels, int) else sorted(set(channels))
    info = sd.query_devices(device, "input")
    rate = int(info["default_samplerate"])
    if not channels or max(channels) >= info["max_input_channels"]:
        raise ValueError(
            f"{info['name']} has {info['max_input_channels']} input channels; "
            f"requested channel(s) {[c + 1 for c in channels]}.")
    label = "+".join(str(c + 1) for c in channels)
    print(f"Input: {info['name']} @ {rate} Hz, channel(s) {label} "
          f"(index {channels})", file=sys.stderr)
    q = queue.Queue()

    def cb(indata, frames, t, status):
        if status:
            print(status, file=sys.stderr)
        q.put(indata[:, channels].mean(axis=1))

    with sd.InputStream(device=device, channels=max(channels) + 1, samplerate=rate,
                        blocksize=rate // 10, dtype="float32", callback=cb):
        last = time.monotonic()
        while stop is None or not stop.is_set():
            try:
                chunk = q.get(timeout=0.5)
            except queue.Empty:
                if time.monotonic() - last > STALL_SECONDS:
                    raise RuntimeError(f"No audio from {info['name']} for {STALL_SECONDS:.0f} s")
                continue
            last = time.monotonic()
            yield to16k(chunk, rate)


# --------------------------------------------------------------------------
# Transcription worker
# --------------------------------------------------------------------------
class Transcriber(threading.Thread):
    """
    One worker thread. Finals are never dropped. Only the newest partial is
    kept, so a slow model never builds up a backlog of stale partials.

    A line can be sent ahead of time (submit_ahead) when a pause may be its end. If
    the line then ends there, the same audio is not transcribed a second time.
    """

    def __init__(self, fn, emit):
        super().__init__(daemon=True)
        self.fn, self.emit = fn, emit
        self.cv = threading.Condition()
        self.finals, self.partial, self.busy = deque(), None, False
        self.closed = False
        self.ahead = None    # (uid, audio, text) of the last line transcribed ahead of time
        self.held = []       # what the filters removed from it, reported only if it is used
        self.on_held = None  # called with (text, reason) for each of those
        self.tail = 0.0  # audio heard after the end of the next line submitted, in seconds
        self.join = None    # (audio, cont) of the line before, when the next line submitted is only its last words
        self.last = (None, "")  # uid and text of the last finished line
        self.why = "other"  # what ended the next line submitted: pause, limit, music or other
        self.start()

    def submit_final(self, uid, audio, cont=False):
        with self.cv:
            heard = time.time() - self.tail  # when its last words arrived
            self.tail = 0.0
            why, self.why = self.why, "other"
            join, self.join = self.join, None
            if self.partial and self.partial[0] == uid:
                self.partial = None
            self.finals.append((uid, audio, time.time(), cont, heard, why, join))
            self.cv.notify_all()

    def submit_mark(self, done):
        """Call done() once every line submitted before this has been sent out."""
        with self.cv:
            self.finals.append((None, done, 0.0, False, 0.0, "", None))
            self.cv.notify_all()

    def submit_partial(self, uid, audio, ahead=False):
        with self.cv:
            join, self.join = self.join, None
            self.partial = (uid, audio, time.time(), ahead, join)
            self.cv.notify_all()

    def submit_ahead(self, uid, audio):
        """The whole line, if the pause that has begun turns out to end it. Shown as a preview until then."""
        self.submit_partial(uid, audio, ahead=True)

    def _hear(self, uid, audio, join):
        """(text, whether it is the line before and this one together)"""
        again, (was, before) = getattr(self.fn, "rejoin", None), self.last
        if join and again and before and was == uid - 1:
            whole = again(np.concatenate([join[0], audio]))
            # a result that lost much of the line is worse than two pieces
            if len(whole.split()) >= 0.8 * len(before.split()):
                return whole, True
        return self.fn(audio), False

    def _text(self, kind, uid, audio, join=None):
        """Transcribe (see _hear), or use what was already transcribed from exactly this audio."""
        if kind == "final" and self.ahead:
            (was, heard, text), held = self.ahead, self.held
            self.ahead, self.held = None, []
            if was == uid and np.array_equal(heard, audio):
                for item in held if self.on_held else ():
                    self.on_held(*item)
                return text
        if kind == "ahead":
            self.ahead, self.held = None, []
        text = self._hear(uid, audio, join)
        if kind == "ahead":
            self.ahead = (uid, audio, text)
        return text

    def close(self):
        """Finish queued finals, drop any pending preview, then end the thread."""
        with self.cv:
            self.closed = True
            self.partial = None
            self.cv.notify_all()

    def wait_idle(self):
        with self.cv:
            while self.finals or self.partial or self.busy:
                self.cv.wait(0.1)

    def run(self):
        while True:
            with self.cv:
                while not self.finals and not self.partial and not self.closed:
                    self.cv.wait()
                if not self.finals and not self.partial:
                    return  # closed and nothing left to do
                if self.finals:
                    kind = "final"
                    uid, audio, t0, cont, heard, why, join = self.finals.popleft()
                else:
                    uid, audio, t0, ahead, join = self.partial
                    kind = "ahead" if ahead else "partial"
                    cont = False
                    self.partial = None
                self.busy = True
            if kind == "final" and uid is None:  # a mark (submit_mark), not audio
                audio()
                with self.cv:
                    self.busy = False
                    self.cv.notify_all()
                continue
            self.kind = kind  # lets the filter know whether this is a preview or a final
            rejoined = False
            try:
                text, rejoined = self._text(kind, uid, audio, join)
            except Exception as e:  # noqa: BLE001
                print(f"\n[transcribe error] {e}", file=sys.stderr)
                text = ""
            if kind == "final":
                self.last = (uid, text)
                if rejoined:
                    self.fn.correct(text)
                    cont = join[1]
                elif text and hasattr(self.fn, "remember"):
                    self.fn.remember(text)  # context for the next line
            if kind == "final" or (text and not rejoined):  # both lines as a preview of the second would show twice
                ev = {"type": "final" if kind == "final" else "partial", "id": uid, "text": text,
                      "t": time.time(), "lag": time.time() - t0}
                if kind == "final":
                    ev["delay"] = time.time() - heard  # includes the wait for a pause
                    ev["end"], ev["db"] = why, round(float(dbfs(audio)), 1)
                if rejoined:
                    ev["rejoin"] = True  # this is the line before with its last words: it takes that line's place
                if cont:
                    ev["cont"] = True  # continues the sentence of the line before
                self.emit(ev)
            with self.cv:
                self.busy = False
                self.cv.notify_all()


class NullTranscriber:
    """Stand-in used for meter-only monitoring (no model loaded)."""

    def submit_final(self, uid, audio, cont=False):
        pass

    def submit_partial(self, uid, audio):
        pass

    def submit_ahead(self, uid, audio):
        pass

    def submit_mark(self, done):
        done()

    def wait_idle(self):
        pass

    def close(self):
        pass


def compression_ratio(text):
    """How repetitive text is (Whisper's own loop detector). Normal speech is ~1.5-2."""
    b = text.encode("utf-8")
    return len(b) / max(1, len(zlib.compress(b)))


_ANNOTATION = re.compile(r"[\[\(\{][^\]\)\}]{0,80}[\]\)\}]\.?")


def is_annotation(text):
    """[Music], (upbeat music), a line with a music note: what Whisper writes for non-speech."""
    t = text.strip()
    return "♪" in t or "♫" in t or bool(_ANNOTATION.fullmatch(t))


def collapse_repeats(texts, drop=None, min_run=3):
    """
    Whisper sometimes loops on music and writes the same short phrase as many
    separate segments ("We are the first." x26). Each one is too short for the
    per-segment repetition check, so look across the segments of one line: a run of
    min_run or more identical segments is kept once. Two in a row stay (a speaker
    can say "Amen. Amen.").
    """
    out, i = [], 0
    while i < len(texts):
        j = i
        while j + 1 < len(texts) and normalize(texts[j + 1]) == normalize(texts[i]):
            j += 1
        n = j - i + 1
        if n >= min_run:
            out.append(texts[i])
            if drop:
                drop(texts[i], f"same phrase repeated {n} times; kept once")
        else:
            out.extend(texts[i:j + 1])
        i = j + 1
    return out


# Whisper sometimes masks a swear word itself ("f***"), often where it only misheard part of another word.
# Showing that puts a word in the speaker's mouth, so the word is left out. The spelled-out list is short on
# purpose: words a sermon can use ("damn", "hell", "ass") are not on it.
_CENSORED = re.compile(r"[A-Za-z]\*|\*{2}|\[(?:bleep(?:ed)?|expletive|censored)\]|"
                       r"\b(?:\w*fuck\w*|bullshit|shit(?:s|ty|ting)?|cunts?|assholes?)\b", re.I)


def mute_censored(text):
    """(text without masked or strong swear words, the words left out)."""
    kept, gone = [], []
    for word in text.split():
        if not _CENSORED.search(word):
            kept.append(word)
            continue
        gone.append(word)
        end = word.rstrip("\"'”’)")[-1:]
        if end in ".?!" and kept:  # the sentence still ends
            kept[-1] = kept[-1].rstrip(",;:-—.?!") + end
    if not any(c.isalnum() for c in " ".join(kept)):
        kept = []
    return (" ".join(kept), gone) if gone else (text, [])


def filter_segments(segments, cfg, on_drop=None):
    """
    Turn Whisper's segments into final text, removing likely hallucinations.
    All thresholds are read from cfg on every call, so they can be tuned live.
    on_drop(text, reason) is told what was removed and why.
    """
    def drop(text, reason):
        if on_drop and text.strip():
            on_drop(text.strip(), reason)

    max_ns = float(cfg.get("max_no_speech", 0.6))
    min_lp = float(cfg.get("min_logprob", -1.0))
    max_cr = float(cfg.get("max_compression", 2.4))
    hide_notes = bool(cfg.get("drop_annotations", True))

    kept = []
    for s in segments:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        ns = s.get("no_speech_prob") or 0.0
        lp = s.get("avg_logprob") or 0.0
        if hide_notes and is_annotation(text):
            drop(text, "sound description")
        elif ns > max_ns:
            drop(text, f"model says not speech ({ns:.2f})")
        elif lp < min_lp:
            drop(text, f"low confidence ({lp:.2f})")
        elif len(text) >= 40 and compression_ratio(text) > max_cr:
            drop(text, f"repetitive ({compression_ratio(text):.1f})")
        else:
            kept.append(text)

    text = " ".join(collapse_repeats(kept, drop)).strip()
    if cfg.get("mute_censored", True):
        text, gone = mute_censored(text)
        for word in gone:
            drop(word, "censored word")
    extra = {normalize(x) for x in str(cfg.get("blocklist", "")).splitlines() if x.strip()}
    if normalize(text) in HALLUCINATIONS | extra:
        drop(text, "on the ignore list")
        return ""
    if text and len(text.split()) < int(cfg.get("min_words", 1)):
        drop(text, "too short")
        return ""
    return text


CONTEXT_MAX_AGE = 30.0  # seconds; an older line is no longer context
CONTEXT_MAX_LINES = 4


def context_cap(lines):
    """The most words `lines` lines of context may take, so the vocabulary keeps its room in Whisper's short prompt."""
    return min(60, 30 * max(0, int(lines or 0)))


def context_text(recent, now, lines):
    """
    What was just said: the last `lines` finished lines, oldest first, leaving out any older than
    CONTEXT_MAX_AGE. recent: [text, time] of each line. Over the word cap, the oldest words go.
    """
    n = int(lines or 0)
    if n <= 0:
        return ""
    words = " ".join(text for text, t in list(recent)[-n:] if now - t <= CONTEXT_MAX_AGE).split()
    return " ".join(words[-context_cap(n):])


COPY_WORDS = 5  # words in a row


def copies_context(text, ctx, n=COPY_WORDS):
    """
    True when `text` starts with n words that also appear, in a row, in the context.
    With context in the prompt Whisper sometimes starts a line by repeating it
    ("And the way that you act toward the people..." after a line that already said it).
    """
    a, c = normalize(text).split(), normalize(ctx).split()
    if len(a) < n or len(c) < n:
        return False
    head = a[:n]
    return any(c[i:i + n] == head for i in range(len(c) - n + 1))


def segment_stats(audio, segs, drops):
    """
    One record per Whisper segment, for tuning (bench_cuts.py --stats): the model's
    own scores, whether it was kept (and why not), and what the sound under it is
    like. floor_db is the quietest tenth of the whole line: a steady band under a
    voice keeps it high. flat is spectral flatness (near 1 = noise-like, near 0 =
    tonal, like instruments or singing).
    """
    n = SR // 10
    k = len(audio) // n
    levels = [dbfs(audio[i * n:(i + 1) * n]) for i in range(k)] or [dbfs(audio)]
    floor = float(np.percentile(levels, 10))
    why = {t.strip(): r for t, r in drops}
    out = []
    for s in segs:
        text = (s.get("text") or "").strip()
        if not text:
            continue
        a = int(max(0.0, s.get("start") or 0.0) * SR)
        b = int(min(len(audio), (s.get("end") or 0.0) * SR))
        x = audio[a:b] if b - a >= n else audio
        flats = []
        for i in range(0, len(x) - n + 1, n):
            p = np.abs(np.fft.rfft(x[i:i + n] * np.hanning(n))) ** 2 + 1e-12
            flats.append(float(np.exp(np.mean(np.log(p))) / np.mean(p)))
        out.append({
            "text": text, "start": float(s.get("start") or 0.0),
            "ns": float(s.get("no_speech_prob") or 0.0),
            "lp": float(s.get("avg_logprob") or 0.0),
            "cr": compression_ratio(text) if len(text) >= 40 else 0.0,
            "level_db": float(dbfs(x)), "floor_db": floor,
            "flat": float(np.median(flats)) if flats else 0.0,
            "dropped": why.get(text, ""),
        })
    return out


def make_whisper_fn(model, language, cfg=None, on_drop=None, on_stats=None):
    """
    on_stats(records): optional, for tuning; gets segment_stats() for each line.

    cfg: optional dict that is read on every call, so the prompt, the filter
    thresholds, the ignore list and context_lines can be changed while running.

    The returned function has a .remember(text) method: tell it each finished
    line so the next transcriptions can use it as context. .correct(text) replaces
    the line remembered last, for wording that was put right afterwards.

    If a line with context starts by repeating the context, it is transcribed
    again without context and that result is used. Text that is really repeated
    by the speaker comes out the same both ways; text Whisper made up does not.
    """
    import mlx_whisper

    cfg = cfg if cfg is not None else {}
    recent = deque(maxlen=CONTEXT_MAX_LINES)  # [text, time] of the last finished lines

    def run(audio, prompt):
        drops = []

        def collect(text, reason):
            drops.append((text, reason))

        def whisper(p, **kw):
            with gpu.speech():   # the Spanish translator pauses meanwhile
                return _transcribe(p, **kw)

        def _transcribe(p, **kw):
            return mlx_whisper.transcribe(
                audio.astype(np.float32),
                path_or_hf_repo=model,
                language=language,
                initial_prompt=p,
                condition_on_previous_text=False,
                temperature=0.0,
                **kw,
            )

        segs = whisper(prompt).get("segments", [])
        if cfg.get("added_words", False):
            segs = remove_added_words(
                audio, segs, float(cfg.get("threshold_db", -45.0)),
                lambda: whisper(prompt, word_timestamps=True).get("segments", []),
                (lambda: whisper(None).get("text", "")) if prompt else None, collect)
        if cfg.get("silent_text", True):
            segs = drop_silent_segments(audio, segs, float(cfg.get("threshold_db", -45.0)),
                                        collect)
        if cfg.get("band_filter", True):
            segs = drop_unsure_over_band(audio, segs, float(cfg.get("band_gap_db", 6.0)),
                                         float(cfg.get("band_min_level_db", -32.0)),
                                         float(cfg.get("band_min_logprob", -0.30)), collect)
        return filter_segments(segs, cfg, collect), drops, segs

    def fn(audio):
        # scheduled people's names, then today's words, go last: Whisper keeps the end of a long prompt
        hint = " ".join(x for x in (cfg.get("prompt", INITIAL_PROMPT), cfg.get("prompt_names", ""),
                                    cfg.get("week_words", "")) if x).strip()
        # what was just said goes last of all
        ctx = context_text(recent, time.time(), cfg.get("context_lines", 0))
        text, drops, segs = run(audio, f"{hint} {ctx}".strip() if ctx else hint)
        if ctx and text and copies_context(text, ctx):
            plain, drops2, segs2 = run(audio, hint)
            if normalize(plain) != normalize(text):
                drops2.append((text, "repeated what was just said; transcribed again "
                                     "without context"))
            text, drops, segs = plain, drops2, segs2
        if on_drop:
            for t, reason in drops:
                on_drop(t, reason)
        if on_stats:
            on_stats(segment_stats(audio, segs, drops))
        return text

    def rejoin(audio):
        """The line remembered last, heard again together with what came after it."""
        line = recent.pop() if recent else None  # it must not be its own context
        try:
            return fn(audio)
        finally:
            if line:
                recent.append(line)

    def remember(text):
        if text and text.strip():
            recent.append([text.strip(), time.time()])

    def correct(text):
        if recent and text and text.strip():
            recent[-1][0] = text.strip()

    fn.remember, fn.correct, fn.rejoin = remember, correct, rejoin
    return fn


class NeuralVad:
    """
    Silero voice detector. Call it with a chunk of 16 kHz audio; it returns the
    probability (0-1) that the chunk contains a human voice.

      pip install silero-vad-lite     (no other dependencies)

    It is much better than a loudness gate at ignoring instruments, but sung
    vocals can still look like speech to it.
    """
    WIN = 512  # the model works on 32 ms windows

    def __init__(self, factory=None):
        self._factory = factory
        self.vad = None
        self.buf = np.zeros(0, dtype=np.float32)
        self.last = 0.0

    def load(self):
        if self.vad is None:
            if self._factory:
                self.vad = self._factory()
            else:
                from silero_vad_lite import SileroVAD

                self.vad = SileroVAD(SR)

    def reset(self):
        self.buf = np.zeros(0, dtype=np.float32)
        self.last = 0.0
        if self.vad is not None and hasattr(self.vad, "reset"):
            self.vad.reset()

    def __call__(self, chunk):
        self.load()
        x = np.concatenate([self.buf, np.asarray(chunk, dtype=np.float32)])
        n = len(x) // self.WIN * self.WIN
        probs = [float(self.vad.process(x[i:i + self.WIN].tobytes()))
                 for i in range(0, n, self.WIN)]
        self.buf = x[n:]
        if probs:
            self.last = max(probs)
        return self.last


# --------------------------------------------------------------------------
# Voice activity detection + utterance segmentation
# --------------------------------------------------------------------------
def drop_silent_segments(audio, segments, threshold_db, on_drop=None,
                         max_words=4, rel_db=30.0):
    """
    Whisper was trained on subtitled video, where "Thank you." ends many clips, and
    sometimes writes it over a quiet ending. A SHORT segment (at most max_words
    words) whose own stretch of audio is silent, or far below the line's loud
    parts, has no speech under it and is dropped. Longer segments are never judged,
    and no audio is cut, so a soft last word is safe.
    """
    n = SR // 10
    k = len(audio) // n
    if k < 4 or not segments:
        return segments
    levels = [dbfs(audio[i * n:(i + 1) * n]) for i in range(k)]
    limit = max(threshold_db, float(np.percentile(levels, 90)) - rel_db)
    kept = []
    for seg in segments:
        text = (seg.get("text") or "").strip()
        a = int(max(0.0, seg.get("start") or 0.0) * SR)
        b = int(min(len(audio), (seg.get("end") or 0.0) * SR))
        if text and len(text.split()) <= max_words and b - a >= 0.2 * SR:
            level = dbfs(audio[a:b])
            if level < limit:
                if on_drop:
                    on_drop(text, f"no sound under this text ({level:.0f} dB)")
                continue
        kept.append(seg)
    return kept


ADDED_MAX_PROB = 0.3   # a word is suspect only when the model is this unsure of it AND it sits over silence
ADDED_MAX_EXTRA = 2    # words before it that a plain second pass may also remove ("of" in "of Jesus")


def trim_added_words(audio, segments, threshold_db, plain_fn=None, on_drop=None):
    """
    With the vocabulary and the previous line in its prompt, Whisper can finish a
    sentence the speaker has only paused in ("to change the lives" -> "...of Jesus").
    Such a word has very low confidence and no sound under it; both are required,
    because real words can score low too. Only words at the end of a line are judged.

    plain_fn() -> text: the same audio transcribed without a prompt. It is called only
    when a suspect word was found. If it is what remains minus a word or two, those go
    too ("of" has some sound under it, so it can't be caught by itself).
    Needs segments with word timestamps; others are returned unchanged.
    """
    words = [(i, w) for i, s in enumerate(segments) for w in (s.get("words") or [])]
    keep = len(words)
    while keep:
        w = words[keep - 1][1]
        x = audio[int(max(0.0, w.get("start") or 0.0) * SR):int(max(0.0, w.get("end") or 0.0) * SR)]
        prob = w.get("probability")
        if prob is None or prob >= ADDED_MAX_PROB or (len(x) and dbfs(x) >= threshold_db):
            break
        keep -= 1
    if keep == len(words):
        return segments
    if plain_fn:
        plain = normalize(plain_fn()).split()
        for n in range(keep - 1, max(0, keep - 1 - ADDED_MAX_EXTRA), -1):
            if plain == normalize("".join(w["word"] for _, w in words[:n])).split():
                keep = n
                break
    if on_drop:
        on_drop("".join(w["word"] for _, w in words[keep:]).strip(), "added over silence")
    cut = words[keep][0]  # the first segment that loses words
    out = list(segments[:cut])
    left = [w for i, w in words[:keep] if i == cut]
    if left:
        out.append({**segments[cut], "words": left, "end": left[-1]["end"],
                    "text": "".join(w["word"] for w in left).strip()})
    return out


def remove_added_words(audio, segments, threshold_db, timed_fn, plain_fn=None, on_drop=None):
    """
    Take words added over silence off the END of a normal transcription. Only removes.

    timed_fn() -> segments of the same audio with word timestamps. With those on,
    Whisper decodes leftover audio again and invents text, so this result is only
    used to judge: its first pass is checked by trim_added_words, and what that
    flags is removed from `segments` if they end with the same words.
    The second pass is skipped when the clip has no quiet moment near its end.
    """
    n = SR // 10
    tail = audio[-5 * n:]
    if not segments or all(dbfs(tail[i:i + n]) >= threshold_db
                           for i in range(0, len(tail) - n + 1, n)):
        return segments
    timed = timed_fn()
    if not timed:
        return segments
    first = timed[0].get("seek", 0)
    flagged = []
    trim_added_words(audio, [s for s in timed if s.get("seek", first) == first], threshold_db,
                     plain_fn, lambda text, reason: flagged.append(text))
    gone = normalize(" ".join(flagged)).split()
    if not gone:
        return segments
    out, popped, removed = [dict(s) for s in segments], [], []
    while out and len(popped) < len(gone):
        tokens = (out[-1].get("text") or "").split()
        if not tokens:
            out.pop()
            continue
        token = tokens.pop()
        removed.insert(0, token)
        popped[:0] = normalize(token).split()
        out[-1]["text"] = " ".join(tokens)
        if not tokens:
            out.pop()
    if popped != gone:
        return segments  # the normal transcription does not end with those words
    if on_drop:
        on_drop(" ".join(removed), "added over silence")
    return out


def drop_unsure_over_band(audio, segments, gap_db, min_level_db, min_logprob, on_drop=None):
    """
    Over a steady band, Whisper writes sung words, and it gets many of them wrong
    ("Be yourself, hold it up until you rescue me"). A band never stops, so the
    quietest tenth of the line (the floor) stays close to the line's overall level;
    speech has pauses, so its floor falls far below its level. When the floor is
    within gap_db of the level, and the line is louder than min_level_db (so a quiet
    room does not count), a segment must be at least min_logprob confident to be
    kept. Clear speech over the music scores well and passes; shaky guesses at
    lyrics do not. This compares the line with itself, so it does not depend on how
    loud the mix is. Without a band, nothing changes.
    """
    n = SR // 10
    k = len(audio) // n
    if k < 4 or not segments:
        return segments
    levels = [dbfs(audio[i * n:(i + 1) * n]) for i in range(k)]
    floor = float(np.percentile(levels, 10))
    level = float(dbfs(audio))
    if level <= min_level_db or level - floor >= gap_db:
        return segments
    kept = []
    for seg in segments:
        lp = seg.get("avg_logprob")
        if lp is not None and lp < min_logprob:
            if on_drop:
                on_drop((seg.get("text") or "").strip(),
                        f"unsure ({lp:.2f}) with music playing (level {level:.0f} dB, floor {floor:.0f} dB)")
            continue
        kept.append(seg)
    return kept


def steadiness(levels_db):
    """(level, gap) of a run of chunk levels: the overall level in dB and how far the quietest tenth is below it.
    A small gap means nothing ever goes quiet, which is what a band under the speaker looks like."""
    lv = np.asarray(levels_db, dtype=float)
    level = 10 * np.log10(np.mean(10 ** (lv / 10)) + 1e-12)
    return float(level), float(level - np.percentile(lv, 10))


REJOIN_SECONDS = 2.0  # what a forced cut leaves behind is joined to the line again when it is at most this long
REJOIN_MAX = 28.0     # ... and the two together fit in the 30 s Whisper hears at once

BAND_HOLD = 1.0  # seconds band_playing has to stay true before lines are cut shorter


def band_playing(chunks, gap_db, min_level_db, n=30):
    """
    True while a steady band seems to be playing under the last n chunks (3 s): the
    quietest tenth is within gap_db of the overall level, and it is loud enough that
    it is not just a quiet room. A band never pauses, so lines run to the length
    limit; callers use this to cut them shorter.
    """
    if len(chunks) < n:
        return False
    level, gap = steadiness([dbfs(c) for c in chunks[-n:]])
    return bool(level > min_level_db and gap < gap_db)


def pause_split(chunks, search, threshold_db, rel_db=15.0):
    """
    Index j such that chunks[:j] end one line and chunks[j:] begin the next, at a
    real pause: two quiet chunks (0.2 s) in a row within the last `search` seconds,
    the first one ending the line and the second one starting the next, so both
    keep a little silence. "Quiet" is below the silence threshold or rel_db under
    the audio's own loud parts. One quiet chunk is not enough: the closure of a
    consonant inside a word (the "t" in "Testament") looks the same, and cutting
    there clips the word. Returns None when there is no such pause.
    """
    n = len(chunks)
    total = sum(len(c) for c in chunks) / SR
    win = min(float(search), 0.4 * total)
    if n < 6 or win <= 0:
        return None
    k, acc = 0, 0.0
    while k < n and acc < win:
        k += 1
        acc += len(chunks[n - k]) / SR
    lv = [dbfs(c) for c in chunks]
    limit = max(threshold_db, float(np.percentile(lv, 90)) - rel_db)
    best, best_v = None, None
    for i in range(max(n - k, 1), n - 1):
        v = max(lv[i], lv[i + 1])
        if v < limit and (best_v is None or v <= best_v):  # ties go to the later pause
            best, best_v = i, v
    return None if best is None else best + 1


def quietest_split(chunks, search):
    """
    Index j such that chunks[:j] should end one sentence and chunks[j:] begin the
    next: the quietest spot within the last `search` seconds of the audio. The
    search never reaches back more than 40% of the audio, so the first part stays
    a reasonable length. Returns None when there is nothing sensible to do.
    """
    n = len(chunks)
    total = sum(len(c) for c in chunks) / SR
    win = min(float(search), 0.4 * total)
    if n < 4 or win <= 0:
        return None
    k, acc = 0, 0.0
    while k < n and acc < win:
        k += 1
        acc += len(chunks[n - k]) / SR
    lo = n - k  # first chunk inside the window
    lv = [dbfs(c) for c in chunks]
    best, best_v = None, None
    for i in range(max(lo, 1), n - 1):
        # average with the neighbours so one quiet chunk inside a word doesn't win
        v = (lv[i - 1] + lv[i] + lv[i + 1]) / 3.0
        if best_v is None or v <= best_v:  # ties go to the later spot
            best, best_v = i, v
    return None if best is None else best + 1


def run(source, args, tx, on_level=None, detector=None):
    """
    detector: optional callable(chunk) -> voice probability. When given, a chunk
    only counts as speech if it is loud enough AND sounds like a voice.
    args.paused (optional): while true nothing is transcribed (muted).
    args.lyrics (optional): "line" while a song lyric is on screen, "gap" for the moment after
    one, before it is known whether the song carries on; None otherwise.
    args.previews_yield (optional): callable; while it returns true previews come less often,
    because the Spanish is waiting for the graphics chip they share.
    args.rejoin (optional): callable; false when a finished line can't be replaced any more, so the words
    a forced cut leaves behind stay a line of their own.
    args.lyrics_taken (optional): called, through tx, once what was said before a song is out.
    """
    preroll, preroll_n = deque(), 0
    buf, n_buf = [], 0
    in_speech, silence, speech_run = False, 0.0, 0.0
    uid, last_partial = 0, 0.0
    cont = False  # the current utterance continues a sentence cut by the length limit
    held = []     # audio from a gap after a lyric: speech if the lyrics don't come back
    in_song = False
    cut = None    # (audio, cont) of the line a forced cut has just ended
    band_for = 0.0  # seconds a band has been heard without a break, in the current line

    def line_audio(trim_silence):
        """The audio of the current line if it ends here, or None when there is nothing to transcribe."""
        audio = np.concatenate(buf)
        cut = round(max(0.0, trim_silence - TAIL_SECONDS) * SR)
        audio = audio[: len(audio) - cut] if cut < len(audio) else audio
        # A forced cut that lands in a pause leaves only silence behind. Given silence,
        # Whisper can write the context again, so that piece is not transcribed.
        silent_tail = cont and sum(len(c) for c in buf if dbfs(c) > args.threshold_db) \
            < args.min_speech * SR
        return audio if len(audio) >= 0.5 * SR and not silent_tail else None  # ignore blips

    def left_over(audio):
        """The line before, when `audio` is only the last words of it, cut off by the length limit."""
        allowed = getattr(args, "rejoin", None)
        if cont and cut and len(audio) <= (REJOIN_SECONDS + TAIL_SECONDS) * SR \
                and len(cut[0]) + len(audio) <= REJOIN_MAX * SR and (allowed is None or allowed()):
            return cut
        return None

    def finish(trim_silence, why="other"):
        nonlocal buf, n_buf, in_speech, silence, cut
        audio = line_audio(trim_silence)
        if audio is not None:
            tx.tail, tx.why = trim_silence, why
            tx.join = left_over(audio) if why == "pause" else None
            tx.submit_final(uid, audio, cont)
        cut = None
        buf, n_buf, in_speech, silence = [], 0, False, 0.0

    def limits():
        """(length limit, wait for a pause) now: shorter while a band plays, since no pause comes"""
        lim, grace = args.max_utt, getattr(args, "cut_grace", 2.0)
        bm = getattr(args, "band_max_utt", 0.0)
        short = min(grace, 1.0)
        secs = n_buf / SR
        # A band first heard once the short limit has already passed would cut the line there and then,
        # wherever the speaker is in a word, so that line keeps the normal limit.
        late = max(0.0, secs - bm - short)
        if bm and bm < lim and secs >= bm and band_for >= BAND_HOLD + late - 1e-6:
            return bm, short, "music"
        return lim, grace, "limit"

    def preview_every():
        yielding = getattr(args, "previews_yield", None)
        return max(args.partial_every, YIELD_EVERY) if yielding and yielding() else args.partial_every

    def forced_cut(lim, grace, why):
        """
        The line is at its length limit and the speaker has not paused long enough
        to end it. Cut at a real pause in the last cut_search seconds. If there is
        none yet, keep listening for up to cut_grace more seconds; after that cut
        at the quietest chunk. Returns False while still waiting.
        """
        nonlocal buf, n_buf, uid, cont, silence, last_partial, cut
        search = getattr(args, "cut_search", 2.5)
        j = pause_split(buf, search, args.threshold_db)
        if j is None:
            if n_buf / SR < lim + grace:
                return False
            j = quietest_split(buf, search)
            if j is None:
                finish(0.0, why)
                return True
        head, tail = buf[:j], buf[j:]
        audio, was = np.concatenate(head), cont
        cut = None
        if len(audio) >= 0.5 * SR:
            cut = (audio, was)
            tx.tail, tx.why = sum(len(c) for c in tail) / SR, why
            tx.submit_final(uid, audio, cont)
        uid += 1  # the rest carries on the same sentence
        cont = True
        buf, n_buf = tail, sum(len(c) for c in tail)
        silence = 0.0
        last_partial = time.time()
        return True

    def reset():
        nonlocal buf, n_buf, in_speech, silence, speech_run, preroll_n
        preroll.clear()
        preroll_n = 0
        buf, n_buf = [], 0
        in_speech, silence, speech_run = False, 0.0, 0.0

    def hear(chunk, dur, loud):
        """Add one chunk to the line being captioned."""
        nonlocal buf, n_buf, in_speech, silence, speech_run, preroll_n, uid, cont, last_partial, band_for
        if not in_speech:
            preroll.append(chunk)
            preroll_n += len(chunk)
            # keep `preroll` seconds of lead-in *before* the speech that
            # triggered detection (which itself takes `min_speech` seconds)
            while preroll_n > (args.preroll + args.min_speech) * SR:
                preroll_n -= len(preroll.popleft())
            speech_run = speech_run + dur if loud else 0.0
            if speech_run >= args.min_speech:
                in_speech, uid, speech_run = True, uid + 1, 0.0
                cont = False
                buf, n_buf = list(preroll), preroll_n
                preroll.clear()
                preroll_n, silence = 0, 0.0
                last_partial = time.time()
        else:
            buf.append(chunk)
            n_buf += len(chunk)
            before, silence = silence, 0.0 if loud else silence + dur
            band = band_playing(buf, getattr(args, "band_gap_db", 6.0), getattr(args, "band_min_level_db", -32.0))
            band_for = band_for + dur if band else 0.0
            if silence >= args.hangover:
                finish(silence, "pause")
            elif n_buf / SR >= limits()[0] and forced_cut(*limits()):
                pass  # a long run-on was cut (see forced_cut)
            elif silence:
                # No preview now: it would hold up the line if this pause ends it. Once the tail a line
                # keeps has been heard, the line is complete, so it can be transcribed before that is known.
                if before < TAIL_SECONDS - 1e-6 <= silence and hasattr(tx, "submit_ahead"):
                    audio = line_audio(silence)
                    if audio is not None:
                        tx.join = left_over(audio)
                        tx.submit_ahead(uid, audio)
                        last_partial = time.time()
            elif time.time() - last_partial >= preview_every():
                tx.submit_partial(uid, np.concatenate(buf))
                last_partial = time.time()

    for chunk in source:
        dur = len(chunk) / SR
        level = dbfs(chunk)
        prob = detector(chunk) if detector else None
        voice_ok = prob is None or prob >= getattr(args, "vad_threshold", 0.5)
        loud = level > args.threshold_db and voice_ok

        if getattr(args, "paused", False):
            # Muted: keep metering, but start over and transcribe nothing.
            reset()
            held.clear()
            in_song = False
            if on_level:
                on_level(level, False, False, prob)
            continue

        lyrics = getattr(args, "lyrics", None)
        if lyrics:
            if in_speech and buf:
                finish(silence)  # said before the song began: caption it
            reset()
            taken = getattr(args, "lyrics_taken", None)
            if taken and not in_song:
                tx.submit_mark(taken)  # the first lyric waits for the sentence above
            in_song = True
            if lyrics == "gap":
                held.append((chunk, dur, loud))
            else:
                held.clear()     # the song carried on, so that gap was singing
            if on_level:
                on_level(level, False, False, prob)
            continue

        in_song = False
        if on_level:
            on_level(level, loud, in_speech, prob)
        for earlier in held:     # the lyrics are over: that gap was the start of what follows
            hear(*earlier)
        held.clear()
        hear(chunk, dur, loud)

    if in_speech and buf:  # source ended mid-utterance
        finish(0.0)
    tx.wait_idle()


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def make_emitter(logpath, sink=None):
    logf = open(logpath, "a", encoding="utf-8")

    def emit(ev):
        if ev["type"] == "final" and ev["text"]:
            logf.write(json.dumps(ev, ensure_ascii=False) + "\n")
            logf.flush()
        if sink:
            sink(ev)  # Phase 3 hooks in here
        if ev["type"] == "partial":
            print("\r\033[K… " + ev["text"][-110:], end="", flush=True)
        elif ev["text"]:
            print(f"\r\033[K{ev['text']}  \033[90m[{ev['lag']:.1f}s]\033[0m", flush=True)
        else:
            print("\r\033[K", end="", flush=True)

    return emit


def meter(source, thr):
    for chunk in source:
        db = dbfs(chunk)
        bar = "#" * max(0, int((db + 80) / 2))
        tag = "SPEECH" if db > thr else "      "
        print(f"\r{db:6.1f} dBFS {tag} {bar:<40}", end="", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", action="version", version=f"live.py {__version__}")
    ap.add_argument("--list-devices", action="store_true")
    ap.add_argument("--file")
    ap.add_argument("--start", type=float, default=0)
    ap.add_argument("--speed", type=float, default=1.0, help="replay speed")
    ap.add_argument("--device", help="name or index (see --list-devices)")
    ap.add_argument("--channel", default="0",
                    help="0-based channel index; a comma list mixes them (0,1 = Dante 1+2)")
    ap.add_argument("--meter", action="store_true", help="show input level only")
    ap.add_argument("--model", default="mlx-community/whisper-large-v3-turbo")
    ap.add_argument("--language", default="en")
    ap.add_argument("--threshold-db", type=float, default=-45.0)
    ap.add_argument("--hangover", type=float, default=0.7,
                    help="silence (s) that ends a sentence")
    ap.add_argument("--preroll", type=float, default=0.3)
    ap.add_argument("--min-speech", type=float, default=0.2)
    ap.add_argument("--max-utt", type=float, default=15.0)
    ap.add_argument("--band-max-utt", type=float, default=4.0,
                    help="line length limit while a band plays under the speaker (0 = same as --max-utt)")
    ap.add_argument("--cut-grace", type=float, default=2.0,
                    help="a forced cut may wait this many seconds past --max-utt for a real pause")
    ap.add_argument("--cut-search", type=float, default=2.5,
                    help="a forced cut looks this many seconds back for the quietest moment")
    ap.add_argument("--partial-every", type=float, default=1.5)
    ap.add_argument("--keep-silent-text", dest="silent_text", action="store_false",
                    help="do not drop short text that has no sound under it")
    ap.add_argument("--context-lines", type=int, default=1,
                    help="finished lines just before this one given to Whisper as context (0 = off, at most 4)")
    ap.add_argument("--voice-detect", action="store_true",
                    help="also require a voice-like sound (pip install silero-vad-lite)")
    ap.add_argument("--vad-threshold", type=float, default=0.5,
                    help="voice probability needed with --voice-detect")
    ap.add_argument("--log", default="transcript.jsonl")
    args = ap.parse_args()

    if args.list_devices:
        import sounddevice as sd

        print(sd.query_devices())
        return

    if args.file:
        source = file_source(args.file, args.start, args.speed)
    elif args.device is not None:
        dev = int(args.device) if args.device.isdigit() else args.device
        source = device_source(dev, [int(c) for c in args.channel.split(",")])
    else:
        sys.exit("Give --file or --device (or --list-devices).")

    try:
        if args.meter:
            meter(source, args.threshold_db)
            return
        print(f"Loading {args.model} ...", file=sys.stderr)
        fn = make_whisper_fn(args.model, args.language,
                             {"context_lines": args.context_lines,
                              "threshold_db": args.threshold_db,
                              "silent_text": args.silent_text})
        t0 = time.time()
        fn(np.zeros(SR, dtype=np.float32))  # warm-up so the first sentence is fast
        print(f"Ready ({time.time() - t0:.1f}s). Listening. Ctrl-C to stop.\n",
              file=sys.stderr)
        tx = Transcriber(fn, make_emitter(args.log))
        run(source, args, tx, detector=NeuralVad() if args.voice_detect else None)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)


if __name__ == "__main__":
    main()
