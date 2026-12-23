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

    # the last words of a line that was cut: the line changes where it stands, in both languages and for late joiners
    eng._emit({"type": "final", "id": 30, "text": "He eats with them?", "t": 0, "lag": 0.5})
    assert wait_for(lambda: any(e.get("text") == "ES:He eats with them?" for e in list(q.queue)))
    before = drain(q)[-2]["seq"]
    eng._emit({"type": "final", "id": 31, "text": "He eats with them and us.", "rejoin": True, "t": 0, "lag": 0.5})
    assert wait_for(lambda: q.qsize() >= 2)
    line, es = drain(q)
    assert (line["seq"], line["rejoin"], line["text"]) == (before, True, "He eats with them and us."), line
    assert (es["keys"], es["text"]) == ([before], "ES:He eats with them and us."), es
    kept = [e["text"] for e in app.pub_hub.backlog]
    assert kept[-1] == "He eats with them and us." and "He eats with them?" not in kept, kept
    eng._emit({"type": "final", "id": 32, "text": "Next one.", "t": 0, "lag": 0.5})
    assert wait_for(lambda: q.qsize() >= 2) and drain(q)[0]["seq"] == before + 1
    drain(oq)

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


def test_needs_gpu():
    """Previews give way only to a translator on the graphics chip, and only while it has work."""
    import threading
    go = threading.Event()

    class Slow(Stub):
        shares_gpu = True

        def translate(self, text, context=(), glossary=""):
            go.wait(3)
            return "ES"

    for tr, expected in ((Slow(), True), (Stub(), False)):
        done = []
        w = translate.TranslationWorker(tr, lambda: "", lambda *a: done.append(a))
        assert not w.needs_gpu()
        w.submit(1, [1], "Hello.")
        assert w.needs_gpu() is expected
        go.set()
        assert wait_for(lambda: done and not w.needs_gpu())
        go.clear()
        w.close()
    assert translate.MlxLlmTranslator.shares_gpu and not translate.MarianTranslator.shares_gpu
    print("ok  previews give way to Spanish")


def test_context_setting():
    """The translator is given as many earlier sentences as the setting says, the newest ones, from the next line on."""
    given, done, n = [], [], [3]

    class Seen(Stub):
        def translate(self, text, context=(), glossary=""):
            given.append([en for en, _ in context])
            return "ES " + text

    w = translate.TranslationWorker(Seen(), lambda: "", lambda *a: done.append(a), lambda: n[0])
    for i, n[0] in enumerate((3, 3, 3, 3, 3, 1.0, 0, 2)):
        w.submit(i, [i], f"S{i}.")
        assert wait_for(lambda: len(done) == i + 1)
    w.close()
    assert given[4:] == [["S1.", "S2.", "S3."], ["S4."], [], ["S5.", "S6."]], given
    print("ok  sentences of context for the Español LLM")


def test_no_stuck_line():
    """An LLM that copies the Spanish it was given as context does not repeat it line after line."""
    asked, done = [], []

    class Copies(Stub):
        uses_context = True
        stuck = False   # True: repeats even without context

        def translate(self, text, context=(), glossary=""):
            asked.append((text, len(context)))
            if self.stuck or (context and "copy" in text):
                return "Hoy hace mucho sol en la playa."
            if "made up" in text:
                return "La casa verde tiene tres ventanas y una puerta muy grande que nadie abre."
            return {"It is very sunny at the beach today.": "Hoy hace mucho sol en la playa.",
                    "Pray with me.": "Oremos.", "Let us pray now.": "Oremos."}.get(text, "ES " + text)

    tr = Copies()
    w = translate.TranslationWorker(tr, lambda: "", lambda k, en, es, s: done.append(es))

    def say(i, text):
        asked.clear()
        n = len(done)
        w.submit(i, [i], text)
        assert wait_for(lambda: not w.needs_work())
        return done[n:]

    w.needs_work = lambda: w.working or w.waiting
    assert say(1, "It is very sunny at the beach today.") == ["Hoy hace mucho sol en la playa."]
    # a copy is translated again on its own, and is not what the next line learns from
    assert say(2, "The bus was late again, copy one.") == ["ES The bus was late again, copy one."]
    assert asked == [("The bus was late again, copy one.", 1), ("The bus was late again, copy one.", 0)], asked
    assert [es for _, _, es in w.context].count("Hoy hace mucho sol en la playa.") == 1
    # the speaker saying it again is not a copy
    assert say(3, "It is very sunny at the beach today.") == ["Hoy hace mucho sol en la playa."] and len(asked) == 1
    # two ways to say a short line may share their Spanish
    assert say(4, "Pray with me.") == ["Oremos."] and say(5, "Let us pray now.") == ["Oremos."]
    # a paragraph made up for a few words is not shown, and is not what the next line learns from
    assert say(9, "made up for this") == [] and "La casa" not in str(w.context)
    # still the same without context: skipped, and phones keep the English
    tr.stuck = True
    assert say(6, "My brother paints old boats.") == []
    tr.stuck = False
    assert say(7, "And now we go on.") == ["ES And now we go on."]
    # Marian reads no context, so it is never asked twice
    tr.uses_context, tr.stuck = False, True
    assert say(8, "Something else entirely here.") == ["Hoy hace mucho sol en la playa."] and len(asked) == 1
    w.close()
    old = [("Good evening to all.", "La casa verde tiene tres ventanas. Mi hermano pinta barcos viejos los lunes.")]
    assert translate.is_copy("We leave at nine.", "Mi hermano pinta barcos viejos los lunes.", old)   # only its end
    assert not translate.is_copy("We leave at nine.", "Salimos a las nueve.", old)
    assert translate.MlxLlmTranslator.uses_context and not translate.MarianTranslator.uses_context
    print("ok  Español does not get stuck on one line")


def test_prompt_memory():
    """A tiny random model: keeping the read prompt gives the same words, and reads far less."""
    try:
        import mlx.core as mx
        mx.set_default_device(mx.cpu)
        import mlx_lm
        from mlx_lm.models import gemma3_text, qwen2
        from mlx_lm.sample_utils import make_logits_processors
        from mlx_lm.tokenizer_utils import TokenizerWrapper
    except ImportError:
        print("skipped  prompt memory (mlx-lm is not installed)")
        return

    class Tok:   # one token per character
        bos_token, eos_token_id, chat_template = None, 0, "x"
        clean_up_tokenization_spaces = False

        def encode(self, text, add_special_tokens=True):
            return [1 + ord(c) % 250 for c in text]

        def decode(self, ids, **kw):
            return "".join(chr(96 + i % 26) for i in ids)

        def get_vocab(self):
            return {}

        def apply_chat_template(self, msgs, **kw):
            return "".join(f"<{m['role']}>{m['content']}" for m in msgs) + "<a>"

    mx.random.seed(3)
    small = dict(hidden_size=32, num_hidden_layers=2, intermediate_size=64, num_attention_heads=2,
                 rms_norm_eps=1e-5, vocab_size=256)
    models = [qwen2.Model(qwen2.ModelArgs(model_type="qwen2", num_key_value_heads=2, **small)),
              # Gemma forgets text beyond its window, and then nothing can be kept
              *(gemma3_text.Model(gemma3_text.ModelArgs(
                  model_type="gemma3_text", head_dim=16, num_key_value_heads=1, sliding_window=w,
                  **{**small, "num_hidden_layers": 6})) for w in (64, 4000))]
    real, read = mlx_lm.stream_generate, []
    scores = []   # how likely the model found every word it knows, at every step

    def counted(*a, prompt, **kw):
        read.append(len(prompt))
        for r in real(*a, prompt=prompt, **kw):
            scores.append(r.logprobs)
            yield r

    lines = ["Good morning, church.", "Turn with me to Romans.", "Amen.", "Grace is not a license to sin.",
             "And so Paul writes.", "Let us pray."]
    mlx_lm.stream_generate = counted
    try:
        for mdl in models:
            def run(keep):
                tr = translate.MlxLlmTranslator("x")
                tr.mdl, tr.tok = mdl, TokenizerWrapper(Tok())
                tr._rep = make_logits_processors(repetition_penalty=1.1)
                read.clear()
                scores.clear()
                got, ctx = [], []
                for text in lines:
                    if not keep:
                        tr._kept = None
                    got.append(tr._generate(tr.tok.apply_chat_template(tr._messages(text, ctx, "")), 48))
                    ctx.append((text, "Hola " + text))
                return got, list(read), mx.stack(scores)
            (fresh, all_read, a), (kept, less_read, b) = run(False), run(True)
            assert kept == fresh and mx.allclose(a, b, atol=1e-4).item(), (fresh, kept)
            assert less_read[0] == all_read[0], less_read
            if mdl is not models[1]:
                assert max(less_read[1:]) < min(all_read) / 2, (all_read, less_read)
            print("  read", all_read, "->", less_read)
    finally:
        mlx_lm.stream_generate = real
    print("ok  prompt memory")


if __name__ == "__main__":
    main()
    test_needs_gpu()
    test_context_setting()
    test_no_stuck_line()
    test_prompt_memory()
    test_styles_and_thinking()
    test_english_first()
