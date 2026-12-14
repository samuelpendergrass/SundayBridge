"""Suggestions from a manuscript: names first, known words left out, nothing added by itself.
Run: python test_finder.py   (skipped without the word finder's packages)"""
import tempfile
import zipfile
from pathlib import Path

import finder
import relay_setup
import server

tmp = Path(tempfile.mkdtemp())
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
LINES = ["As Eugene Peterson writes, God moved into the neighborhood.",
         "Leon Morris says the Pharisees were offended. Morris is right.",
         "That takes volitional effort w/ your oikos."]


def docx(path, lines):
    body = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in lines)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
    return str(path)


path = docx(tmp / "sermon.docx", LINES)
assert finder.read_text(path).splitlines() == LINES
for bad in (tmp / "a.pdf", tmp / "broken.docx"):
    bad.write_bytes(b"not a document")
    try:
        finder.read_text(bad)
        raise AssertionError(bad)
    except ValueError:
        pass

try:
    import en_core_web_sm  # noqa: F401
    import wordfreq  # noqa: F401
except ImportError:
    raise SystemExit("finder: file reading ok; packages missing, finding skipped")

got = finder.find(finder.read_text(path))
names = [w["text"] for w in got["names"]]
assert "Eugene Peterson" in names and "Leon Morris" in names and "Morris" not in names, names
assert "God" not in names and "volitional" in [w["text"] for w in got["words"]], got
assert "Peterson" in got["names"][names.index("Eugene Peterson")]["context"]
less = finder.find(finder.read_text(path), "Terms: oikos, Leon Morris.")
assert "Leon Morris" not in [w["text"] for w in less["names"]] and "oikos" not in [w["text"] for w in less["words"]]

# the page's action: only in the app, Cancel does nothing, nothing is added
s = server.Settings(tmp / "app.json")
hub = server.Hub()
app = server.App(s, server.Engine(s, server.Hub(), hub), server.Hub(), hub, logo_path=tmp / "logo.dat")
ask = {"action": "manuscript", "date": "2030-06-02"}
try:
    server.words_action(app, ask)
    raise AssertionError("outside the app")
except ValueError:
    pass
app.local_key = "k"
relay_setup.choose_file = lambda prompt: None
assert server.words_action(app, ask) == {"found": None}
relay_setup.choose_file = lambda prompt: path
found = server.words_action(app, ask)["found"]
assert found["file"] == "sermon.docx" and found["names"] and app.words.words("2030-06-02") == []
print("finder ok")
