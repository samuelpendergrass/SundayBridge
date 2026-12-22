"""Always correct rules and the glossary, mostly around apostrophes. Run: python test_corrections.py"""
import json
import tempfile
from pathlib import Path

import server
import translate

tmp = Path(tempfile.mkdtemp())
settings = server.Settings(tmp / "settings.json")
op, pub = server.Hub(), server.Hub()
eng = server.Engine(settings, op, pub, logpath=tmp / "transcript.jsonl")


def fix(rules, text):
    settings.update({"corrections": rules})  # read again on the next line, no restart
    return eng._fix(text)


# Whichever apostrophe the rule and the caption use
for rule in ("jesus's => jesus'", "jesus’s => jesus’", "jesus’s => jesus'", "Jesus’s => Jesus’"):
    assert fix(rule, "In Jesus's name.") == "In Jesus' name.", rule
    assert fix(rule, "In Jesus’s name.") == "In Jesus’ name.", rule
    assert fix(rule, "It is Jesus's.") == "It is Jesus'.", rule
assert fix("yall => y’all", "Hey yall") == "Hey y’all"
assert fix("moses' => Moses's", "By Moses' hand") == "By Moses's hand"   # the rule ends in one
assert fix("’til => until", "Wait 'til then") == "Wait until then"      # or starts with one
assert fix("jesus' => X", "Jesus's name") == "Jesus's name"             # whole words only
assert fix("cat => dog", "concatenate") == "concatenate"

# Capitals
assert fix("worshipped => worshiped", "Worshipped, and worshipped") == "Worshiped, and worshiped"
assert fix("holy spirit's => holy spirits", "The Holy Spirit's") == "The Holy Spirits"
assert fix("gonna => going to", "Gonna Go") == "Going to Go"
assert fix("pastor john => Pastor Jon", "pastor john") == "Pastor Jon"
assert fix("iphone => iPhone", "Iphone") == "iPhone"
assert fix("Amen => amen", "Amen") == "amen"
assert fix("um =>", "Um yes") == " yes"

# Previews and finished lines both go through it
settings.update({"corrections": "jesus’s => jesus’", "publish": True})
seen = []
pub.publish = lambda ev: seen.append((ev["type"], ev["text"]))
for kind in ("partial", "final"):
    eng._emit({"type": kind, "id": 1, "text": "Jesus's love", "t": 0, "lag": 0.1})
assert seen == [("partial", "Jesus' love"), ("final", "Jesus' love")], seen

# Text cleanup: people read it and it is translated, but Whisper never sees it
class Seen:
    enabled = True

    def remember(self, text):
        self.context = text

    def add(self, text, cont):
        self.translated = text
        return None, False


eng.fn = eng.groups = eng.trans = spy = Seen()
settings.update({"corrections": "pastor john => Pastor Jon", "screen_rules": "jesus’s => jesus’"})
eng._emit({"type": "partial", "id": 2, "text": "Jesus's name", "t": 0, "lag": 0.1})
assert seen[-1] == ("partial", "Jesus' name")
eng._emit({"type": "final", "id": 2, "text": "Pastor John in Jesus's name...", "t": 0, "lag": 0.1})
assert seen[-1] == ("final", "Pastor Jon in Jesus' name"), seen[-1]
assert spy.context == "Pastor Jon in Jesus's name", spy.context
assert spy.translated == "Pastor Jon in Jesus' name", spy.translated
eng._emit({"type": "final", "id": 3, "text": "Jesus is here...", "t": 0, "lag": 0.1})
assert seen[-1] == ("final", "Jesus is here") and spy.context == "Jesus is here"
eng.fn = eng.groups = eng.trans = None
log = [json.loads(x) for x in (tmp / "transcript.jsonl").read_text(encoding="utf-8").splitlines()][-2:]
assert log[0]["heard"] == "Pastor John in Jesus's name..." and "heard" not in log[1], log

# The Español glossary matches the same way
rules = translate.parse_glossary("god’s word => la Palabra")
assert translate.apply_glossary("God's Word", rules) == "la Palabra"
masked, marks = translate.protect("Read God's Word.", rules)
assert "God" not in masked and translate.restore(masked, marks) == "Read la Palabra."
print("corrections ok")
