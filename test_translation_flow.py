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
    test_guard_script()
    test_foreign_token_ids()
    test_degenerate()
    test_styles_and_thinking()
    translate.make_translator = lambda backend, model=None, style="standard": Stub(model)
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

    # latency is for this Mac only: English as measured, Spanish from the same moment until translated
    drain(oq), drain(q)
    eng._emit({"type": "final", "id": 4, "text": "Grace to you.", "t": 0, "lag": 0.5, "delay": 2.0})
    got = []
    assert wait_for(lambda: got.extend(drain(oq)) or any(e["type"] == "translation" for e in got))
    assert [e["delay"] for e in got if e["type"] == "final"] == [2.0], got
    assert [e for e in got if e["type"] == "translation"][0]["delay"] >= 2.0, got
    assert wait_for(lambda: q.qsize() >= 2) and not any("delay" in e for e in drain(q))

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
        eng._emit({"type": "final", "id": 10 + i, "text": f"S{i}", "t": 0, "lag": 0})
    time.sleep(3)
    got = [e["text"] for e in drain(q) if e["type"] == "translation"]
    assert got[-1] == "ES:S11" and len(got) < 12, got
    Stub.delay = 0

    # log has translation lines that bench_translate / readers can ignore
    lines = [json.loads(x) for x in open(os.path.join(tmp, "t.jsonl"))]
    assert any(x["type"] == "translation" for x in lines)

    # a broken translator must not stop English captions
    def boom(backend, model=None, style="standard"):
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
    # sentence groups: a lower-case line continues the previous one
    translate.make_translator = lambda backend, model=None, style="standard": Stub(model)
    eng.trans_failed = False
    app.s.update({"translate_group": True})
    eng._load_translator()
    assert eng.trans is not None
    drain(q), drain(oq)
    for i, txt in enumerate(["So in the midst of that kind of challenge.", "and persecution.",
                             "Why do you keep living?"]):
        eng._emit({"type": "final", "id": 50 + i, "text": txt, "t": 0, "lag": 0})
    assert wait_for(lambda: sum(e["type"] == "translation" for e in list(q.queue)) >= 2), list(q.queue)
    evs = drain(q)
    fin = [e for e in evs if e["type"] == "final"]
    assert [e.get("cont", False) for e in fin] == [False, True, False], fin
    tr = [e for e in evs if e["type"] == "translation"]
    last_rev = [e for e in tr if len(e["keys"]) == 2][-1]
    assert last_rev["keys"] == [fin[0]["seq"], fin[1]["seq"]], tr
    assert last_rev["text"] == "ES:So in the midst of that kind of challenge and persecution.", last_rev
    assert tr[-1]["keys"] == [fin[2]["seq"]], tr
    # a late joiner gets one Spanish event per sentence, not one per revision
    q3 = app.pub_hub.subscribe()
    late = [e for e in drain(q3) if e["type"] == "translation"]
    keys = [tuple(e["keys"]) for e in late if fin[0]["seq"] <= e["seq"] <= fin[2]["seq"]]
    assert keys == [(fin[0]["seq"], fin[1]["seq"]), (fin[2]["seq"],)], keys
    assert any(e.get("revised") for e in drain(oq) if e["type"] == "translation")

    # grouping switched off: every line stands alone
    app.s.update({"translate_group": False})
    eng.trans.close()
    eng._load_translator()
    drain(q)
    eng._emit({"type": "final", "id": 60, "text": "One thing.", "t": 0, "lag": 0})
    eng._emit({"type": "final", "id": 61, "text": "and another.", "t": 0, "lag": 0})
    assert wait_for(lambda: sum(e["type"] == "translation" for e in list(q.queue)) >= 2)
    evs = drain(q)
    assert not any(e.get("cont") for e in evs if e["type"] == "final"), evs
    assert all(len(e["keys"]) == 1 for e in evs if e["type"] == "translation"), evs
    app.s.update({"translate_group": True})

    # matching the English: no grouping, and it takes effect on the next line without a restart
    eng._load_translator()
    for n, choice in enumerate(("chunks", "rows")):
        app.s.update({"spanish_breaks": choice})
        drain(q)
        eng._emit({"type": "final", "id": 62 + 2 * n, "text": "One thing.", "t": 0, "lag": 0})
        eng._emit({"type": "final", "id": 63 + 2 * n, "text": "and another.", "t": 0, "lag": 0})
        assert wait_for(lambda: sum(e["type"] == "translation" for e in list(q.queue)) >= 2)
        evs = drain(q)
        assert not any(e.get("cont") for e in evs if e["type"] == "final"), evs
        assert all(len(e["keys"]) == 1 for e in evs if e["type"] == "translation"), evs
    eng.push_status()
    assert app.pub_hub.status["spanish_breaks"] == "rows"
    app.s.update({"spanish_breaks": "natural"})

    # a capitalized continuation (Whisper with context) is joined by the cut-off mark
    eng._load_translator()
    drain(q)
    for i, (txt, cut) in enumerate([("So in the midst.", False), ("Of that kind of challenge.", True),
                                    ("Why do you keep living?", False)]):
        eng._emit({"type": "final", "id": 70 + i, "text": txt, "cont": cut, "t": 0, "lag": 0})
    assert wait_for(lambda: any(e["type"] == "translation" and len(e["keys"]) == 2
                                for e in list(q.queue)))
    evs = drain(q)
    assert [e.get("cont", False) for e in evs if e["type"] == "final"] == [False, True, False]
    two = [e for e in evs if e["type"] == "translation" and len(e["keys"]) == 2][-1]
    assert two["text"] == "ES:So in the midst of that kind of challenge.", two

    # group helpers
    assert translate.join_texts(["So in the midst.", "Of that kind of challenge."], [False, True]) == \
        "So in the midst of that kind of challenge."
    assert translate.join_texts(["that was literally...", "...opposed to Christ, or a man."]) == \
        "that was literally opposed to Christ, or a man."
    assert translate.join_texts(["He said", "Jesus is Lord."], [False, True]) == "He said Jesus is Lord."
    assert translate.join_texts(["Then", "I am here."], [False, True]) == "Then I am here."
    assert translate.join_texts(["One.", "And two."], [False, False]) == "One. And two."
    tk0 = translate.GroupTracker()
    _, c = tk0.add("First line.")
    _, c2 = tk0.add("Of the gospel.", marked=True)
    _, c3 = tk0.add("Of another.", marked=False)
    assert (c, c2, c3) == (False, True, False)
    assert translate.join_texts(["Back to Peter.", "and persecution.", "Why? Because."]) == \
        "Back to Peter and persecution. Why? Because."
    assert translate.join_texts(["It is the-", "end of it."]) == "It is the end of it."
    tk = translate.GroupTracker(max_blocks=3, max_words=10)
    g1, c1 = tk.add("Hello there.")
    g2, c2 = tk.add("and again.")
    g3, c3 = tk.add("Next one.")
    assert (c1, c2, c3) == (False, True, False) and g1 is g2 and g3 is not g1
    tk.add("and a"); tk.add("and b"); g, c = tk.add("and c")   # max_blocks reached
    assert c is False
    _, c = tk.add("and d e f g h i j k l m n o")                # too many words
    assert c is False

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


def test_guard_script():
    from translate import guard_script, is_foreign_char
    assert guard_script("¿Dónde está el niño? Señor, ¡gracias!") == "¿Dónde está el niño? Señor, ¡gracias!"
    assert guard_script("Dios es amor 上帝 siempre.") == "Dios es amor siempre."
    assert guard_script("上帝是爱，永远。") == ""
    assert guard_script("Gracia y paz a todos ustedes, 하나님.") == "Gracia y paz a todos ustedes."
    assert is_foreign_char("ж") and not is_foreign_char("ü") and not is_foreign_char("—")


def test_foreign_token_ids():
    from translate import foreign_token_ids

    class Tok:
        vocab = ["Hola", " señor", "上", "�", "ü", "の"]
        def decode(self, ids):
            return self.vocab[ids[0]]
    assert foreign_token_ids(Tok(), 6) == [2, 5]


def test_styles_and_thinking():
    assert translate.clean_output("<think>\n\n</think>\n\nHola a todos.") == "Hola a todos."
    assert translate.clean_output("<think>hmm") == ""
    plain = translate.MlxLlmTranslator("x")._messages("Hi.", (), "")[0]["content"]
    chat = translate.MlxLlmTranslator("x", "conversational")._messages("Hi.", (), "")[0]["content"]
    assert plain == translate.SYSTEM_PROMPT and chat.endswith(translate.CONVERSATIONAL_PROMPT)
    assert translate.MlxLlmTranslator("x", "bogus").style == "standard"
    print("ok  prompt styles and Qwen3 thinking")



def test_degenerate():
    from translate import is_degenerate
    assert is_degenerate("iiiiiiiiiiiiiiiiiiiiiiii")
    assert is_degenerate("sísísísísísísí")
    assert not is_degenerate("Dios es amor, y su gracia es suficiente.")
    assert not is_degenerate("¡Amén! ¡Amén!")


def test_english_first():
    import gpu
    import threading
    assert gpu.wait_turn(0.1)
    with gpu.speech():
        assert not gpu.wait_turn(0.05)      # translator waits while Whisper runs
        gpu.enabled = False
        assert gpu.wait_turn(0.05)          # setting off: never waits
        gpu.enabled = True
    done = []
    with gpu.speech():
        t = threading.Thread(target=lambda: done.append(gpu.wait_turn(2)))
        t.start()
        t.join(0.1)
        assert not done
    t.join(1)
    assert done == [True]
    print("ok  English first")


if __name__ == "__main__":
    main()
    test_styles_and_thinking()
    test_english_first()
