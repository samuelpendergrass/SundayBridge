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

## Next phases

2. Live capture from Dante Virtual Soundcard + VAD + rolling transcription
3. Web server + phone page (English)
4. Spanish translation
5. Relay/tunnel, load test, dress rehearsal
