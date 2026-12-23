"""
What this Mac tells its relay about itself, for the monitoring website (monitor.py). push.py sends it.

  now(app)    how captions are going: sent with every message, so it is small
  about(app)  this Mac's name, version, next service with its names and vocabulary, and its settings:
              sent when it changes

The relay gives it only to the website, never to the public caption pages. Accounts, keys, addresses,
the operator PIN and file paths are never in it: SETTINGS lists everything that is.
"""
import time
from datetime import datetime

import schedule
import words

# the settings the website lists (their names there are in monitor.py)
SETTINGS = (
    "model", "language", "translate", "translate_model", "translate_style", "translate_context", "translate_group",
    "english_first", "spanish_breaks", "max_utt", "band_max_utt", "hangover", "partial_every", "threshold_db",
    "context_lines", "vad_mode", "band_filter", "mute_censored", "row_words", "early_rows", "show_guess",
    "lyrics_on", "publish", "schedule_on", "pco_before", "pco_after")
AHEAD = 40  # caption times sent, soonest first


def _epoch(iso):
    return datetime.fromisoformat(iso).timestamp()


def sound(engine, now):
    """What is being heard, as the dashboard says it."""
    if engine.music_at and now - engine.music_at > 3:
        return "music"
    return "speech" if now - engine.spoke_at < 2 else "silence"


def now(app, clock=time.time):
    t, engine, info, hub = clock(), app.engine, app.scheduler.info(), app.pub_hub
    span = lambda w: [_epoch(x) for x in w] if w else None
    mean = lambda d: round(sum(d) / len(d), 1) if d else None
    lag, lag_es = (mean(list(engine.delays[k])) for k in ("en", "es"))
    with hub.lock:  # phones on the church's own network; the relay counts the rest itself
        here, here_es = len(hub.clients - hub.internal), len(hub.spanish - hub.internal)
    by_schedule = bool(info["window"]) and not info["by_hand"] and not info["held"]
    card = app.planning.card() if by_schedule else None
    return {"t": t, "offset": datetime.fromtimestamp(t).astimezone().utcoffset().total_seconds(),
            "state": engine.state, "error": str(engine.error or "")[:300], "paused": bool(app.s.d["paused"]),
            "lyrics": bool(engine.lyric_line), "sound": sound(engine, t),
            "on": info["on"], "held": info["held"], "by_hand": info["by_hand"],
            "window": span(info["window"]), "next": span(info["next"]),
            "title": (card["title"] or card["name"]) if card else "Live Captions",
            "translate": app.s.d["translate"] != "off", "lag": lag, "lag_es": lag_es,
            "viewers": here, "viewers_es": here_es}


def about(app, word_day, version):
    """word_day: the date whose words go with the next service."""
    d = app.s.d
    card, names = app.planning.card(), app.planning.names_status()
    people = []
    if names:
        labels = {t["key"]: t["label"] for t in names["times"]}
        for p in names["chosen"]:
            some = [labels[k] for k in p["times"] if k in labels]
            when = ", ".join(some) if len(some) < len(labels) else ""
            people.append({"name": p["name"], "role": " · ".join(x for x in (p.get("position"), when) if x)})
    coming = []
    if d.get("schedule_on"):
        t = datetime.now()
        found = schedule.windows(schedule.clean_entries(d.get("schedule") or []), t, app.planning.windows())
        coming = [[a.timestamp(), b.timestamp()] for a, b in found if b > t][:AHEAD]
    return {"church": str(d.get("church_name") or ""), "campus": str(d.get("campus_name") or ""), "version": version,
            "card": card and {k: card[k] for k in ("title", "name", "series", "art", "date", "times")},
            "people": people, "words": app.words.words(word_day), "word_label": words.label(word_day),
            "general": str(d.get("prompt") or ""), "coming": coming, "settings": {k: d.get(k) for k in SETTINGS}}
