#!/usr/bin/env python3
"""
English -> Spanish translation for the live captions (Phase 4).

Two local backends so they can be compared on your own sermons:

  marian   Helsinki-NLP/opus-mt-en-es. Small (~300 MB), very fast, literal.
           pip install transformers sentencepiece torch
  llm      A small instruction-tuned LLM run with Apple's MLX. Slower and
           bigger, usually reads more naturally and can follow a glossary.
           pip install mlx-lm

Use:
  from translate import make_translator
  tr = make_translator("llm")            # or "marian"; model=... to override
  tr.load()                              # slow the first time (downloads)
  es = tr.translate("Turn with me to Romans chapter eight.", context=[...])

`context` is an optional list of (english, spanish) pairs for the previous
sentences. The LLM backend uses it to keep names and terms consistent; Marian
ignores it.

`glossary` is text with one rule per line:  English term => Spanish term
The LLM backend is told to use these. Marian cannot be steered, so each term is
swapped for a placeholder before translating and the Spanish term is put back
afterwards. Terms that Marian leaves in English are also fixed afterwards.
Use "High Desert Church => High Desert Church" to keep a name untranslated.

Version history (newest first; bump __version__ on every change):
  1.10.1 The LLM no longer gets stuck on one Spanish line. It could answer a new sentence with the Spanish of an
         earlier one it had been given as context; that answer became context too, and every line after it came
         out the same. Such an answer, or one far longer than its English (made up), is now translated again
         without context, and dropped if it is no better.
  1.10.0 How many earlier sentences the LLM is given can be set, 0 to 3 (it was always 3).
  1.9.0  The LLM keeps what it has read of the prompt between lines, so the fixed
         instructions are not read again for every line. Same prompt, same wording.
  1.8.0  English first (a setting, on by default): the LLM pauses between tokens
         while Whisper runs (gpu.py), and at most 3 sentences wait, so Spanish
         skips ahead instead of falling further behind.
  1.7.0  Runaway output ("iiiiiiii", seen with Qwen 3B) is caught: retried once
         without the script ban, then dropped so phones keep the English. A
         light repetition penalty is used for every LLM.
  1.6.0  Newer LLM choices (Qwen3 4B, Gemma 3 4B): Qwen3's thinking mode is
         turned off and any <think> block is removed. A "conversational" prompt
         style asks for spoken Spanish as a live interpreter would say it.
  1.5.0  Script guard: the LLM can no longer pick tokens in other alphabets
         (Chinese, Japanese, Korean, Cyrillic...), and any that still slip
         through are removed. A line that is mostly foreign script is dropped,
         so phones show the dimmed English instead.
  1.4.0  A line can be marked as continuing the previous one (live.py does this
         for forced cuts); the text no longer has to start in lower case. Joining
         drops "..." at the seam and lower-cases a joining word like "Of" or "And".
  1.3.0  Sentence groups: a line that starts in lower case continues the
         previous line, so the Spanish is retranslated from the whole sentence
         (GroupTracker, join_texts) and the earlier Spanish is replaced.
  1.2.0  Marian: glossary terms are protected from translation (names, church
         name), stray space after ¿ removed, a sentence that starts lowercase
         (a continuation) stays lowercase in Spanish.
  1.1.0  Marian: translate one sentence at a time (it silently dropped whole
         sentences from multi-sentence input) and silence the length warning.
  1.0.0  First version: marian and llm backends.
"""
__version__ = "1.10.1"

import difflib
import re
import sys
import unicodedata
import threading

import gpu
import time
from collections import deque

BACKENDS = ("marian", "llm")

DEFAULT_MODELS = {
    "marian": "Helsinki-NLP/opus-mt-en-es",
    # ~4.5 GB in memory. On an 8 GB Mac use a 3B model instead, e.g.
    # mlx-community/Qwen2.5-3B-Instruct-4bit. Check the exact repo names on
    # huggingface.co/mlx-community if a download fails.
    "llm": "mlx-community/Qwen2.5-7B-Instruct-4bit",
}

SYSTEM_PROMPT = (
    "You are a live interpreter at a Christian church service. Translate the "
    "speaker's English into natural, clear Latin American Spanish for a "
    "congregation. Use the vocabulary people actually hear in Spanish-language "
    "churches (Dios, Señor, Espíritu Santo, gracia, arrepentimiento, and the "
    "Spanish names of Bible books, e.g. Romans = Romanos). Keep scripture "
    "quotations natural and faithful. The text is a speech transcript, so the "
    "sentence may be a fragment; translate it as it is without completing it. "
    "Reply with ONLY the Spanish translation: no notes, no quotation marks, "
    "no English."
)

# Optional extra instructions, picked in Settings so people can compare styles.
STYLES = ("standard", "conversational")
CONVERSATIONAL_PROMPT = (
    "\nSound like a fluent bilingual interpreter speaking to people, not like a "
    "written translation. Render the meaning, not the words: reorder and rephrase "
    "freely, use everyday spoken Spanish and natural idioms instead of English "
    "word order or calques, and keep it short enough to read live. Address the "
    "congregation with ustedes. Match the speaker's tone: warm, casual or "
    "solemn as they are. Recent sentences come first so pronouns, tone and topic "
    "carry over; translate only the last one."
)

# Qwen3 thinks aloud in <think>...</think> unless told not to.
_THINK = re.compile(r"<think>.*?(</think>|$)", re.S)


def parse_glossary(text):
    """'Romans => Romanos' lines -> [(english, spanish), ...]."""
    rules = []
    for line in (text or "").splitlines():
        if "=>" in line:
            a, b = line.split("=>", 1)
            a, b = a.strip(), b.strip()
            if a and b:
                rules.append((a, b))
    return rules


def whole_words(phrase):
    """
    A pattern for this phrase as whole words, in any capitals. Straight and curly apostrophes are
    the same: a Mac types ’ where Whisper writes '. The phrase may also start or end with one (Jesus').
    """
    body = re.sub("['‘’]", "['‘’]", re.escape(phrase))
    return re.compile(r"(?<!\w)" + body + r"(?!\w)", re.I)


def apply_glossary(text, rules):
    for a, b in rules:
        text = whole_words(a).sub(lambda m, b=b: b, text)
    return text


_ABBREV = {"mr", "mrs", "ms", "dr", "st", "vs", "no", "etc", "jr", "sr", "rev"}


def split_sentences(text, min_words=3):
    """
    Split speech text into sentences. Pieces shorter than min_words ("Watch.",
    "That you.") are joined to the previous piece so they keep their context.
    """
    parts, cur = [], ""
    for tok in text.split():
        cur = f"{cur} {tok}".strip()
        if re.search(r"[.!?][\"')”’]*$", tok) and tok.rstrip(".!?\"')”’").lower() not in _ABBREV:
            parts.append(cur)
            cur = ""
    if cur:
        parts.append(cur)
    out = []
    for p in parts:
        if out and len(p.split()) < min_words:
            out[-1] += " " + p
        else:
            out.append(p)
    return out or [text.strip()]


def protect(text, rules):
    """Swap glossary terms for placeholders. Returns (text, {placeholder: spanish})."""
    marks = {}
    for i, (a, b) in enumerate(rules):
        ph = "Zq" + chr(97 + i % 26) + "x" + ("" if i < 26 else str(i // 26))
        new = whole_words(a).sub(ph, text)
        if new != text:
            marks[ph] = b
            text = new
    return text, marks


def restore(text, marks):
    for ph, b in marks.items():
        text = re.sub(re.escape(ph), lambda m, b=b: b, text, flags=re.I)
    return text


def tidy(es, src, keep_first=()):
    """Small clean-ups of Marian's output."""
    es = re.sub(r"([¿¡])\s+", r"\1", es)
    es = re.sub(r"\s+([,.;:!?])", r"\1", es)
    # Whisper often cuts a sentence mid-thought. If the English starts in lower
    # case it continues the last line, so the Spanish should not start in capitals.
    if src[:1].islower():
        m = re.match(r"^([¿¡\"“«]*)(\w+)", es)
        if m and m.group(2) not in keep_first and m.group(2)[0].isupper():
            es = m.group(1) + m.group(2)[0].lower() + es[m.end(1) + 1:]
    return es


# --------------------------------------------------------------------------
# Sentence groups
# --------------------------------------------------------------------------
GROUP_MAX_BLOCKS = 3   # lines joined into one sentence, at most
GROUP_MAX_WORDS = 60   # and at most this many words, so a Spanish line stays short


# Words that can begin a continuation but are only capitalized because Whisper
# thought it was starting a sentence ("Of the gospel.", "And it's who we are").
# Names, "I" and anything not listed keep their capital.
_JOINING_WORDS = {
    "a", "an", "and", "are", "as", "at", "because", "but", "by", "for", "from", "he",
    "her", "his", "how", "if", "in", "into", "is", "it", "it's", "its", "me", "my", "of",
    "on", "or", "our", "she", "so", "than", "that", "that's", "the", "their", "them",
    "then", "there", "these", "they", "this", "those", "to", "was", "we", "were", "what",
    "when", "where", "which", "while", "who", "whose", "why", "with", "you", "your",
}


def _seam(t):
    """A continuation line: drop a leading "..." and a joining word's capital."""
    t = t.strip().lstrip(" .…")
    m = re.match(r"[A-Za-z']+", t)
    if m and m.group(0).lower() in _JOINING_WORDS and m.group(0) != "I":
        t = m.group(0).lower() + t[m.end():]
    return t


def _starts_mid_sentence(t):
    """Lower case, or a leading "..." (Whisper's way of saying it carries on)."""
    return t[:1].islower() or t.startswith(("...", "…"))


def join_texts(texts, conts=None):
    """
    Join caption lines into one sentence. A line continues the one before when
    conts says so (the speaker was cut off by the length limit) or when it starts
    in lower case. The previous line's full stop or "..." was only Whisper's guess
    at a cut, so it is dropped.
    """
    out = texts[0].strip()
    for i, t in enumerate(texts[1:], 1):
        t = t.strip()
        if (conts and conts[i]) or _starts_mid_sentence(t):
            out = out.rstrip(" .…-–—") + " " + _seam(t)
        else:
            out += " " + t
    return out


class GroupTracker:
    """
    Decides which finished lines belong to one spoken sentence. A line that starts
    in lower case, or that live.py marked as cut off by the length limit, continues
    the previous line. add() returns (group, continues): the caller appends each
    line's key to group["keys"] once it knows it.
    """

    def __init__(self, enabled=True, max_blocks=GROUP_MAX_BLOCKS,
                 max_words=GROUP_MAX_WORDS):
        self.enabled, self.max_blocks, self.max_words = enabled, max_blocks, max_words
        self.cur, self.n = None, 0

    def add(self, text, marked=False):
        t, g = text.strip(), self.cur
        words = len(t.split())
        looks = bool(marked) or _starts_mid_sentence(t)
        cont = bool(g and self.enabled and looks
                    and len(g["texts"]) < self.max_blocks
                    and g["words"] + words <= self.max_words)
        if not cont:
            self.n += 1
            g = self.cur = {"id": self.n, "keys": [], "texts": [], "conts": [], "words": 0}
        g["conts"].append(cont)
        g["texts"].append(t)
        g["words"] += words
        return g, cont

    def replace(self, text):
        """The line added last now reads `text`. Returns its group, or None when there is none."""
        g, t = self.cur, text.strip()
        if g:
            g["words"] += len(t.split()) - len(g["texts"][-1].split())
            g["texts"][-1] = t
        return g


# --------------------------------------------------------------------------
# Script guard: Spanish uses only Latin letters
# --------------------------------------------------------------------------
LATIN_MAX = 0x024F   # Basic Latin to Latin Extended-B: covers every Spanish letter


def is_foreign_char(c):
    """A letter (or CJK mark) outside the Latin alphabet."""
    if ord(c) <= LATIN_MAX:
        return False
    cat = unicodedata.category(c)
    if cat.startswith("L") or cat.startswith("M"):
        return True
    # CJK punctuation, fullwidth forms, kana marks
    o = ord(c)
    return 0x3000 <= o <= 0x30FF or 0xFF00 <= o <= 0xFFEF


def guard_script(es, on_drop=None):
    """
    Remove letters from other alphabets. If they made up more than a fifth of the
    letters, the whole line is untrustworthy: return "" (phones keep the English).
    """
    bad = [c for c in es if is_foreign_char(c)]
    if not bad:
        return es
    letters = sum(1 for c in es if c.isalpha())
    if on_drop:
        on_drop(es)
    if len(bad) > 0.2 * max(letters, 1):
        return ""
    out = "".join(c for c in es if not is_foreign_char(c))
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    return re.sub(r"[,;:]+(?=[.!?]|$)", "", out).strip()   # "todos, ." -> "todos."


def foreign_token_ids(tok, vocab_size):
    """Token ids whose text contains a foreign letter (decoded one by one)."""
    ids = []
    for i in range(vocab_size):
        try:
            t = tok.decode([i])
        except Exception:  # noqa: BLE001
            continue
        if any(is_foreign_char(c) for c in t):
            ids.append(i)
    return ids


def is_degenerate(text):
    """A runaway generation: one character or a short piece repeated over and over."""
    t = re.sub(r"\s+", "", text or "")
    if len(t) < 12:
        return False
    if re.search(r"(.)\1{7,}", t):          # "iiiiiiii"
        return True
    if re.search(r"(.{2,6})\1{5,}", t):     # "sísísísísísí"
        return True
    return len(set(t)) <= 3


def _words(text):
    return re.findall(r"\w+", text.lower())


def alike(old, new):
    """How much of `new` is `old` again, 0 to 1: the two as wholes, or `new` as one piece out of `old`."""
    old, new = _words(old), _words(new)
    m = difflib.SequenceMatcher(None, old, new, autojunk=False)
    piece = m.find_longest_match(0, len(old), 0, len(new)).size
    return max(m.ratio(), piece / len(new) if piece >= COPY_MIN_WORDS else 0)


COPY_ALIKE = 0.75     # Spanish this close to an earlier line's...
COPY_GAP = 0.4        # ...while the English is this much less alike: copied, not translated
COPY_MIN_WORDS = 5    # shorter Spanish can rightly be the same twice ("Let's pray." / "Let us pray now.")
MADE_UP_RATIO = 2     # Spanish with more than this many words for each English one...
MADE_UP_WORDS = 12    # ...and at least this many in all: made up (real Spanish runs to about 1.3)


def is_copy(en, es, earlier):
    """True when `es` repeats the Spanish of one of the `earlier` (english, spanish) lines but `en` says something else."""
    for old_en, old_es in earlier:
        same = alike(old_es, es)
        if same >= COPY_ALIKE and same - alike(old_en, en) >= COPY_GAP:
            return True
    return False


def is_made_up(en, es):
    """True when `es` is far too long to be a translation of `en`."""
    n = len(_words(es))
    return n >= MADE_UP_WORDS and n > MADE_UP_RATIO * len(_words(en))


def clean_output(text):
    """Strip things a chatty model adds around the translation."""
    t = _THINK.sub("", text).strip()
    t = re.sub(r"^(spanish|español|traducci[oó]n)\s*:\s*", "", t, flags=re.I)
    if len(t) > 1 and t[0] in "\"“«" and t[-1] in "\"”»":
        t = t[1:-1].strip()
    return t.splitlines()[0].strip() if "\n" in t else t


class Translator:
    name = "base"
    shares_gpu = False   # runs on the graphics chip Whisper uses
    uses_context = False

    def __init__(self, model=None):
        self.model = model or DEFAULT_MODELS.get(self.name, "")
        self.lock = threading.Lock()  # one translation at a time per model

    def load(self):
        pass

    def translate(self, text, context=(), glossary=""):
        raise NotImplementedError


class MarianTranslator(Translator):
    name = "marian"

    def __init__(self, model=None):
        super().__init__(model)
        self.tok = self.mdl = None
        self.device = "cpu"

    def load(self):
        if self.mdl is not None:
            return
        try:
            import torch
            from transformers import MarianMTModel, MarianTokenizer
        except ImportError as e:
            raise RuntimeError(
                "Marian needs: pip install transformers sentencepiece torch") from e
        self.tok = MarianTokenizer.from_pretrained(self.model)
        self.mdl = MarianMTModel.from_pretrained(self.model).eval()
        # MPS is often not faster than CPU for a model this small; CPU is the
        # safe default. Set RT_MARIAN_DEVICE=mps to try it.
        import os
        dev = os.environ.get("RT_MARIAN_DEVICE", "cpu")
        if dev == "mps" and torch.backends.mps.is_available():
            self.device = "mps"
            self.mdl.to("mps")
        self._torch = torch
        self.translate("Good morning.")  # warm-up

    def translate(self, text, context=(), glossary=""):
        text = text.strip()
        if not text:
            return ""
        self.load()
        rules = parse_glossary(glossary)
        protected, marks = protect(text, rules)
        es = self._run(split_sentences(protected))
        if any(not re.search(re.escape(ph), es, re.I) for ph in marks):
            # Marian mangled a placeholder: translate again without protection
            es, marks = self._run(split_sentences(text)), {}
        es = guard_script(apply_glossary(restore(es, marks), rules))
        return tidy(es, text, {b.split()[0] for _, b in rules if b.split()})

    def _run(self, pieces):
        """Translate sentences one by one (as one batch). Marian was trained on
        single sentences and silently drops whole sentences when given several."""
        with self.lock, self._torch.inference_mode():
            batch = self.tok(pieces, return_tensors="pt", padding=True,
                             truncation=True, max_length=256).to(self.device)
            out = self.mdl.generate(**batch, num_beams=2, max_length=256)
            return " ".join(t.strip() for t in
                            self.tok.batch_decode(out, skip_special_tokens=True))


PENALTY_WINDOW = 20   # tokens the repetition penalty looks back over (mlx_lm's default)


class MlxLlmTranslator(Translator):
    name = "llm"
    shares_gpu = True
    uses_context = True

    def __init__(self, model=None, style="standard"):
        super().__init__(model)
        self.mdl = self.tok = None
        self._rep = []
        self._kept = None    # (thread, tokens read, the model's memory of them) from the last line
        self.style = style if style in STYLES else "standard"

    def load(self):
        if self.mdl is not None:
            return
        try:
            from mlx_lm import load
        except ImportError as e:
            raise RuntimeError("The llm backend needs: pip install mlx-lm") from e
        self.mdl, self.tok = load(self.model)
        self._ban = self._make_ban()
        try:   # a light repetition penalty keeps small models out of loops
            from mlx_lm.sample_utils import make_logits_processors
            self._rep = make_logits_processors(repetition_penalty=1.1)
        except Exception:  # noqa: BLE001
            self._rep = []
        self.translate("Good morning.")  # warm-up

    def _make_ban(self):
        """A logits processor that makes foreign-script tokens impossible."""
        try:
            import mlx.core as mx
            n = int(self.mdl.model.embed_tokens.weight.shape[0])
        except Exception:  # noqa: BLE001
            try:
                n = len(self.tok.get_vocab())
            except Exception:  # noqa: BLE001
                return None
            import mlx.core as mx
        ids = foreign_token_ids(self.tok, n)
        if not ids:
            return None
        mask = mx.zeros((n,))
        mask[mx.array(ids)] = -1e9

        def ban(tokens, logits):
            v = logits.shape[-1]
            m = mask[:v] if v <= n else mx.concatenate([mask, mx.zeros((v - n,))])
            return logits + m.astype(logits.dtype)
        return ban

    def _messages(self, text, context, glossary):
        system = SYSTEM_PROMPT + (CONVERSATIONAL_PROMPT if self.style == "conversational" else "")
        rules = parse_glossary(glossary)
        if rules:
            system += "\nAlways use these translations:\n" + "\n".join(
                f"- {a} = {b}" for a, b in rules)
        msgs = [{"role": "system", "content": system}]
        for en, es in list(context)[-3:]:  # recent sentences, as examples
            msgs.append({"role": "user", "content": en})
            msgs.append({"role": "assistant", "content": es})
        msgs.append({"role": "user", "content": text})
        return msgs

    def translate(self, text, context=(), glossary=""):
        text = text.strip()
        if not text:
            return ""
        self.load()
        msgs = self._messages(text, context, glossary)
        try:   # Qwen3 reads enable_thinking; other templates ignore it
            prompt = self.tok.apply_chat_template(
                msgs, add_generation_prompt=True, tokenize=False, enable_thinking=False)
        except TypeError:
            prompt = self.tok.apply_chat_template(
                msgs, add_generation_prompt=True, tokenize=False)
        # Spanish is ~1.3x the tokens of English; leave generous headroom but
        # cap it so a runaway generation cannot stall the captions.
        limit = max(48, int(len(text.split()) * 4))
        out = self._generate(prompt, limit, ban=True)
        if is_degenerate(out):
            # Seen with Qwen 3B: "iiiiiiii...". Try once more without the script
            # ban; if that is no better, show nothing (phones keep the English).
            print(f"\n[translate] runaway output, retrying: {out[:60]!r}", file=sys.stderr)
            out = self._generate(prompt, limit, ban=False)
            if is_degenerate(out):
                print(f"\n[translate] runaway output again, line skipped: {out[:60]!r}",
                      file=sys.stderr)
                return ""
        return guard_script(clean_output(out), self._log_drop)

    def _reuse(self, tokens):
        """
        (memory, how many of `tokens` it already holds). The start of the prompt (the
        instructions, and the earlier sentences when they are the same) was read for the
        last line. The last few tokens are always read again, so the repetition penalty
        sees the same ones as without this.
        """
        from mlx_lm.models.cache import can_trim_prompt_cache, make_prompt_cache, trim_prompt_cache
        kept, self._kept = self._kept, None   # not kept if anything below fails
        if kept and kept[0] == threading.get_ident():
            _, old, cache = kept
            same = 0
            for a, b in zip(old, tokens[:-PENALTY_WINDOW]):
                if a != b:
                    break
                same += 1
            extra = cache[0].offset - same
            if same and extra >= 0 and can_trim_prompt_cache(cache) \
                    and trim_prompt_cache(cache, extra) == extra:
                return cache, same
        return make_prompt_cache(self.mdl), 0

    def _generate(self, prompt, limit, ban=True):
        from mlx_lm import stream_generate
        procs = list(self._rep)
        if ban and getattr(self, "_ban", None):
            procs.append(self._ban)
        kw = {"logits_processors": procs} if procs else {}
        with self.lock:
            bos = self.tok.bos_token
            tokens = list(self.tok.encode(
                prompt, add_special_tokens=bos is None or not prompt.startswith(bos)))
            cache, same = self._reuse(tokens)
            out = ""
            gpu.wait_turn()
            for r in stream_generate(self.mdl, self.tok, prompt=tokens[same:], max_tokens=limit,
                                     prompt_cache=cache, **kw):
                out += r.text
                gpu.wait_turn()   # Whisper goes first (with "English first" on)
            self._kept = (threading.get_ident(), tokens, cache)
            return out

    @staticmethod
    def _log_drop(text):
        print(f"\n[translate] foreign script removed: {text!r}", file=sys.stderr)


def make_translator(backend, model=None, style="standard"):
    if backend == "marian":
        return MarianTranslator(model or None)
    if backend == "llm":
        return MlxLlmTranslator(model or None, style)
    raise ValueError(f"unknown translation backend: {backend!r} (use {BACKENDS})")


class TranslationWorker(threading.Thread):
    """
    Translates finished sentences one at a time on its own thread, so a slow
    translation never delays the English captions.

    submit(gid, keys, text): `text` is the whole sentence so far (one or more
    caption lines, see GroupTracker) and `keys` identify those lines. When it is
    translated, on_result(keys, text, spanish, seconds) is called. A newer
    submission for the same gid replaces an older one that is still waiting. If
    translation falls behind, the oldest waiting sentences are skipped (viewers
    keep the English for those) rather than letting the Spanish drift further and
    further behind the speaker.
    """

    MAX_WAITING = 6
    MAX_WAITING_ENGLISH_FIRST = 3   # with English first on: skip ahead sooner

    def __init__(self, translator, get_glossary, on_result, get_context=lambda: 3):
        """get_context() -> how many earlier sentences to give the translator, 0 to 3."""
        super().__init__(daemon=True)
        self.tr, self.get_glossary, self.on_result = translator, get_glossary, on_result
        self.get_context = get_context
        self.cv = threading.Condition()
        self.waiting = {}            # gid -> (keys, text), oldest first
        self.context = []            # [gid, english, spanish] of recent sentences
        self.closed = False
        self.working = False
        self.skipped = 0
        self.start()

    def submit(self, gid, keys, text):
        with self.cv:
            self.waiting.pop(gid, None)
            self.waiting[gid] = (list(keys), text)
            most = self.MAX_WAITING_ENGLISH_FIRST if gpu.enabled else self.MAX_WAITING
            while len(self.waiting) > most:
                del self.waiting[next(iter(self.waiting))]
                self.skipped += 1
            self.cv.notify_all()

    def needs_gpu(self):
        """True while there is Spanish to do on the graphics chip that Whisper also uses."""
        return self.tr.shares_gpu and bool(self.working or self.waiting)

    def close(self):
        with self.cv:
            self.closed = True
            self.waiting.clear()
            self.cv.notify_all()

    def _translate(self, gid, text, ctx):
        """
        The Spanish for `text`, or "" (phones keep the English). An LLM can answer with the Spanish of an
        earlier line, or make up a paragraph. Kept as context, that would teach it to say the same for every
        line that follows, so it is never kept: the line is translated again on its own.
        """
        es = self.tr.translate(text, context=ctx, glossary=self.get_glossary())
        if not self.tr.uses_context:
            return es
        earlier = [(en, old) for g, en, old in self.context if g != gid]

        def problem():
            if is_copy(text, es, earlier):
                return "repeats an earlier line"
            return "far longer than the English" if is_made_up(text, es) else "" if es else "nothing usable"

        bad = problem()
        if bad and ctx:
            print(f"\n[translate] {bad}, trying again without context", file=sys.stderr)
            es = self.tr.translate(text, context=(), glossary=self.get_glossary())
            bad = problem()
        if bad and len(_words(es)) >= COPY_MIN_WORDS:
            print(f"\n[translate] {bad}, line skipped", file=sys.stderr)
            return ""
        return es

    def run(self):
        while True:
            with self.cv:
                self.working = False
                while not self.waiting and not self.closed:
                    self.cv.wait()
                if self.closed:
                    return
                gid = next(iter(self.waiting))
                keys, text = self.waiting.pop(gid)
                self.working = True
            t0 = time.time()
            ctx = [(en, es) for g, en, es in self.context if g != gid]
            ctx = ctx[max(0, len(ctx) - int(self.get_context())):]
            try:
                es = self._translate(gid, text, ctx)
            except Exception as e:  # noqa: BLE001
                print(f"\n[translate error] {type(e).__name__}: {e}", file=sys.stderr)
                continue
            if es:
                if self.context and self.context[-1][0] == gid:
                    self.context[-1] = [gid, text, es]
                else:
                    self.context.append([gid, text, es])
                    del self.context[:-5]
                self.on_result(keys, text, es, time.time() - t0)
