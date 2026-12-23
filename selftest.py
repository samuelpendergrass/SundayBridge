"""
Run by the build to check that the packaged app has everything it needs:

  SundayBridge.app/Contents/MacOS/SundayBridge --self-test            parts present, window page served
  ... --self-test --models    also transcribes and translates with small models (downloads them)

It uses a throwaway data folder and never opens a window or the microphone.
"""
import importlib
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

PARTS = ("AppKit", "Foundation", "WebKit", "AVFoundation", "objc", "numpy", "scipy.signal", "sounddevice",
         "silero_vad_lite", "mlx.core", "mlx_whisper", "mlx_lm", "torch", "sentencepiece",
         "transformers", "bench", "server")


def main(argv):
    tmp = Path(tempfile.mkdtemp())
    os.environ["SUNDAYBRIDGE_DATA"] = str(tmp)
    import paths

    if paths.PACKAGED:
        import sundaybridge

        sundaybridge.set_up_packaged_environment()

    for name in PARTS:
        importlib.import_module(name)
        print(f"ok  import {name}", flush=True)

    # imports that these libraries only make when they are first used
    from mlx_lm import generate, load  # noqa: F401
    from transformers import MarianConfig, MarianMTModel, MarianTokenizer  # noqa: F401

    MarianMTModel(MarianConfig(vocab_size=64, d_model=16, encoder_layers=1, decoder_layers=1,
                               encoder_attention_heads=2, decoder_attention_heads=2,
                               encoder_ffn_dim=16, decoder_ffn_dim=16, pad_token_id=0))
    from silero_vad_lite import SileroVAD

    SileroVAD(16000)
    print("ok  translation and voice detection load", flush=True)

    import finder

    found = finder.find("As Eugene Peterson writes, God moved into the neighborhood.")
    assert any(w["text"] == "Eugene Peterson" for w in found["names"]), found
    print("ok  manuscript word finder", flush=True)

    import deploy_relay

    missing = [f for f in deploy_relay.FILES + deploy_relay.SITE_FILES if not (deploy_relay.HERE / f).is_file()]
    assert not missing, f"campus setup would have nothing to copy: {missing}"
    print("ok  relay files for campus setup", flush=True)

    import server

    app = server.build(tmp / "settings.json")
    app.local_key = "self-test"
    pub, op = server.serve(app, ("127.0.0.1", 0), ("127.0.0.1", 0))
    url = f"http://127.0.0.1:{op.server_address[1]}/app?key=self-test"
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
    assert "<title>SundayBridge</title>" in opener.open(url, timeout=10).read().decode()
    pub.shutdown()
    op.shutdown()
    print("ok  app window page", flush=True)

    if "--models" in argv:
        models()
    print("self-test passed", flush=True)


def models():
    """The real code paths with the smallest models. On the CPU: build machines have no usable GPU."""
    import mlx.core as mx
    import numpy as np

    mx.set_default_device(mx.cpu)
    import live
    import translate

    fn = live.make_whisper_fn("mlx-community/whisper-tiny", "en", {"band_filter": False})
    fn(np.zeros(live.SR, dtype=np.float32))
    print("ok  Whisper runs", flush=True)
    spanish = translate.make_translator("marian").translate("The church is open today.")
    assert spanish, "no Spanish came back"
    print(f"ok  Marian translates: {spanish}", flush=True)
