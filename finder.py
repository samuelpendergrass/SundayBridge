"""
Words from a pastor's manuscript worth adding for the weekend: names first (most are quoted authors), then
unusual words. It runs on this Mac (spaCy's small English model and a word-frequency list); nothing is sent
anywhere, and nothing is added until someone ticks it.
"""
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

MAX_FILE = 5_000_000      # bytes of text; a manuscript is far smaller
MAX_NAMES, MAX_WORDS = 40, 20
RARE, ORDINARY = 2.1, 4.0  # word-frequency (Zipf) scores: rarer than RARE is unusual, above ORDINARY is everyday
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_LABELS = ("PERSON", "ORG", "GPE", "LOC", "FAC", "EVENT", "NORP", "WORK_OF_ART", "PRODUCT")

# Church words the speech model already knows.
_KNOWN = set("""genesis exodus leviticus numbers deuteronomy joshua judges ruth samuel kings chronicles ezra nehemiah
esther job psalm psalms proverbs ecclesiastes isaiah jeremiah lamentations ezekiel daniel matthew mark luke john acts
romans corinthians galatians ephesians philippians colossians thessalonians timothy titus philemon hebrews james peter
jude revelation jesus christ christian christians christianity god lord spirit holy messiah creator savior father son
mary joseph paul moses david abraham jerusalem israel bethlehem judean jew jews jewish gentile gentiles passover
apostle apostles disciple disciples gospel gospels bible bibles scripture scriptures testament church churches
christmas easter advent old testament intro stanza amen hallelujah satan heaven kingdom pastor sunday saturday today tonight""".split())


def read_text(path):
    """The text of a .docx (with its footnotes) or .txt file."""
    path = Path(path)
    kind = path.suffix.lower()
    if kind not in (".docx", ".txt", ".md"):
        raise ValueError("Choose a Word (.docx) or plain text file. Save other kinds as .docx first.")
    try:
        if kind != ".docx":
            if path.stat().st_size > MAX_FILE:
                raise ValueError("That file is too large to be a manuscript.")
            return path.read_text(encoding="utf-8", errors="replace")
        out = []
        with zipfile.ZipFile(path) as z:
            for name in ("word/document.xml", "word/footnotes.xml"):
                if name not in z.namelist():
                    continue
                if z.getinfo(name).file_size > MAX_FILE * 4:
                    raise ValueError("That file is too large to be a manuscript.")
                for p in ET.fromstring(z.read(name)).iter(_W + "p"):
                    out.append("".join((t.text or "") if t.tag == _W + "t" else " "
                                       for t in p.iter() if t.tag in (_W + "t", _W + "tab", _W + "br")))
        return "\n".join(out)
    except (OSError, zipfile.BadZipFile, ET.ParseError) as e:
        raise ValueError(f"Couldn't read that file ({type(e).__name__}).") from None


_nlp = None


def _model():
    global _nlp
    if _nlp is None:
        import en_core_web_sm

        _nlp = en_core_web_sm.load(disable=["lemmatizer"])
    return _nlp


def _snippet(line, at, end):
    a, b = max(0, at - 30), min(len(line), end + 30)
    if a:
        a = line.find(" ", a, at) + 1 or a
    if b < len(line):
        b = line.rfind(" ", end, b) if line.rfind(" ", end, b) > 0 else b
    return ("…" if a else "") + line[a:b].strip() + ("…" if b < len(line) else "")


def find(text, known=""):
    """{"names": [{"text", "context"}], "words": [...]}; `known` is text whose words are already covered."""
    from wordfreq import zipf_frequency as freq

    text = re.sub(r"\bw/", "with ", text.replace("’", "'").replace("‘", "'"))
    have = " " + " ".join(re.findall(r"[\w']+", known.lower().replace("’", "'"))) + " "

    def covered(s):
        return f" {' '.join(re.findall(r'[a-z0-9_]+', s.lower().replace(chr(39), ' ')))} " in have.replace("'", " ")

    names, words, context, person = Counter(), Counter(), {}, set()
    spelled = {}
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for line, doc in zip(lines, _model().pipe(lines)):
        for e in doc.ents:
            if e.label_ not in _LABELS:
                continue
            s = re.sub(r"'s\b|\d[\d:\-–]*|[\[\](){}\"“”]", " ", e.text)
            s = " ".join(s.split()).strip(" -–—&'.,;:!?")
            s = re.sub(r"^(?:the|a|an|and|but)\s+", "", s, flags=re.I)
            s = re.sub(r"\s+(?:with|and|of|ff)$", "", s, flags=re.I)
            parts = re.findall(r"[A-Za-z][A-Za-z'.]*", s)
            if not parts or len(parts) > 5 or not any(c.isupper() for c in s):
                continue
            plain = [w.lower().strip(".'") for w in parts]
            if all(w in _KNOWN or len(w) < 2 for w in plain) or (
                    e.label_ != "PERSON" and any(w in _KNOWN for w in plain)
                    and all(w in _KNOWN or freq(w, "en") > ORDINARY for w in plain)):
                continue
            # one everyday word is not worth a place, whatever the model took it for
            if len(plain) == 1 and freq(plain[0], "en") > (ORDINARY + 0.7 if e.label_ == "PERSON" else ORDINARY):
                continue
            if e.label_ not in ("PERSON", "WORK_OF_ART") and all(freq(w, "en") > ORDINARY for w in plain):
                continue
            key = s.lower()
            names[key] += 1
            spelled.setdefault(key, s)
            context.setdefault(key, _snippet(line, e.start_char, e.end_char))
            if e.label_ == "PERSON":
                person.add(key)
        for m in re.finditer(r"(?<![\w'])[a-z]{4,}(?![\w'])", line):
            w = m.group()
            if w not in _KNOWN and freq(w, "en") < RARE:
                words[w] += 1
                context.setdefault(w, _snippet(line, m.start(), m.end()))

    # "Morris" says nothing that "Leon Morris" does not
    for key in list(names):
        if any(key != other and f" {key} " in f" {other} " for other in names):
            names[key] = 0
    ordered = sorted((k for k in names if names[k] and not covered(k)),
                     key=lambda k: (k not in person, -len(k.split()) if k in person else 0, -names[k]))
    rare = [w for w, _ in words.most_common() if not covered(w) and w not in names]
    return {"names": [{"text": spelled[k], "context": context[k]} for k in ordered[:MAX_NAMES]],
            "words": [{"text": w, "context": context[w]} for w in rare[:MAX_WORDS]]}
