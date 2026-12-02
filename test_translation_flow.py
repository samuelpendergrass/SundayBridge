#!/usr/bin/env python3
"""
Checks the translation plumbing without any model: a stub translator stands in
for Marian / the LLM. Run:  python test_translation_flow.py
"""
import json
import os
import tempfile
import time

import translate


class Stub(translate.Translator):
    name = "stub"
    delay = 0.0

    def translate(self, text, context=(), glossary=""):
        time.sleep(self.delay)
        es = "ES:" + text
        return translate.apply_glossary(es, translate.parse_glossary(glossary))


def drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def wait_for(cond, secs=3):
    t0 = time.time()
    while time.time() - t0 < secs:
        if cond():
            return True
        time.sleep(0.02)
    return False


def main():
    translate.make_translator = lambda backend, model=None: Stub(model)
    import server

    tmp = tempfile.mkdtemp()
    app = server.build(os.path.join(tmp, "settings.json"),
                       logpath=os.path.join(tmp, "t.jsonl"))
    eng = app.engine
    app.s.update({"translate": "marian", "translate_glossary": "Romans => Romanos"})

    q = app.pub_hub.subscribe()
    oq = app.op_hub.subscribe()
    eng._load_translator()
    assert eng.trans is not None, eng.warning

    eng._emit({"type": "final", "id": 1, "text": "Turn to Romans eight.", "t": 0, "lag": 0.5})
    eng._emit({"type": "final", "id": 2, "text": "Let us pray.", "t": 0, "lag": 0.5})
    assert wait_for(lambda: q.qsize() >= 4), q.qsize()
    evs = drain(q)
    finals = [e for e in evs if e["type"] == "final"]
    trs = [e for e in evs if e["type"] == "translation"]
    assert [f["seq"] for f in finals] == [1, 2], finals
    assert {t["seq"]: t["text"] for t in trs} == {
        1: "ES:Turn to Romanos eight.", 2: "ES:Let us pray."}, trs
    assert any(e["type"] == "translation" for e in drain(oq))

    # a late joiner gets the finals and then their Spanish
    q2 = app.pub_hub.subscribe()
    types = [e["type"] for e in drain(q2) if e["type"] != "status"]
    assert types == ["final", "final", "translation", "translation"], types

    # publish off: nothing reaches viewers, operator still sees Spanish
    app.s.update({"publish": False})
    eng._emit({"type": "final", "id": 3, "text": "Amen.", "t": 0, "lag": 0.1})
    assert wait_for(lambda: any(e["type"] == "translation" for e in drain(oq)))
    assert q.empty()
    app.s.update({"publish": True})

    # a slow translator skips old sentences instead of falling behind
    Stub.delay = 0.3
    eng.trans.close()
    eng._load_translator()
    for i in range(12):
        eng._emit({"type": "final", "id": 10 + i, "text": f"s{i}", "t": 0, "lag": 0})
    time.sleep(3)
    got = [e["text"] for e in drain(q) if e["type"] == "translation"]
    assert got[-1] == "ES:s11" and len(got) < 12, got
    Stub.delay = 0

    # log has translation lines that bench_translate / readers can ignore
    lines = [json.loads(x) for x in open(os.path.join(tmp, "t.jsonl"))]
    assert any(x["type"] == "translation" for x in lines)

    # a broken translator must not stop English captions
    def boom(backend, model=None):
        raise RuntimeError("no model")
    eng.trans.close()
    eng.trans = None
    translate.make_translator = boom
    eng._load_translator()
    assert eng.trans is None and eng.trans_failed and "unavailable" in eng.warning
    eng._emit({"type": "final", "id": 99, "text": "Still works.", "t": 0, "lag": 0})
    assert any(e["type"] == "final" and e["text"] == "Still works." for e in drain(q))

    # status tells the page whether to show the language button
    eng.push_status()
    assert app.pub_hub.status["translate"] is False
    eng.trans_failed = False
    eng.push_status()
    assert app.pub_hub.status["translate"] is True

    # glossary / output cleanup helpers
    assert translate.clean_output('Spanish: "Hola."') == "Hola."
    assert translate.parse_glossary("a => b\nbad\n => x") == [("a", "b")]
    # sentence splitting (Marian drops sentences when given several at once)
    assert translate.split_sentences("One two three. Four five six! Seven eight nine?") == [
        "One two three.", "Four five six!", "Seven eight nine?"]
    assert translate.split_sentences("Watch. That you.") == ["Watch. That you."]
    assert translate.split_sentences("Hello Dr. Smith is here. Amen amen amen.") == [
        "Hello Dr. Smith is here.", "Amen amen amen."]
    assert translate.split_sentences("no end punctuation here") == ["no end punctuation here"]
    assert translate.split_sentences("") == [""]
    # Marian helpers: protected names, clean-up, and the fallback path
    rules = translate.parse_glossary("High Desert Church => High Desert Church\nPaul => Pablo")
    prot, marks = translate.protect("Welcome to high desert church, said Paul.", rules)
    assert "Zq" in prot and "church" not in prot.lower() and len(marks) == 2, prot
    assert translate.restore(prot, marks) == "Welcome to High Desert Church, said Pablo."
    assert translate.tidy("¿ Por qué sigues? ¡ Sí !", "Why?") == "¿Por qué sigues? ¡Sí!"
    assert translate.tidy("Esa puerta para mí.", "that door for me.") == "esa puerta para mí."
    assert translate.tidy("Gente. Han sido.", "people. They were.") == "gente. Han sido."
    assert translate.tidy("Esa puerta.", "That door.") == "Esa puerta."
    assert translate.tidy("Pablo dijo.", "paul said.", {"Pablo"}) == "Pablo dijo."

    class FakeMarian(translate.MarianTranslator):
        calls = []

        def load(self):
            self.mdl = True

        def _run(self, pieces):
            self.calls.append(pieces)
            joined = " ".join(pieces)
            return joined.replace("Welcome", "Bienvenidos").replace("to", "a")

    fm = FakeMarian()
    out = fm.translate("Welcome to High Desert Church. Paul spoke.",
                       glossary="High Desert Church => High Desert Church\nPaul => Pablo")
    assert "High Desert Church" in out and "Pablo" in out and "Zq" not in out, out
    assert len(fm.calls) == 1 and all("Desert" not in p for p in fm.calls[0]), fm.calls

    class Mangler(FakeMarian):
        calls = []

        def _run(self, pieces):
            self.calls.append(pieces)
            return " ".join(pieces).replace("Zqax", "")  # loses the placeholder

    mg = Mangler()
    out = mg.translate("Welcome to High Desert Church.", glossary="High Desert Church => HDC")
    assert len(mg.calls) == 2 and "Desert" in mg.calls[1][0], mg.calls   # retried unprotected
    print("ok")


if __name__ == "__main__":
    main()
