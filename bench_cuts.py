#!/usr/bin/env python3
"""
How much accuracy do the live cuts cost, and does giving Whisper the previous
line as context help? Replays a clip through the same pipeline as the live
captions (silence detection, forced cuts, filters) as fast as the Mac can, once
per context setting, and compares each result with a reference.

Usage:
  python bench_cuts.py service.wav --start 600 --duration 300
  python bench_cuts.py service.wav --start 600 --duration 300 --reference ref.txt
  python bench_cuts.py service.wav --context-words 0 15 30 60 --max-utt 7

Settings come from settings.json (the operator panel's saved values: model,
vocabulary hint, hangover, max_utt, ...). Anything you give on the command line
wins. Voice detection (neural) is not used here, only loudness.

Reference = your hand-corrected ref.txt if you give one (best). Without it, the
reference is Whisper run once over the whole clip, so the numbers then mean
"how far the live lines are from a one-piece transcription", not true accuracy.

Prints, for each setting: number of lines, average words per line, and the word
error rate against the reference. Lower is better. Transcripts are saved in
out/cuts-ctx<N>.txt (one line per caption line) so you can read them side by side,
and everything the filters removed, with the reason, in out/cuts-ctx<N>-dropped.txt.
"""
import argparse
import itertools
import json
import os
import sys
import time
import types

import numpy as np

import bench
import live
import paths

KEYS = ["model", "language", "prompt", "threshold_db", "hangover", "preroll",
        "min_speech", "max_utt", "cut_search", "cut_grace", "max_no_speech", "min_logprob",
        "max_compression", "drop_annotations", "blocklist", "min_words", "silent_text",
        "band_max_utt", "band_gap_db", "band_min_level_db"]


def load_settings(path):
    d = {}
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if d.get("vad_mode") == "neural":
            print("Note: settings.json uses neural voice detection; this benchmark "
                  "uses loudness only.", file=sys.stderr)
    return {k: d[k] for k in KEYS if k in d}


def replay(clip, start, duration, cfg, fn, times=None):
    """Run the live pipeline over the clip; return the list of caption lines.
    times, if given, gets the clip time (s) at which each line was sent to Whisper."""
    lines = []
    pos = [0]

    def emit(ev):
        if ev["type"] == "final" and ev["text"]:
            lines.append(ev["text"])

    tx = live.Transcriber(fn, emit)
    tx.submit_ahead = lambda *a: None  # a head start changes when a line is ready, not what it says
    if times is not None:
        send = tx.submit_final

        def timed(*a, **k):
            times.append(start + pos[0] / 10)
            return send(*a, **k)
        tx.submit_final = timed
    args = types.SimpleNamespace(
        threshold_db=cfg["threshold_db"], hangover=cfg["hangover"],
        preroll=cfg["preroll"], min_speech=cfg["min_speech"], max_utt=cfg["max_utt"],
        cut_search=cfg["cut_search"], cut_grace=cfg.get("cut_grace", 2.0), partial_every=1e9,
        band_max_utt=cfg.get("band_max_utt", 4.0), band_gap_db=cfg.get("band_gap_db", 6.0),
        band_min_level_db=cfg.get("band_min_level_db", -32.0))  # no live previews here
    gen = live.file_source(clip, start, 1e6)           # as fast as possible
    sliced = itertools.islice(gen, int(duration * 10))  # 10 chunks per second

    def counted():
        for c in sliced:
            pos[0] += 1
            yield c
    src = counted()
    try:
        live.run(src, args, tx)
    finally:
        tx.close()
        gen.close()  # stops ffmpeg
    return lines


def write_stats(path, stats, times):
    """One row per Whisper segment. Fill the first column with S (spoken) or M (sung/music)."""
    cols = ["label", "time", "kept", "why_dropped", "no_speech", "logprob", "level_db",
            "floor_db", "flatness", "text"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for i, recs in enumerate(stats):
            t = times[i] if i < len(times) else 0.0
            for r in recs:
                f.write("\t".join([
                    "", f"{int(t // 60)}:{int(t % 60):02d}", "n" if r["dropped"] else "y",
                    r["dropped"], f"{r['ns']:.2f}", f"{r['lp']:.2f}", f"{r['level_db']:.0f}",
                    f"{r['floor_db']:.0f}", f"{r['flat']:.3f}", r["text"]]) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--start", type=float, default=0)
    ap.add_argument("--duration", type=float, default=300)
    ap.add_argument("--reference", help="hand-corrected transcript .txt")
    ap.add_argument("--settings", default=str(paths.data_dir() / "settings.json"))
    ap.add_argument("--context-words", type=int, nargs="*", default=[0, 30])
    ap.add_argument("--max-utt", type=float)
    ap.add_argument("--hangover", type=float)
    ap.add_argument("--cut-search", type=float)
    ap.add_argument("--cut-grace", type=float)
    ap.add_argument("--model")
    ap.add_argument("--stats", action="store_true",
                    help="also write out/cuts-ctx<N>-stats.tsv: every line with the model's "
                         "scores, loudness and sound features, for tuning music handling")
    args = ap.parse_args()

    try:
        import jiwer
        import mlx_whisper  # noqa: F401
    except ImportError:
        sys.exit("Missing dependency. Run: pip install mlx-whisper jiwer")

    cfg = {"model": "mlx-community/whisper-large-v3-turbo", "language": "en",
           "prompt": bench.INITIAL_PROMPT, "threshold_db": -45.0, "hangover": 0.7,
           "preroll": 0.3, "min_speech": 0.2, "max_utt": 15.0, "cut_search": 2.5, "cut_grace": 2.0,
           "max_no_speech": 0.6, "min_logprob": -1.0, "max_compression": 2.4,
           "drop_annotations": True, "blocklist": "", "min_words": 1,
           "silent_text": True}
    cfg.update(load_settings(args.settings))
    for k in ("max_utt", "hangover", "cut_search", "cut_grace", "model"):
        v = getattr(args, k)
        if v is not None:
            cfg[k] = v
    os.makedirs("out", exist_ok=True)

    print(f"Clip: {args.duration:.0f}s from {args.audio} at {args.start:.0f}s")
    print(f"Model {cfg['model']}, forced cut at {cfg['max_utt']}s "
          f"(looks back {cfg['cut_search']}s, waits up to {cfg['cut_grace']}s more "
          f"for a pause), pause {cfg['hangover']}s\n")

    if args.reference:
        with open(args.reference, encoding="utf-8") as f:
            ref_text = f.read()
        ref_label = "your reference"
    else:
        clip = bench.cut_clip(args.audio, args.start, args.duration, "clip.wav")
        t0 = time.time()
        r = mlx_whisper.transcribe(
            clip, path_or_hf_repo=cfg["model"], language=cfg["language"],
            initial_prompt=cfg["prompt"], condition_on_previous_text=False,
            temperature=0.0)
        ref_text = r["text"]
        ref_label = "whole-clip Whisper run"
        with open("out/cuts-whole-clip.txt", "w", encoding="utf-8") as f:
            f.write(ref_text.strip())
        print(f"Reference: one Whisper run over the whole clip ({time.time() - t0:.0f}s)")
    ref = bench.normalize(ref_text)

    print(f"\n{'context words':>14}{'lines':>8}{'words/line':>12}{'time(s)':>9}"
          f"{'dropped':>9}{'WER vs ' + ref_label:>30}")
    for n in args.context_words:
        run_cfg = dict(cfg, context_words=n)
        drops, stats, times = [], [], []
        fn = live.make_whisper_fn(cfg["model"], cfg["language"], run_cfg,
                                  on_drop=lambda t, r, d=drops: d.append(f"{t}   [{r}]"),
                                  on_stats=(lambda recs, s=stats: s.append(recs)) if args.stats else None)
        fn(np.zeros(live.SR, dtype=np.float32))  # warm-up
        stats.clear()
        t0 = time.time()
        lines = replay(args.audio, args.start, args.duration, cfg, fn, times)
        dt = time.time() - t0
        if args.stats:
            write_stats(f"out/cuts-ctx{n}-stats.tsv", stats, times)
        text = " ".join(lines)
        wer = jiwer.wer(ref, bench.normalize(text)) * 100 if ref and text else float("nan")
        wpl = len(text.split()) / max(1, len(lines))
        with open(f"out/cuts-ctx{n}.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        with open(f"out/cuts-ctx{n}-dropped.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(drops) + ("\n" if drops else ""))
        print(f"{n:>14}{len(lines):>8}{wpl:>12.1f}{dt:>9.0f}{len(drops):>9}{wer:>29.1f}%")

    print("\nTranscripts saved in ./out/cuts-ctx<N>.txt, and the text the filters removed (with the\nreason) in ./out/cuts-ctx<N>-dropped.txt. Differences of a point or two "
          "are noise on a 5-minute clip;\nread the lines where the settings disagree.")


if __name__ == "__main__":
    main()
