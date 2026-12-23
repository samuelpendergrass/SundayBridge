"""
Copying settings from one campus Mac to another, as one file (Settings, Campuses).

Only what every campus has in common travels: word lists, translation, the phone page's look and the
sentence and filter settings. Whatever belongs to a room or a campus stays where it is: the audio
input and speech threshold, campus name, banner, schedule, Planning Center plans and people, AbleSet,
the operator PIN and everything to do with the relay.

An import keeps what it replaced in settings-before-import.json, which "Undo last import" reads back.
"""
import base64
import json
from datetime import datetime

KIND = "sundaybridge-settings"
BACKUP = "settings-before-import.json"
MAX_FILE = 8 * 1024 * 1024  # room for two 2 MB pictures
IMAGES = ("logo", "submark")

# (what the person is told changes, the settings it covers)
GROUPS = (
    ("General vocabulary", ("prompt",)),
    ("Always correct", ("corrections",)),
    ("Text cleanup", ("screen_rules",)),
    ("Ignored phrases", ("blocklist",)),
    ("Spanish translation", ("translate", "translate_model", "translate_style", "translate_context", "translate_group", "english_first")),
    ("Spanish glossary", ("translate_glossary",)),
    ("Phone page look", ("title", "pause_label", "accent", "accent_style", "background", "phone_header",
                         "logo_size", "logo_plate", "show_guess", "show_guess_es", "row_words", "early_rows", "spanish_breaks")),
    ("Sentence and filter settings", (
        "hangover", "preroll", "min_speech", "max_utt", "partial_every", "cut_search", "cut_grace",
        "band_max_utt", "silent_text", "added_words", "band_filter", "band_auto", "band_gap_db",
        "band_min_level_db", "band_min_logprob", "vad_mode", "vad_threshold", "max_no_speech",
        "min_logprob", "max_compression", "drop_annotations", "mute_censored", "min_words", "context_lines")),
    ("Planning Center Client ID and timing", ("pco_client_id", "pco_before", "pco_after")),
    ("Church name", ("church_name",)),
)
SHARED = tuple(k for _, keys in GROUPS for k in keys)
KEEP_IF_BLANK = ("pco_client_id", "church_name")  # a Mac that never filled these in must not empty them
ROOM_KEYS = ("threshold_db",)  # in a saved profile, but it belongs to the room


def export(app, backup=False):
    """This Mac's shared settings. A backup also records what is empty, so that undo can empty it."""
    d = app.s.d
    profiles = {name: {k: v for k, v in values.items() if backup or k not in ROOM_KEYS}
                for name, values in (d.get("profiles") or {}).items()}
    out = {"kind": KIND, "format": 1, "from": d.get("campus_name", ""),
           "made": datetime.now().isoformat(timespec="minutes"),
           "settings": {k: d[k] for k in SHARED}, "profiles": profiles, "images": {}}
    for kind in IMAGES:
        image = app.logo(kind)
        if image:
            out["images"][kind] = base64.b64encode(image[0]).decode("ascii")
        elif backup:
            out["images"][kind] = None
    if backup:
        out["backup"] = True
    return out


def write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def context_lines(values, old):
    """Settings from before "Lines of context": 0 words of the previous line meant off, any other number the one line."""
    if "context_words" in old and "context_lines" not in old:
        values["context_lines"] = 1 if old["context_words"] else 0


def read(path, clean, profile_keys, sniff, max_image):
    """The file, with every value checked, so that nothing is changed by a file that is partly wrong."""
    wrong = ValueError("That is not a SundayBridge settings file.")
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_FILE + 1)
        if len(raw) > MAX_FILE:
            raise wrong
        data = json.loads(raw.decode("utf-8"))
    except FileNotFoundError:
        raise ValueError("That file isn't there.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise wrong from None
    if not isinstance(data, dict) or data.get("kind") != KIND or not isinstance(data.get("settings"), dict):
        raise wrong
    if data.get("format") != 1:
        raise ValueError("That file was made by a newer SundayBridge. Update this Mac first.")
    backup = data.get("backup") is True
    if "short_rows" in data["settings"] and "row_words" not in data["settings"]:  # from before the slider
        data["settings"]["row_words"] = 5 if data["settings"]["short_rows"] else 8
    context_lines(data["settings"], dict(data["settings"]))
    try:
        settings = {k: clean(k, v) for k, v in data["settings"].items()
                    if k in SHARED and (backup or k not in KEEP_IF_BLANK or str(v).strip())}
        profiles = {}
        for name, values in (data.get("profiles") or {}).items():
            context_lines(values, dict(values))
            profiles[str(name)[:40]] = {k: clean(k, v) for k, v in values.items() if k in profile_keys}
        images = {}
        for kind, text in (data.get("images") or {}).items():
            if kind not in IMAGES:
                continue
            blob = None if text is None else base64.b64decode(text, validate=True)
            if blob is not None and (len(blob) > max_image or sniff(blob) is None):
                raise ValueError(f"its {kind} is not a usable picture")
            images[kind] = blob
    except (ValueError, TypeError, AttributeError, KeyError) as e:
        raise ValueError(f"That settings file can't be used: {e}") from None
    return {"from": str(data.get("from") or "")[:80], "made": str(data.get("made") or "")[:25],
            "backup": backup, "settings": settings, "profiles": profiles, "images": images}


def _profiles_after(app, incoming):
    """Imported profiles are added to this Mac's, each keeping this room's speech threshold."""
    if incoming["backup"]:
        return incoming["profiles"]
    mine = dict(app.s.d.get("profiles") or {})
    for name, values in incoming["profiles"].items():
        room = {k: (mine.get(name) or {}).get(k, app.s.d[k]) for k in ROOM_KEYS}
        mine[name] = {**values, **room}
    return mine


def _image_changes(app, kind, blob):
    now = app.logo(kind)
    return (now[0] if now else None) != blob


def contents(app):
    """What export() holds on this Mac, in words: shown before settings are sent to the campuses."""
    out = []
    for label, keys in GROUPS:
        filled = [k for k in keys if k not in KEEP_IF_BLANK or str(app.s.d[k]).strip()]
        if filled:
            out.append("Planning Center timing" if "pco_before" in filled and "pco_client_id" not in filled else label)
    if app.s.d.get("profiles"):
        out.append("Saved profiles")
    out += ["Logo" if kind == "logo" else "Submark" for kind in IMAGES if app.logo(kind)]
    return out


def changes(app, incoming):
    """What importing would change here, in words."""
    new = incoming["settings"]
    out = [label for label, keys in GROUPS if any(k in new and new[k] != app.s.d[k] for k in keys)]
    if _profiles_after(app, incoming) != (app.s.d.get("profiles") or {}):
        out.append("Saved profiles")
    for kind in IMAGES:
        if kind in incoming["images"] and _image_changes(app, kind, incoming["images"][kind]):
            out.append("Logo" if kind == "logo" else "Submark")
    return out


def apply(app, incoming):
    folder = app.s.path.parent
    before = export(app, backup=True)
    profiles = _profiles_after(app, incoming)
    write(folder / BACKUP, before)  # first, so that even a half-finished import can be undone
    changed = app.s.update(incoming["settings"])
    app.s.set_internal(profiles=profiles)
    for kind, blob in incoming["images"].items():
        if not _image_changes(app, kind, blob):
            continue
        if blob is None:
            app.clear_logo(kind)
        else:
            app.set_logo(blob, kind)
    app.engine.after_settings(changed)
