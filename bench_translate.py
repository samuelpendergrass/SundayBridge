#!/usr/bin/env python3
"""
Compare the Spanish translation backends on your own sentences.

Usage:
  python bench_translate.py                       # built-in sample sentences
  python bench_translate.py --from-log            # last 30 finals in the service logs
  python bench_translate.py --from-log --n 60 --log FILE.captions.jsonl
  python bench_translate.py --text sermon.txt     # one sentence per line
  python bench_translate.py --llm-model mlx-community/Qwen2.5-3B-Instruct-4bit
  python bench_translate.py --backends llm        # only one backend
  python bench_translate.py --glossary glossary.txt
  python bench_translate.py --from-log --group    # translate whole sentences, as the
                                                  # server does (lines that start in
                                                  # lower case continue the one above)

Prints per-sentence time and both translations side by side, then a summary
(average and slowest time per sentence). Results are also saved to
out/translate-<backend>.txt so you can read them in full.

What to look at:
  - Latency: live use wants the average well under 1 s and the slowest
    comfortably under ~2 s, while Whisper is also running.
  - Whether a Spanish speaker finds it natural, especially scripture phrases,
    names, and sentence fragments cut off mid-thought.
"""
import argparse
import json
import os
import sys
import time

from translate import BACKENDS, DEFAULT_MODELS, GroupTracker, join_texts, make_translator
import paths
import service_log

SAMPLES = [
    "Good morning, church. It is so good to see you all here today.",
    "Turn with me to Romans chapter eight, verse twenty-eight.",
    "For we know that all things work together for good for those who love God.",
    "Now, that doesn't mean everything that happens to us is good.",
    "Grace is not a license to sin, it is the power to say no to it.",
    "I want you to turn to your neighbor and say, God is faithful.",
    "And so Paul writes to the church in Corinth, and he says,",
    "Repentance is not just feeling sorry; it is turning around.",
    "Let's pray together. Father, we thank you for your word.",
    "If you are visiting with us this morning, we are glad you are here.",
    "There's a fellowship lunch right after the service in the gym.",
    "Whatever you're facing this week, you are not facing it alone.",
]


def load_from_log(files, n):
    """Last n finals as (text, cut_off) pairs; cut_off is live.py's "cont" mark."""
    out = []
    for path in files:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("type") == "final" and ev.get("text"):
                    out.append((ev["text"], bool(ev.get("cont"))))
    return out[-n:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backends", nargs="*", default=list(BACKENDS),
                    choices=BACKENDS)
    ap.add_argument("--from-log", action="store_true")
    ap.add_argument("--log", help="a captions file (default: every service logged on this Mac)")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--text", help="text file, one sentence per line")
    ap.add_argument("--marian-model", default=DEFAULT_MODELS["marian"])
    ap.add_argument("--llm-model", default=DEFAULT_MODELS["llm"])
    ap.add_argument("--glossary", help="file with lines like: Romans => Romanos")
    ap.add_argument("--group", action="store_true",
                    help="join lines that continue a sentence before translating")
    ap.add_argument("--no-context", action="store_true",
                    help="don't give the LLM the previous sentences")
    args = ap.parse_args()

    if args.from_log:
        pairs = load_from_log([args.log] if args.log else service_log.files_kept(paths.data_dir()), args.n)
    elif args.text:
        with open(args.text, encoding="utf-8") as f:
            pairs = [(s.strip(), False) for s in f if s.strip()]
    else:
        pairs = [(s, False) for s in SAMPLES]
    sents = [t for t, _ in pairs]
    if not sents:
        sys.exit("No sentences to translate.")
    if args.group:
        tracker, groups = GroupTracker(), []
        for s, marked in pairs:
            g, cont = tracker.add(s, marked)
            if not cont:
                groups.append(g)
        sents = [join_texts(g["texts"], g["conts"]) for g in groups]
        print(f"{len(groups)} sentences from the log lines (lines that continue the one "
              "above were joined).")
    glossary = ""
    if args.glossary:
        with open(args.glossary, encoding="utf-8") as f:
            glossary = f.read()

    models = {"marian": args.marian_model, "llm": args.llm_model}
    results, summary = {}, []
    os.makedirs("out", exist_ok=True)

    for b in args.backends:
        tr = make_translator(b, models[b])
        print(f"\n=== {b}: {tr.model}")
        t0 = time.time()
        try:
            tr.load()
        except Exception as e:  # noqa: BLE001
            print(f"  FAILED to load: {e}")
            continue
        print(f"  load + warm-up: {time.time() - t0:.1f}s "
              "(first run includes the download; run twice)")
        ctx, times, outs = [], [], []
        for s in sents:
            t1 = time.time()
            try:
                es = tr.translate(s, context=[] if args.no_context else ctx,
                                  glossary=glossary)
            except Exception as e:  # noqa: BLE001
                es = f"[error: {e}]"
            dt = time.time() - t1
            times.append(dt)
            outs.append(es)
            ctx.append((s, es))
            del ctx[:-3]
        results[b] = outs
        with open(f"out/translate-{b}.txt", "w", encoding="utf-8") as f:
            for s, es in zip(sents, outs):
                f.write(f"{s}\n{es}\n\n")
        summary.append((b, sum(times) / len(times), max(times)))
        results[b + "_t"] = times

    print("\n" + "-" * 78)
    for i, s in enumerate(sents):
        print(f"\nEN : {s}")
        for b in args.backends:
            if b in results:
                print(f"{b.upper():<6}[{results[b + '_t'][i]:.2f}s] {results[b][i]}")

    print("\n" + "-" * 78)
    print(f"{'backend':<10}{'avg s/sentence':>16}{'slowest s':>12}")
    for b, avg, mx in summary:
        print(f"{b:<10}{avg:>16.2f}{mx:>12.2f}")
    print("\nFull output saved in ./out/translate-<backend>.txt")


if __name__ == "__main__":
    main()
