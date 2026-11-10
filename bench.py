#!/usr/bin/env python3
"""
Offline benchmark: run several Whisper models over a clip of your recorded
service and report speed + (optionally) accuracy.

Usage:
  python bench.py service.wav --start 600 --duration 300
  python bench.py service.wav --start 600 --duration 300 --reference ref.txt
  python bench.py service.wav --models mlx-community/whisper-small-mlx

Outputs go to ./out/<model-name>.txt so you can read and compare them.
"""
import argparse
import os
import re
import subprocess
import sys
import time

# Church vocabulary hint. Edit this: names of pastors, places, ministries,
# and theological terms your church uses. Whisper uses it as context.
INITIAL_PROMPT = (
    "Sermon at a Christian church. Terms: Jesus Christ, Holy Spirit, "
    "gospel, grace, repentance, Romans, Ephesians, Corinthians, Deuteronomy, "
    "Pastor [NAME], [CHURCH NAME]."
)

# Models to compare. Verify these repo names on huggingface.co/mlx-community
# if one fails to download; names occasionally change.
DEFAULT_MODELS = [
    "mlx-community/whisper-base-mlx",
    "mlx-community/whisper-small-mlx",
    "mlx-community/whisper-large-v3-turbo",
]


def cut_clip(src, start, duration, dst="clip.wav"):
    """Extract a 16 kHz mono clip with ffmpeg (what Whisper wants)."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(start)]
    if duration:
        cmd += ["-t", str(duration)]
    cmd += ["-i", src, "-ac", "1", "-ar", "16000", dst]
    subprocess.run(cmd, check=True)
    return dst


def normalize(text):
    text = text.lower()
    text = re.sub(r"[^a-z0-9' ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--start", type=float, default=0, help="seconds into file")
    ap.add_argument("--duration", type=float, default=300, help="clip length, seconds")
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--reference", help="hand-corrected transcript .txt for WER")
    ap.add_argument("--language", default="en")
    args = ap.parse_args()

    try:
        import mlx_whisper
    except ImportError:
        sys.exit("Missing dependency. Run: pip install mlx-whisper jiwer")

    os.makedirs("out", exist_ok=True)
    clip = cut_clip(args.audio, args.start, args.duration)
    clip_len = args.duration

    ref = None
    if args.reference:
        import jiwer
        with open(args.reference, encoding="utf-8") as f:
            ref = normalize(f.read())

    print(f"Clip: {clip_len:.0f}s from {args.audio} at {args.start:.0f}s\n")
    print(f"{'model':<45}{'time(s)':>9}{'RTF':>8}{'WER':>8}")

    for model in args.models:
        t0 = time.time()
        try:
            result = mlx_whisper.transcribe(
                clip,
                path_or_hf_repo=model,
                language=args.language,
                initial_prompt=INITIAL_PROMPT,
                condition_on_previous_text=False,  # reduces runaway hallucination
                temperature=0.0,
            )
        except Exception as e:  # noqa: BLE001
            print(f"{model:<45}  FAILED: {e}")
            continue
        elapsed = time.time() - t0
        text = result["text"].strip()

        name = model.split("/")[-1]
        with open(f"out/{name}.txt", "w", encoding="utf-8") as f:
            f.write(text)

        wer = ""
        if ref:
            wer = f"{jiwer.wer(ref, normalize(text)) * 100:.1f}%"
        # RTF = processing time / audio time. Under 1.0 means faster than
        # real time. First run includes model download/load, so run twice.
        print(f"{model:<45}{elapsed:>9.1f}{elapsed / clip_len:>8.2f}{wer:>8}")

    print("\nTranscripts saved in ./out/")


if __name__ == "__main__":
    main()
