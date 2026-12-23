# PyInstaller: builds dist/SundayBridge.app on an Apple silicon Mac.
#   pyinstaller --noconfirm packaging/SundayBridge.spec
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata

root = Path(SPECPATH).parent
sys.path.insert(0, str(root))
import deploy_relay  # noqa: E402

version = re.search(r'^__version__ = "([^"]+)"', (root / "server.py").read_text(encoding="utf-8"), re.M).group(1)

# campus setup copies these to the droplet, so the app carries them as plain files too
datas = [(str(root / f), ".") for f in dict.fromkeys(deploy_relay.FILES + deploy_relay.SITE_FILES)]
binaries = []
hidden = ["bench", "selftest", "tiktoken_ext.openai_public"]
for package in ("AVFoundation", "mlx", "mlx_whisper", "mlx_lm", "silero_vad_lite", "sentencepiece", "_sounddevice_data",
                "spacy", "en_core_web_sm", "thinc", "wordfreq", "spacy_legacy", "spacy_loggers", "srsly"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h
datas += collect_data_files("transformers", include_py_files=True)  # it reads its own source to load models
hidden += ["transformers.models.marian.modeling_marian", "transformers.models.marian.tokenization_marian"]
# transformers needs this to load a model; it reads its own source files and package details
d, b, h = collect_all("kernels", include_py_files=True)
datas += d + copy_metadata("kernels", recursive=True)
binaries += b
hidden += h
for package in ("transformers", "tokenizers", "huggingface_hub", "safetensors", "numpy", "regex",
                "requests", "tqdm", "filelock", "pyyaml", "packaging", "torch", "spacy", "en_core_web_sm", "thinc",
                "spacy_legacy", "spacy_loggers", "wordfreq"):
    try:
        datas += copy_metadata(package)
    except Exception:  # noqa: BLE001  (not every version depends on all of these)
        pass

a = Analysis([str(root / "sundaybridge.py")], pathex=[str(root)], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter", "matplotlib", "jiwer"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="SundayBridge", console=False, target_arch="arm64")
coll = COLLECT(exe, a.binaries, a.datas, name="SundayBridge")
app = BUNDLE(
    coll,
    name="SundayBridge.app",
    bundle_identifier="church.sundaybridge",
    version=version,
    info_plist={
        "CFBundleShortVersionString": version,
        "LSMinimumSystemVersion": "15.0",
        "NSHighResolutionCapable": True,
        "NSMicrophoneUsageDescription": "SundayBridge listens to the chosen audio input to write live captions.",
        "NSLocalNetworkUsageDescription": "SundayBridge serves captions to phones and receives lyrics from AbleSet.",
        # the window and the phones on this network use plain http
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
    },
)
