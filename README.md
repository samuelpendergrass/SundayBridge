# Church live transcription: Phase 1 (offline benchmark)

## Setup (on the Mac mini)

```bash
brew install ffmpeg
python3 -m venv .venv && source .venv/bin/activate
pip install mlx-whisper jiwer
```

## Run

Pick a 5-minute stretch of the sermon (not worship music), e.g. starting at 10:00:

```bash
python bench.py service.wav --start 600 --duration 300
```

Run it twice: the first run downloads models and is slower.
Models are cached in ~/.cache/huggingface.

## Optional: measure accuracy

1. Open out/whisper-large-v3-turbo.txt (the best model's output).
2. Correct it by hand while listening to the same 5 minutes.
3. Save as ref.txt and rerun with `--reference ref.txt`.

## What to report back

- The results table (time, RTF, WER if you made a reference)
- Which model's transcript read best
- Words it got wrong (names, scripture books, terms)
- Mac mini memory pressure (Activity Monitor) during the large model run

## What the numbers mean

- RTF (real-time factor) = processing time / audio length.
  Live use needs this well under 1.0, ideally under 0.5, so there is headroom
  for translation and the web server running at the same time.
- On the 8 GB M1, expect the large model to be tight. If it is slow or swaps,
  small is the likely fallback until the M4 arrives.

## Phase 4: Spanish translation

Whisper only translates *into* English, so each finished English sentence is
translated by a second, local model. Two backends are included so you can
compare them on your own sermons:

| backend | install | size | character |
|---|---|---|---|
| `marian` (Helsinki-NLP/opus-mt-en-es) | `pip install transformers sentencepiece torch` | ~300 MB | very fast, literal |
| `llm` (MLX, default Qwen2.5-7B-Instruct 4-bit) | `pip install mlx-lm` | ~4.5 GB | slower, more natural, follows a glossary |

On an 8 GB Mac use a 3B model for `llm`:
`--llm-model mlx-community/Qwen2.5-3B-Instruct-4bit`.
(If a model repo name fails to download, check it on huggingface.co/mlx-community.)

### 1. Compare them

```bash
python bench_translate.py                      # 12 built-in sermon-style sentences
python bench_translate.py --from-log --n 40    # your real sentences from transcript.jsonl
```

It prints each sentence with both Spanish versions and the time each took, then
the average and slowest time per sentence. Aim for an average well under 1 s.
Run it twice (the first run downloads). Have a Spanish speaker read the output,
especially scripture phrases, names, and half-finished sentences.

### 2. Use it live

In the operator panel, open **Spanish translation**, choose the translator, add
a glossary (`Romans => Romanos`), then press Stop and Start (the translator
loads with the models). Viewers get an **Español / English** button. Spanish
appears a moment after the English; until then they see the English dimmed.
If translation can't load, captions continue in English and the operator
panel shows why.

Only finished sentences are translated (not the live preview). Spanish viewers
see "…" while the preview is running.

`python test_translation_flow.py` checks the plumbing without any model.

## Next phases

2. Live capture from Dante Virtual Soundcard + VAD + rolling transcription
3. Web server + phone page (English)
4. Spanish translation (done: see above; still to do: pick the winner, tune)
5. Relay/tunnel, load test, dress rehearsal
