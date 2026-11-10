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
"""
import argparse
import json
import re
import subprocess
import sys
import threading
import time
from collections import deque
from math import gcd

import numpy as np

SR = 16000  # Whisper's sample rate

# Reuse the church vocabulary you edited in bench.py.
try:
    from bench import INITIAL_PROMPT
except Exception:  # noqa: BLE001
    INITIAL_PROMPT = "This audio contains background music and ambient noise. Do not transcribe background music, melody, or instrumental sections. Only transcribe clear spoken words. If there is silence or only music, output nothing."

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
        while stop is None or not stop.is_set():
            try:
                yield to16k(q.get(timeout=0.5), rate)
            except queue.Empty:
                continue


# --------------------------------------------------------------------------
# Transcription worker
# --------------------------------------------------------------------------
class Transcriber(threading.Thread):
    """
    One worker thread. Finals are never dropped. Only the newest partial is
    kept, so a slow model never builds up a backlog of stale partials.
    """

    def __init__(self, fn, emit):
        super().__init__(daemon=True)
        self.fn, self.emit = fn, emit
        self.cv = threading.Condition()
        self.finals, self.partial, self.busy = deque(), None, False
        self.closed = False
        self.start()

    def submit_final(self, uid, audio):
        with self.cv:
            if self.partial and self.partial[0] == uid:
                self.partial = None
            self.finals.append((uid, audio, time.time()))
            self.cv.notify_all()

    def submit_partial(self, uid, audio):
        with self.cv:
            self.partial = (uid, audio, time.time())
            self.cv.notify_all()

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
                    uid, audio, t0 = self.finals.popleft()
                else:
                    kind = "partial"
                    uid, audio, t0 = self.partial
                    self.partial = None
                self.busy = True
            try:
                text = self.fn(audio)
            except Exception as e:  # noqa: BLE001
                print(f"\n[transcribe error] {e}", file=sys.stderr)
                text = ""
            if kind == "final" or text:
                self.emit({"type": kind, "id": uid, "text": text,
                           "t": time.time(), "lag": time.time() - t0})
            with self.cv:
                self.busy = False
                self.cv.notify_all()


class NullTranscriber:
    """Stand-in used for meter-only monitoring (no model loaded)."""

    def submit_final(self, uid, audio):
        pass

    def submit_partial(self, uid, audio):
        pass

    def wait_idle(self):
        pass

    def close(self):
        pass


def make_whisper_fn(model, language, cfg=None):
    """
    cfg: optional dict that is read on every call, so the prompt and the
    extra blocklist can be changed while running.
    """
    import mlx_whisper

    cfg = cfg if cfg is not None else {}

    def fn(audio):
        r = mlx_whisper.transcribe(
            audio.astype(np.float32),
            path_or_hf_repo=model,
            language=language,
            initial_prompt=cfg.get("prompt", INITIAL_PROMPT),
            condition_on_previous_text=False,
            temperature=0.0,
        )
        parts = []
        for s in r.get("segments", []):
            if s.get("no_speech_prob", 0) > 0.6 and s.get("avg_logprob", 0) < -1.0:
                continue  # model thinks this is not speech
            parts.append(s["text"].strip())
        text = " ".join(p for p in parts if p).strip()
        extra = {normalize(x) for x in str(cfg.get("blocklist", "")).splitlines()
                 if x.strip()}
        return "" if normalize(text) in HALLUCINATIONS | extra else text

    return fn


# --------------------------------------------------------------------------
# Voice activity detection + utterance segmentation
# --------------------------------------------------------------------------
def run(source, args, tx, on_level=None):
    preroll, preroll_n = deque(), 0
    buf, n_buf = [], 0
    in_speech, silence, speech_run = False, 0.0, 0.0
    uid, last_partial = 0, 0.0

    def finish(trim_silence):
        nonlocal buf, n_buf, in_speech, silence
        audio = np.concatenate(buf)
        cut = int(max(0.0, trim_silence - 0.3) * SR)  # keep 0.3 s of tail
        audio = audio[: len(audio) - cut] if cut < len(audio) else audio
        if len(audio) >= 0.5 * SR:  # ignore blips
            tx.submit_final(uid, audio)
        buf, n_buf, in_speech, silence = [], 0, False, 0.0

    for chunk in source:
        dur = len(chunk) / SR
        level = dbfs(chunk)
        loud = level > args.threshold_db
        if on_level:
            on_level(level, loud, in_speech)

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
                buf, n_buf = list(preroll), preroll_n
                preroll.clear()
                preroll_n, silence = 0, 0.0
                last_partial = time.time()
        else:
            buf.append(chunk)
            n_buf += len(chunk)
            silence = 0.0 if loud else silence + dur
            if silence >= args.hangover:
                finish(silence)
            elif n_buf / SR >= args.max_utt:
                finish(0.0)  # long run-on: force a cut
            elif time.time() - last_partial >= args.partial_every:
                tx.submit_partial(uid, np.concatenate(buf))
                last_partial = time.time()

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
    ap.add_argument("--partial-every", type=float, default=1.5)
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
        fn = make_whisper_fn(args.model, args.language)
        t0 = time.time()
        fn(np.zeros(SR, dtype=np.float32))  # warm-up so the first sentence is fast
        print(f"Ready ({time.time() - t0:.1f}s). Listening. Ctrl-C to stop.\n",
              file=sys.stderr)
        tx = Transcriber(fn, make_emitter(args.log))
        run(source, args, tx)
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)


if __name__ == "__main__":
    main()
