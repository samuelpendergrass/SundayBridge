#!/usr/bin/env python3
"""
Phase 3: web layer for live captions.

Two web servers run in one process (standard library only, nothing to install):

  Viewer page    http://<mini-ip>:8080   public page + live text stream
  Operator panel http://<mini-ip>:8081   PIN-protected controls (input channel,
                                         all detection/model settings, start/stop)

Point your church app / tunnel ONLY at the viewer port (8080).
Keep the operator port on your local network.

Run:
  python server.py
  python server.py --autostart          # start captions immediately on launch

The operator login is user "operator" and the PIN printed at startup (also
saved in settings.json). All settings are saved to settings.json (on a Mac, in
~/Library/Application Support/SundayBridge; see paths.py).

Version history (newest first; bump __version__ below on every change):
  1.70.1 Names added by hand stay with a service when its time moves in Planning Center: they are kept by Planning
         Center's own id for the service time, and names saved before are carried over. A one-off plan deleted in
         Planning Center is skipped, with a warning, instead of making every refresh fail.
  1.70.0 A website for every campus (monitor.py on the server): the dashboard with live captions, the schedule,
         past services and viewers, read only, with Planning Center sign-in. This Mac now also tells the server its
         next service, names, vocabulary and settings for it (report.py). Set up from the Campuses page.
         Compare settings: numbered, dated settings versions on the server, each with a comment. A Mac shows its own
         settings beside a version, and saves ticked ones as the next version or takes them from it (versions.py).
  1.69.4 Español from an LLM no longer gets stuck repeating one line (translate.py 1.10.1).
  1.69.3 Words left over when a long line is cut are heard again together with it, and the line is corrected where
         it stands, in English and Español, instead of a stray "of it." below. Phones on a public link need the
         relay updated too; until then those words are still a line of their own there. Needs live.py 1.9.19.
  1.69.2 Speech that sounds like music for a moment no longer cuts a line short in the middle of a word. The service
         log says why each line ended and how loud it was. Needs live.py 1.9.18.
  1.69.1 Phones and the dashboard always end up with the finished English line. A row that turned white from
         previews used to keep their wording even when the finished line differed, and shorter rows made that
         more common.
  1.69.0 A dot by "Live lyrics" on the dashboard: green while AbleSet is answering, amber while it is not.
  1.68.2 The window opens once the app has finished launching, so clicks work without leaving the app and coming back.
  1.68.1 No download offer when a service ends, and the window no longer comes forward: the logs are under Schedule, Past.
  1.68.0 "Lines of context for Español" (0 to 3, LLM only). 3 is the same as before.
  1.67.0 "Lines of context" (0 to 4) replaces "Context words from the previous line", which only ever covered one
         line. 1 is the same as before. Needs live.py 1.9.17.
  1.66.3 Past services updates by itself when captions start, stop or a service ends. The custom vocabulary
         button is above its panel.
  1.66.2 Each service keeps the custom vocabulary it had (names, words for the date, general vocabulary), shown
         from View, and its settings with any change and when (not shown yet). Past services shows only this campus. Every campus together is left to the monitoring website; finished
         services are still sent to the server for it.
  1.66.1 Past services is only the list, and everything above it on the Schedule page stays put. The averages
         by campus and combined are still worked out (service_log.py), for a website to show later.
  1.66.0 Past services: a button on the Schedule page shows them in place of what is coming up; the Services
         tab is gone. Download asks for English, Español or both.
  1.65.0 Services: each service has its own log of captions, Español and viewers, on a new Services page, with
         average viewers by campus and combined, and a download offered when a service ends (service_log.py).
         transcript.jsonl is no longer added to; what it holds is listed as earlier captions. Seeing other
         campuses needs "Set up this campus" once.
  1.64.0 "Show rows sooner" (Phone page, off by default): a full English row turns white after one preview, not
         two. The last two words heard are held back, and a row is corrected in place if later text differs.
  1.63.0 "Text cleanup", a list under Filters and cleanup; Always correct moved to Vocabulary. Cleanup rules
         change what people read, and the Spanish translated from it, but Whisper never sees them. Always correct feeds the previous line given to
         Whisper, so a matter of style there (Jesus's => Jesus') could change what it wrote next. The captions
         log keeps what Whisper wrote ("heard") when either list changed a line. "English row length" (3 to 10
         words) replaces the short rows switch. Settings that strongly affect latency are marked with a stopwatch.
  1.62.1 Always correct: a rule with an apostrophe works whether it is typed straight or curly (a Mac types
         curly ones by itself), and a rule in small letters keeps a capital it finds (Jesus's -> Jesus').
  1.62.0 Settings: "Translation model" is a menu (usual, Qwen 7B, Qwen 3B) instead of a text box.
  1.61.1 Campus setup: a relay that won't stay up on the droplet is named with its own error, after waiting
         up to 10 seconds for a restart, instead of a bare "systemctl is-active" failure.
  1.61.0 Test builds: the build workflow can publish v<version>-test.<n> from any branch. Only a Mac already
         running a test build is offered them, so the service Macs never are.
  1.60.0 Read manuscript: suggests names and unusual words from a Word or text file for the weekend's words.
         The app window shows the Appearance logo, and the Mac app is in the Dock and Command-Tab.
  1.59.0 Mute censored words (on by default): a masked or strong swear word is left out instead of shown.
         Phones no longer hop down a line when the oldest is dropped under the newest one.
  1.58.0 Send settings to all campuses (Campuses page): the same as Export settings, applied by each campus when
         its captions are off, with Undo last import. Both send buttons say exactly what they send.
  1.57.0 The words for a weekend sit inside the next service on the Schedule page, closed until wanted, with a
         shortcut to the general vocabulary (the new name for the vocabulary hint). A date under Coming up picks another day to edit.
  1.56.0 Words for a weekend or a day, on the Schedule page: added to the vocabulary hint on that date only, sent to
         every campus through the server, with each campus's own changes kept on top.
  1.55.0 The downloaded app updates itself: it says when a newer version is on the Releases page and installs it
         when Update is pressed, never during or just before captions. It asks for the microphone as it opens
         and warns if it isn't allowed. Wrong operator PINs are slowed down.
  1.54.0 Settings, Campuses: export the settings campuses share to a file, import it on another Mac after
         seeing what changes, and undo the last import (transfer.py).
  1.53.0 Phones are cleared a minute after captions end (a scheduled end or Stop), and at once on quitting.
         Phone page: after 400 lines, new ones no longer hop or slide the wrong way. Public phones need
         "Set up this campus" for that.
  1.52.0 Groundwork for the downloaded app: on a Mac, settings and other local data live in
         ~/Library/Application Support/SundayBridge, copied there once from the project folder.
         The app can be packaged (packaging/, built on GitHub).
  1.51.0 Phone page: the accent is the app's gradient or a color of your own, and the background is the soft
         gradient or plain.
  1.50.0 A second picture, the submark, and "Phone view logo/title": full logo with the language, or submark,
         title and EN/ES. Replaces "Show the title next to the logo". Public phones need "Set up this campus".
  1.49.0 Settings has a Campuses page: the campuses on the server, with Remove, beside setup, campus files,
         the SSH key and the setup guide. It and Public link and relay sit just above Advanced settings.
  1.48.0 Phones say which language they show, and the captions card counts each. The public relay needs the
         new files first ("Set up this campus"); until then only the total is shown.
  1.47.0 The app's captions card shows latency beside English and Spanish: from when a line's last words
         were heard to when it was posted, averaged over the last 5 lines. Needs live.py 1.9.13.
  1.46.1 Spanish phones: a line no longer rises in as English and then swaps to Spanish. It rises once, when
         the Spanish arrives (English is shown only if none comes in 3.5s). Spanish already on screen is
         replaced where it is; only new rows rise.
  1.46.0 A "Spanish line breaks" setting: Natural, Match English chunks, or Match English rows.
  1.45.0 Captions started by hand are titled Live Captions, not the next plan. A Live captions switch
         replaces Mute captions, the ring turns into Stop on hover, and the captions card is headed with
         the watching count and Clear screen. English and Spanish each run in their own column, drawn by
         the phone page itself, so they break and move as they do on phones. The "…" on Spanish phones has
         its own setting beside the one for English guessed words.
  1.44.0 Quitting while captions are live asks with the app's own dialog, from the gear and from the
         Mac's menus.
  1.43.0 The app's background is the phone page's soft purple glow, in place of the ribbons.
  1.42.0 Times are shown on a 12-hour clock, and the Schedule tab no longer repeats the next time
         above its card.
  1.41.0 Redesigned the Add picker on Schedule: folders start closed and open in place, one plan is
         picked and added, and there are no "Add all" buttons.
  1.40.0 "Set up this campus" no longer asks which Mac; making or using a campus file is under Other
         options.
  1.39.0 A written guide to setting up the DigitalOcean server (guide.py), linked under Public link
         and relay. SSH key can copy the key by itself.
  1.38.3 Dialogs sit in the middle of the window; yes-or-no questions are smaller and quieter.
  1.38.2 Yes-or-no questions are drawn by the page: the Mac window's confirm box ended the app.
  1.38.1 In the Mac app, files are chosen in a window run by a separate program: canceling the old
         one crashed the app.
  1.38.0 A "Live lyrics" switch on the dashboard turns song lyrics off. Add on Schedule opens a chooser that adds
         straight away. SSH key setup in the app. A problem in the file chooser or a confirm box can
         no longer close the app.
  1.37.0 Add campus under Public link and relay sets up a campus on the droplet without Terminal, and
         another Mac can load its campus file there. Lyrics tracks are picked from the list AbleSet
         sends; a saved one still matches when its capitals or "+LYRICS" change.
  1.36.0 Lyrics has its own Settings page: AbleSet's address and the English and Spanish tracks being
         listened to. "Audio and lyrics" is now "Audio".
  1.35.0 The app has a gear menu: Settings with a side panel (Appearance, Public link and relay, Audio
         and lyrics, Planning Center, Schedule, Advanced settings, About) and Quit, a gradient button. Every setting can be
         changed in the app; the operator page is for browsers only again. About checks for updates.
  1.34.0 Advanced settings looks like the rest of the app. Planning Center and weekly times moved to the
         app's Settings page.
  1.33.0 The app's dashboard shows Spanish beside the English (60/40). Stop appears there only for captions
         started by hand, and nowhere else in the app or its menu. Filtered text is logged.
  1.32.1 Schedule page: Add (gradient) and Refresh times sit under the plan card.
  1.32.0 Opened from the app, the operator page is "Advanced settings" and leaves out what the app's own
         screens already have. Every setting has a description.
  1.31.0 Captioning keeps going around lyrics: the sentence before a song and the first words after
         it are no longer lost. A song's first lyric waits for the sentence before it.
  1.30.0 Phones set to Spanish get lyrics from a Spanish lyrics track in Ableton, when there is one.
  1.29.0 Song lyrics from AbleSet (lyrics.py): while a line is up they are shown instead of captions.
  1.28.1 SundayBridge dashboard: the ring glows with the sound level, the watching count replaces the
         waveform and cards, a church name is shown above the campus, and one Mute captions button replaces
         Pause for music and Hide from phones. Phones no longer show "♪ Music" while muted.
  1.28.0 SundayBridge: a Mac app (sundaybridge.py) with a menu bar icon and a window (app_page.py).
         deploy_relay.py now warns before it could harm another campus.
  1.27.0 Up to five people per service time, picked from those scheduled in Planning Center, are added
         to the transcription hint so their names are spelled right more often (needs live.py 1.9.12).
  1.26.0 Planning Center: sign in, link service types or folders (and one-off plans), and their service
         times are scheduled (pco.py, planning.py).
  1.25.0 Several campuses can share one relay server: each has its own link and token
         (deploy_relay.py root@IP DOMAIN CAMPUS).
  1.24.0 Public relay: with a relay.json file the captions are also sent to relay.py on an internet
         server (push.py), which serves the phones.
  1.23.1 The weekly schedule has a Save button and says whether it saved; it used to save silently and
         dropped unfinished rows without a word.
  1.23.0 Weekly schedule (schedule.py): captions start and stop at set times and start again after a
         failure. Needs live.py 1.9.11.
  1.22.3 "Remove words added over silence" is off by default and can only remove words. Needs live.py 1.9.10.
  1.22.2 "Recommended" shortens lines over music again (band_max_utt 4); only its music filter stays off.
         Needs live.py 1.9.9.
  1.22.1 Phone page: smoother movement. The page is placed once per new line and the text then slides there,
         instead of being scrolled a little on every frame; browser scroll anchoring is off.
  1.22.0 Switch "Remove words added over silence" (added_words). Needs live.py 1.9.8.
  1.21.0 Settings profiles on the operator page: a built-in "Recommended" profile, plus saving, applying and
         deleting your own. A profile holds the tuning settings (PROFILE_KEYS).
  1.20.1 The "..." Whisper writes at the start or end of a split sentence is removed.
  1.20.0 The purple guess is hidden unless "Show guessed words" is on (show_guess, off by default). Words that
         turned white early but belong to the next line (the cut fell before them) are not written twice.
  1.19.1 The bar glides between sizes and positions instead of snapping.
  1.19.0 The bar covers every white row of the line at the anchor (rows turn white one at a time), growing as
         rows are added and starting over with the next line.
  1.18.0 A row that has turned white never changes again: the final text only adds the words after the rows
         already shown, and status refreshes no longer rebuild rows. The bar sits in the page (it moves with the
         text) and covers exactly the rows that most recently rose in together.
  1.17.0 Earlier text stays white (no fading of older lines); only the bar marks the newest line.
  1.16.0 The whole newest line (every row of it) is white, and the bar spans all of its rows, growing and shrinking
         with them. The newest row sits 75% down the screen.
  1.15.0 The newest line sits lower (68% down). A row joins the log only once it is complete and then rises in
         as one block (no left-to-right build); until then its words show as the purple guess. Older lines never
         animate, even when their final text arrives late.
  1.14.0 New text slides up as one piece (no word-by-word ripple).
  1.14.0 Operator page: live music meter with Auto detection and a sensitivity slider, Advanced sections, plain descriptions. Needs live.py 1.9.6.
  1.13.2 Language control shows the current language; tapping it opens a menu to pick another.
  1.13.1 Shorter lines while music plays under the speaker (band_max_utt). Needs live.py 1.9.5.
  1.13.0 Fixed reading position: the newest confirmed row sits at a fixed spot (56% down) marked by a bar
         that never moves; text scrolls through it. Guessed words (purple) are below, with no bar, and
         slide up into the slot when confirmed. Scrolling away makes every line solid.
  1.12.2 The line being spoken is shown in the log (purple) once two previews agree on the words, grows
         only, and is confirmed in place by the final text; nothing disappears or jumps.
  1.12.1 Smoother flow: display lines of about 8 words that unroll one at a time, a 9-word preview,
         and the newest text sits lower on the screen.
  1.12.0 Dark theme (near-black, violet and orange) for the viewer and operator pages.
         The old default blue accent is shown as orange; pick any color under Branding.
  1.11.2 Music filter measures against the line's own level (band_gap_db, band_min_level_db). Needs live.py 1.9.4.
  1.11.1 Operator: music filter (band_filter, band_min_logprob).
  1.11.0 Viewer shows long lines as short display lines (about 14 words, split at
         sentence and clause breaks) and a short live preview; max_utt default 7 s.
         Display only: the transcript and the audio chunks are unchanged.
  1.10.1 Needs live.py 1.9.0 (repeat guard for the Whisper context).
  1.10.0 Setting "Wait past the limit for a real pause" (cut_grace).
  1.9.0  The quiet-ending trim is gone (it clipped soft last words); setting
         "Drop short text that has no sound under it" replaces it.
  1.8.0  (removed) setting "Trim the quiet ending of each line".
  1.7.1  Spanish sentence groups use live.py's "cut off" mark, not just a
         lower-case start (with Whisper context on, continuations are capitalized).
  1.7.0  Whisper gets the end of the previous line as context (setting
         "Words of the previous line given to Whisper").
  1.6.0  Spanish follows whole sentences: a line that continues the previous one
         is retranslated together with it and replaces the earlier Spanish.
         Setting for how far back a forced cut looks for a quiet moment.
  1.5.0  Spanish translation (translate.py): Spanish text follows each English
         sentence, and phone viewers get an English / Español toggle.
  1.4.0  Version numbers shown at startup and on the operator page; refuses to
         run with a live.py that is too old.
  1.3.0  Pause for music (button + M key), voice-detection and hallucination
         filter controls, "Filtered out" list.
  1.2.0  Branding: logo upload, accent color, title options.
  1.1.0  Viewer page polish: continuous scrolling, no fading of older text.
  1.0.0  First release: viewer page, operator panel, settings, channel mixing.
"""
__version__ = "1.70.1"
MIN_LIVE = (1, 9, 19)  # oldest live.py this server can work with
import argparse
import base64
import hmac
import json
import queue
import re
import secrets
import socket
import sys
import threading
import time
import urllib.parse
from collections import deque
from datetime import datetime, timedelta
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

import live
import app_page
import app_settings
import paths
import guide
import relay_setup
import transfer
import ssh_key
import updates
import finder
import sharing
import versions
import words
import lyrics
import planning
import push
import report
import schedule
import service_log
import gpu
import translate


def _ver(s):
    try:
        return tuple(int(x) for x in str(s).split(".")[:3])
    except ValueError:
        return (0,)


LIVE_VERSION = getattr(live, "__version__", "unknown (very old)")
if _ver(LIVE_VERSION) < MIN_LIVE:
    sys.exit(
        f"\nVersion mismatch: server.py {__version__} needs live.py "
        f"{'.'.join(map(str, MIN_LIVE))} or newer, but the live.py in this folder is "
        f"{LIVE_VERSION}.\nCopy the newest live.py into the same folder as server.py "
        f"and start again.\n")

HERE = Path(__file__).resolve().parent

try:
    from bench import INITIAL_PROMPT
except Exception:  # noqa: BLE001
    INITIAL_PROMPT = "Sermon at a Christian church."

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
DEFAULTS = {
    # input
    "source": "device", "device": "", "channels": [0],
    "file": "", "file_start": 0.0, "file_speed": 1.0,
    # speech detection (change live)
    "threshold_db": -45.0, "hangover": 0.7, "preroll": 0.3,
    "min_speech": 0.2, "max_utt": 7.0, "partial_every": 1.5, "cut_search": 2.5, "cut_grace": 2.0,
    "band_max_utt": 4.0,
    "silent_text": True,
    "added_words": False,
    # over a steady band, keep only text Whisper is fairly sure of (guessed lyrics are dropped)
    "band_filter": True, "band_auto": True, "band_gap_db": 6.0, "band_min_level_db": -32.0, "band_min_logprob": -0.30,
    # voice detection: "energy" = loudness only, "neural" = loudness + Silero voice check
    "vad_mode": "energy", "vad_threshold": 0.5,
    # output filters (change live)
    "max_no_speech": 0.6, "min_logprob": -1.0, "max_compression": 2.4,
    "drop_annotations": True, "mute_censored": True, "min_words": 1,
    # mute captions (never saved: a restart always begins unmuted)
    "paused": False, "pause_label": "",  # what phones show while muted; empty = nothing
    # transcription
    "model": "mlx-community/whisper-large-v3-turbo", "language": "en",
    "prompt": INITIAL_PROMPT, "blocklist": "", "corrections": "", "screen_rules": "",
    "context_lines": 1,  # finished lines before this one that Whisper is given (live.context_text)
    # Spanish translation: "off", "marian" or "llm" (see translate.py)
    "translate": "off", "translate_model": "", "translate_style": "standard", "translate_context": 3, "translate_glossary": "",
    "translate_group": True, "english_first": True,
    "spanish_breaks": "natural",  # or "chunks" or "rows": laid out like the English
    # weekly start/stop times (see schedule.py)
    "schedule_on": False, "schedule": [],
    # Planning Center (see planning.py); the sign-in itself is kept in the Keychain, not here
    "pco_client_id": "", "pco_before": 15.0, "pco_after": 15.0,
    "pco_links": [], "pco_plans": [], "pco_skip": [],  # edited only through /api/pco
    "pco_slots": {}, "pco_added": {}, "pco_removed": {},  # whose names go in the prompt, per service
    "prompt_names": "",  # worked out by planning.py; never saved
    "week_words": "",  # today's words, from words.py; never saved
    # viewers
    "show_guess": False,
    "row_words": 8,  # about how many words go in each English row on phones; display only
    "early_rows": False,  # a full English row shows after one preview instead of two, and may be corrected
    "show_guess_es": True,  # the purple "…" on Spanish phones while someone is speaking
    "lyrics_on": True,  # the dashboard switch
    "lyrics_host": "", "lyrics_track": "", "lyrics_track_es": "",  # AbleSet's computer (empty = off) and lyrics track (empty = pick)
    "droplet": "",  # the relay server last used by Add campus (root@address)
    "church_name": "", "campus_name": "",  # shown at the top of the app's window
    "publish": True, "title": "Live Captions", "banner": "",
    # branding
    "accent": "#ff9a1f", "logo_size": 36, "logo_plate": False,
    "accent_style": "gradient",  # phone page highlights: the gradient, or "custom" (the accent color)
    "background": "gradient",  # phone page background: the soft gradient, or "plain"
    "phone_header": "logo",  # top of the phone page: "logo" (full logo) or "submark" (submark, title, EN/ES)
    # set by the logo upload itself (not editable through the settings API)
    "logo_type": "", "logo_ver": 0, "submark_type": "", "submark_ver": 0,
    # saved settings profiles: name -> {key: value} (edited only through /api/profile)
    "profiles": {},
    # private (not editable through the API)
    "operator_pin": "",
}

SHORT_ROW_WORDS = 5  # what the earlier "Short rows for English" switch stood for

# key -> (kind, ...constraints)
SPEC = {
    "source": ("choice", ["device", "file"]),
    "device": ("str",), "channels": ("channels",),
    "file": ("str",), "file_start": ("num", 0, 86400), "file_speed": ("num", 0.5, 8),
    "threshold_db": ("num", -90, 0), "hangover": ("num", 0.2, 3),
    "preroll": ("num", 0, 1.5), "min_speech": ("num", 0.1, 1),
    "max_utt": ("num", 3, 30), "partial_every": ("num", 0.5, 10),
    "cut_search": ("num", 0, 8), "cut_grace": ("num", 0, 6), "band_max_utt": ("num", 0, 30), "silent_text": ("bool",), "added_words": ("bool",),
    "band_filter": ("bool",), "band_auto": ("bool",), "band_gap_db": ("num", 1, 30), "band_min_level_db": ("num", -60, 0),
    "band_min_logprob": ("num", -3, 0),
    "vad_mode": ("choice", ["energy", "neural"]), "vad_threshold": ("num", 0.05, 0.99),
    "max_no_speech": ("num", 0, 1), "min_logprob": ("num", -5, 0),
    "max_compression": ("num", 1, 10), "drop_annotations": ("bool",), "mute_censored": ("bool",),
    "min_words": ("num", 0, 20), "paused": ("bool",), "pause_label": ("str",),
    "model": ("str",), "language": ("str",), "prompt": ("str",),
    "context_lines": ("num", 0, 4),
    "blocklist": ("str",), "corrections": ("str",), "screen_rules": ("str",),
    "translate": ("choice", list(translate.BACKENDS) + ["off"]),
    "translate_model": ("str",), "translate_style": ("choice", list(translate.STYLES)), "translate_context": ("num", 0, 3), "translate_glossary": ("str",),
    "translate_group": ("bool",), "english_first": ("bool",), "spanish_breaks": ("choice", ["natural", "chunks", "rows"]),
    "row_words": ("num", 3, 10), "early_rows": ("bool",), "show_guess": ("bool",), "show_guess_es": ("bool",),
    "schedule_on": ("bool",), "schedule": ("schedule",),
    "pco_client_id": ("str",), "pco_before": ("num", 0, 180), "pco_after": ("num", 0, 180),
    "lyrics_on": ("bool",), "lyrics_host": ("str",), "lyrics_track": ("str",), "lyrics_track_es": ("str",), "church_name": ("str",), "campus_name": ("str",), "publish": ("bool",), "title": ("str",), "banner": ("str",),
    "accent": ("color",), "accent_style": ("choice", ["gradient", "custom"]), "background": ("choice", ["gradient", "plain"]), "phone_header": ("choice", ["logo", "submark"]),
    "logo_size": ("num", 20, 80), "logo_plate": ("bool",),
}

# What a profile holds: how audio is cut and filtered. Not the input device, models, word lists,
# translation or viewer branding, so applying a profile never undoes those.
PROFILE_KEYS = (
    "threshold_db", "hangover", "preroll", "min_speech", "max_utt", "partial_every", "cut_search",
    "cut_grace", "band_max_utt", "silent_text", "added_words", "band_filter", "band_auto", "band_gap_db",
    "band_min_level_db", "band_min_logprob", "vad_mode", "vad_threshold", "max_no_speech",
    "min_logprob", "max_compression", "drop_annotations", "min_words", "context_lines", "show_guess",
    "show_guess_es",
)
RECOMMENDED_NAME = "Recommended"
RECOMMENDED = {k: DEFAULTS[k] for k in PROFILE_KEYS}
# Music detection also fires on fast speech, so until that is fixed it must not drop text. It still shortens
# lines: without that, speech over music posts in very long chunks.
RECOMMENDED.update(band_filter=False)

# Settings that are never written to settings.json.
EPHEMERAL = {"paused", "prompt_names", "week_words"}

# Changing these while running needs a restart of the audio/model.
RESTART_KEYS = {"source", "device", "channels", "file", "file_start",
                "file_speed", "model", "language", "translate",
                "translate_model", "translate_style"}


def clean(key, v):
    kind = SPEC[key]
    t = kind[0]
    if t == "num":
        x = float(v)
        if not (kind[1] <= x <= kind[2]):
            raise ValueError(f"{key} must be between {kind[1]} and {kind[2]}")
        return x
    if t == "color":
        s = str(v).strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", s):
            raise ValueError(f"{key} must look like #2458c9")
        return s.lower()
    if t == "bool":
        return bool(v)
    if t == "choice":
        if v not in kind[1]:
            raise ValueError(f"{key} must be one of {kind[1]}")
        return v
    if t == "schedule":
        return schedule.clean_entries(v)
    if t == "channels":
        lst = sorted({int(c) for c in v})
        if not lst or lst[0] < 0 or lst[-1] >= 128:
            raise ValueError("choose at least one valid channel")
        return lst
    s = str(v)
    if len(s) > 4000:
        raise ValueError(f"{key} is too long")
    return s


class Settings:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.d = json.loads(json.dumps(DEFAULTS))
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                for k, v in saved.items():
                    if k in DEFAULTS and k not in EPHEMERAL:
                        self.d[k] = v
                if self.d.get("pause_label") == "♪ Music":
                    self.d["pause_label"] = ""  # the old default: phones no longer say "Music"
                for values in (self.d, *(self.d.get("profiles") or {}).values()):
                    transfer.context_lines(values, saved if values is self.d else values)
                if "row_words" not in saved and saved.get("short_rows"):
                    self.d["row_words"] = SHORT_ROW_WORDS
                if "accent_style" not in saved and str(self.d["accent"]).lower() not in ("#ff9a1f", "#2458c9"):
                    self.d["accent_style"] = "custom"  # a color picked before there was a choice stays
            except Exception as e:  # noqa: BLE001
                print(f"Could not read {self.path.name} ({e}); using defaults.",
                      file=sys.stderr)
        if not self.d.get("operator_pin"):
            self.d["operator_pin"] = "".join(secrets.choice("0123456789") for _ in range(6))
            self.save()

    def save(self):
        tmp = self.path.with_suffix(".tmp")
        keep = {k: v for k, v in self.d.items() if k not in EPHEMERAL}
        tmp.write_text(json.dumps(keep, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def update(self, changes):
        """Validate everything first, then apply. Returns the set of changed keys."""
        cleaned = {}
        for k, v in changes.items():
            if k not in SPEC:
                raise ValueError(f"unknown setting: {k}")
            cleaned[k] = clean(k, v)
        with self.lock:
            changed = {k for k, v in cleaned.items() if self.d.get(k) != v}
            self.d.update(cleaned)
            # Music detection: "auto" means the tuned built-in values. Turning it on restores them;
            # moving the sensitivity (or the minimum level) by hand turns it off.
            if cleaned.get("band_auto") is True:
                self.d["band_gap_db"] = DEFAULTS["band_gap_db"]
                self.d["band_min_level_db"] = DEFAULTS["band_min_level_db"]
                changed |= {"band_gap_db", "band_min_level_db"}
            elif "band_auto" not in cleaned and changed & {"band_gap_db", "band_min_level_db"}:
                self.d["band_auto"] = False
                changed.add("band_auto")
            if changed:
                self.save()
        return changed

    def profiles(self):
        """Name -> values, the built-in one first. Keys a saved profile lacks come from it."""
        out = {RECOMMENDED_NAME: dict(RECOMMENDED)}
        saved = self.d.get("profiles")
        for name, values in (saved.items() if isinstance(saved, dict) else ()):
            out[name] = {**RECOMMENDED, **{k: v for k, v in values.items() if k in PROFILE_KEYS}}
        return out

    def active_profile(self):
        """The profile the current settings match exactly, or ""."""
        for name, values in self.profiles().items():
            if all(self.d.get(k) == v for k, v in values.items()):
                return name
        return ""

    def profile_action(self, action, name):
        """apply, save or delete a profile. Returns the set of changed settings."""
        name = str(name or "").strip()
        if not name or len(name) > 40:
            raise ValueError("give the profile a name of up to 40 characters")
        if action == "apply":
            values = self.profiles().get(name)
            if values is None:
                raise ValueError(f"no profile called {name}")
            return self.update(values)
        if action not in ("save", "delete"):
            raise ValueError("unknown profile action")
        if name.lower() == RECOMMENDED_NAME.lower():
            raise ValueError(f"{RECOMMENDED_NAME} is built in; choose another name")
        with self.lock:
            saved = dict(self.d.get("profiles") or {})
            if action == "save":
                saved[name] = {k: self.d[k] for k in PROFILE_KEYS}
            elif saved.pop(name, None) is None:
                raise ValueError(f"no profile called {name}")
            self.d["profiles"] = saved
            self.save()
        return set()

    def set_internal(self, **kw):
        """For values the app itself sets (not reachable through the API)."""
        with self.lock:
            self.d.update(kw)
            self.save()

    def public(self):
        return {k: v for k, v in self.d.items() if k != "operator_pin"}


LYRIC_WAIT = 4.0  # longest the first lyric of a song waits for the sentence before it


class Cfg:
    """Live attribute view of the settings dict, for live.run()."""

    def __init__(self, d, lyrics=lambda: None, lyrics_taken=None, previews_yield=None):
        self._d, self._lyrics, self._taken = d, lyrics, lyrics_taken
        self._yield = previews_yield

    def __getattr__(self, k):
        if k == "lyrics":
            return self._lyrics()  # see live.run
        if k == "lyrics_taken":
            return self._taken
        if k == "previews_yield":
            return self._yield
        try:
            return self._d[k]
        except KeyError:
            raise AttributeError(k) from None


# --------------------------------------------------------------------------
# Pub/sub for server-sent events
# --------------------------------------------------------------------------
class Hub:
    def __init__(self, backlog=40):
        self.lock = threading.Lock()
        self.clients = set()
        self.internal = set()  # subscribers that are not phones (the relay feed)
        self.remote = 0        # phones connected to the public relay
        self.remote_es = 0     # ... of them showing Spanish; None when the relay is too old to say
        self.spanish = set()   # subscribers showing Spanish
        self.backlog = deque(maxlen=backlog)
        self.tbacklog = deque(maxlen=backlog)  # Spanish for the sentences above
        self.status = None
        self.seq = 0
        self.boot = secrets.token_hex(4)

    def subscribe(self, internal=False, spanish=False):
        q = queue.Queue(maxsize=300)
        with self.lock:
            self.clients.add(q)
            if spanish:
                self.spanish.add(q)
            if internal:
                self.internal.add(q)
            if self.status:
                q.put_nowait(self.status)
            for ev in self.backlog:
                q.put_nowait(ev)
            for ev in self.tbacklog:
                q.put_nowait(ev)
        return q

    def unsubscribe(self, q):
        with self.lock:
            self.clients.discard(q)
            self.internal.discard(q)
            self.spanish.discard(q)

    def _replace(self, ev):
        """A finished line that now reads differently keeps its number and its place. False: it is not kept here."""
        for i, e in enumerate(self.backlog):
            if e.get("seq") == ev["seq"]:
                self.backlog[i] = ev
                return True
        return False

    def publish(self, ev):
        with self.lock:
            if ev["type"] == "final" and ev.get("rejoin"):
                self._replace(ev)
            elif ev["type"] == "final" and ev.get("text"):
                self.seq += 1
                ev["seq"] = self.seq
                self.backlog.append(ev)
            elif ev["type"] == "translation":
                newer = set(ev.get("keys") or [ev.get("seq")])
                kept = [e for e in self.tbacklog if e.get("seq") not in newer]
                self.tbacklog.clear()
                self.tbacklog.extend(kept)
                self.tbacklog.append(ev)
            elif ev["type"] == "status":
                self.status = ev
            elif ev["type"] == "clear":
                self.backlog.clear()
                self.tbacklog.clear()
            targets = list(self.clients)
        for q in targets:
            try:
                q.put_nowait(ev)
            except queue.Full:
                pass  # a stalled client just misses events

    def count(self):
        with self.lock:
            return len(self.clients - self.internal) + self.remote

    def count_es(self):
        """How many of count() show Spanish, or None when that is not known."""
        with self.lock:
            if self.remote and self.remote_es is None:
                return None
            return len(self.spanish - self.internal) + (self.remote_es if self.remote else 0)


# --------------------------------------------------------------------------
# Engine: owns the audio thread and model
# --------------------------------------------------------------------------
def list_devices():
    import sounddevice as sd

    out = []
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            out.append({"index": i, "name": d["name"],
                        "channels": int(d["max_input_channels"]),
                        "rate": int(d["default_samplerate"])})
    return out


_LEAD_DOTS = re.compile(r"^\s*(?:(?:\.{2,}|\u2026)\s*)+")
_TAIL_DOTS = re.compile(r"(?:\s*(?:\.{2,}|\u2026))+(?=[\"'\u201d\u2019]?\s*$)")


def strip_ellipses(text):
    """(text without a leading or trailing "...", whether it had a leading one)."""
    rest = _LEAD_DOTS.sub("", text)
    return _TAIL_DOTS.sub("", rest).strip(), rest != text


def corrected(found, wrong, right):
    """What replaces `found`, the words a "wrong => right" rule matched."""
    # Captions keep one style of apostrophe, whichever the rule was typed with
    mark = re.search("['’]", found)
    if mark:
        right = re.sub("['’]", mark.group(), right)
    # A rule typed in small letters is about spelling, so capitals stay. One that is only about
    # capitals (Amen => amen), or has any on either side, is followed as typed.
    if wrong != wrong.lower() or right != right.lower() or wrong == right:
        return right
    old, new = found.split(), right.split(" ")
    for i in range(len(new) if len(new) == len(old) else 1):
        if old[i][:1].isupper():
            new[i] = new[i][:1].upper() + new[i][1:]
    return " ".join(new)


class Engine:
    def __init__(self, settings, op_hub, pub_hub, fn_factory=None,
                 source_factory=None, logpath=None, vad_factory=None):
        self.s = settings
        self.nv = live.NeuralVad(vad_factory)
        self._vad_on, self._vad_broken = False, False
        self.warning, self.tx = "", None
        self.trans, self.trans_failed, self.groups = None, False, None
        self.fn = None
        self._line = None  # the last finished line: its id and its numbers on this Mac and on phones
        self.op_hub, self.pub_hub = op_hub, pub_hub
        self.fn_factory = fn_factory or live.make_whisper_fn
        self.source_factory = source_factory
        self.lock = threading.RLock()
        self.thread, self.stop_evt = None, None
        self.state, self.error, self.pending_restart = "stopped", "", False
        self.transcribing = True
        self.lyrics_on = False  # lyrics have the screens (lyrics.py)
        self.lyric_line = False # and a lyric line is up right now
        self._said_out = False  # the sentence before this song has been sent out
        self._song_t = 0.0
        self._lyric_op = None  # the number this Mac's window knows the lyric line by
        self.lags = deque(maxlen=20)
        self.delays = {"en": deque(maxlen=5), "es": deque(maxlen=5)}  # words heard to line posted, for the website
        self.spoke_at = self.music_at = 0.0  # when speech was last heard; since when music has been
        self._heard = {}  # this Mac's line number -> when its last words were heard
        self._last_level_t = 0.0
        self._lv = deque(maxlen=30)  # last 3 s of chunk levels, for the music meter
        self._rules = {}  # setting -> (its text, the rules read from it)
        self.record = lambda rec: None  # the service log (service_log.py), set by App
        self.logf = open(logpath, "a", encoding="utf-8") if logpath else None  # one plain file, for tests

    def _log(self, rec):
        if self.logf:
            self.logf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self.logf.flush()
        self.record(rec)

    # ---- status -----------------------------------------------------------
    def snapshot(self):
        avg = sum(self.lags) / len(self.lags) if self.lags else None
        return {"state": self.state, "error": self.error,
                "pending_restart": self.pending_restart,
                "avg_lag": None if avg is None else round(avg, 2),
                "warning": self.warning,
                "viewers": self.pub_hub.count(),
                "viewers_es": self.pub_hub.count_es()}

    def push_status(self):
        d = self.s.d
        self.pub_hub.publish({
            "type": "status", "boot": self.pub_hub.boot,
            "live": self.state == "running" and bool(d["publish"]),
            "title": d["title"], "banner": d["banner"],
            "accent": "#ff9a1f" if str(d["accent"]).lower() == "#2458c9" else d["accent"], "header": d["phone_header"],
            "accent_style": d["accent_style"], "background": d["background"],
            "show_title": d["phone_header"] == "submark",  # for a phone page older than "header"
            "logo": f"logo?v={d['logo_ver']}" if d["logo_type"] else "",
            "submark": f"submark?v={d['submark_ver']}" if d["submark_type"] else "",
            "logo_size": d["logo_size"], "logo_plate": bool(d["logo_plate"]),
            "paused": bool(d["paused"]), "show_guess": bool(d["show_guess"]), "show_guess_es": bool(d["show_guess_es"]), "pause_label": d["pause_label"].strip() or " ",
            "translate": d["translate"] != "off" and not self.trans_failed,
            "spanish_breaks": d["spanish_breaks"], "row_words": int(d["row_words"]), "early_rows": bool(d["early_rows"]),
            "short_rows": d["row_words"] <= 6})  # for a phone page older than "row_words"

    def _set_state(self, state, error=""):
        self.state, self.error = state, error
        self.op_hub.publish({"type": "state", **self.snapshot()})
        self.push_status()

    def after_settings(self, changed):
        alive = self.thread is not None and self.thread.is_alive()
        if alive and changed & RESTART_KEYS:
            self.pending_restart = True
        self.op_hub.publish({"type": "state", **self.snapshot()})
        self.push_status()

    # ---- lifecycle --------------------------------------------------------
    def start(self, transcribe=True):
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                return False
            self.transcribing = transcribe
            self.stop_evt = threading.Event()
            self.pending_restart = False
            self.warning, self._vad_broken, self._vad_on = "", False, False
            self.trans_failed = False
            for d in self.delays.values():
                d.clear()
            self.thread = threading.Thread(
                target=self._main, args=(self.stop_evt, transcribe), daemon=True)
            self.thread.start()
            return True

    def stop(self):
        with self.lock:
            ev, t = self.stop_evt, self.thread
        if ev:
            ev.set()
        if t and t.is_alive():
            t.join(timeout=20)

    def refresh_devices(self):
        """
        Re-read the list of audio devices. It is otherwise fixed when the audio library loads, so
        a device that appears later (Dante starting after login) would never be found.
        Only call while no audio is open.
        """
        if self.source_factory or self.s.d["source"] != "device":
            return
        try:
            import sounddevice as sd

            sd._terminate()
            sd._initialize()
        except Exception as e:  # noqa: BLE001
            print(f"[engine] could not refresh audio devices: {e}", file=sys.stderr)

    def restart(self):
        mode = self.transcribing
        self.stop()
        return self.start(mode)

    def _resolve_device(self, name):
        import sounddevice as sd

        devs = [(i, d) for i, d in enumerate(sd.query_devices())
                if d["max_input_channels"] > 0]
        if name:
            for i, d in devs:
                if d["name"] == name:
                    return i
            raise ValueError(f"Input device not found: {name}")
        for i, d in devs:  # default: prefer Dante Virtual Soundcard
            if "dante" in d["name"].lower():
                return i
        default = sd.default.device[0]
        if default is not None and default >= 0:
            return default
        if devs:
            return devs[0][0]
        raise ValueError("No audio input devices found")

    def _make_source(self, stop):
        d = self.s.d
        if self.source_factory:
            return self.source_factory(stop)
        if d["source"] == "file":
            p = Path(d["file"]).expanduser()
            if not p.is_file():
                raise ValueError(f"File not found: {d['file']}")
            return live.file_source(str(p), d["file_start"], d["file_speed"], stop)
        return live.device_source(self._resolve_device(d["device"]), d["channels"], stop)

    def _main(self, stop, transcribe):
        tx = None
        error = ""
        try:
            self._set_state("loading" if transcribe else "monitoring")
            if transcribe:
                fn = self.fn_factory(self.s.d["model"], self.s.d["language"],
                                     self.s.d, self._on_drop)
                self.fn = fn
                fn(np.zeros(live.SR, dtype=np.float32))  # warm-up / model load
                if stop.is_set():
                    return
                self._load_translator()
                if stop.is_set():
                    return
                tx = live.Transcriber(fn, self._emit)
                tx.on_held = self._report_drop
                self.tx = tx
            source = self._make_source(stop)
            self._set_state("running" if transcribe else "monitoring")
            live.run(source, Cfg(self.s.d, self.lyric_state, self.lyrics_taken, self.spanish_waiting), tx or live.NullTranscriber(),
                     on_level=self._on_level, detector=self._detect)
        except Exception as e:  # noqa: BLE001
            error = f"{type(e).__name__}: {e}"
            print(f"[engine] {error}", file=sys.stderr)
        finally:
            if tx:
                tx.close()
            self.tx = None
            if self.trans:
                self.trans.close()
                self.trans = None
            self.groups = None
            self._set_state("stopped", error)

    def spanish_waiting(self):
        """True while previews should give way to the Spanish (see live.run)."""
        worker = self.trans
        return worker is not None and worker.needs_gpu()

    # ---- lyrics -----------------------------------------------------------
    def lyric_state(self):
        return ("line" if self.lyric_line else "gap") if self.lyrics_on else None

    def lyrics_taken(self):
        self._said_out = True

    def lyric_ready(self):
        """False while the first lyric should wait for the last sentence before the song."""
        return (self._said_out or self.tx is None
                or time.monotonic() - self._song_t >= LYRIC_WAIT)

    def set_lyrics(self, on):
        if on:
            self._said_out, self._song_t = False, time.monotonic()
        self.lyrics_on = on
        if on:  # an unfinished guess at what was being said goes away
            self.op_hub.publish({"type": "partial", "text": ""})
        self.op_hub.publish({"type": "lyrics", "live": on})

    def show_lyric(self, line, spanish=""):
        """
        Put one lyric line on the screens, like a caption. It is not logged or machine translated.
        Returns the number phones know it by (0 if not sent to them), or None if it was not shown.
        """
        if self.state != "running" or self.s.d["paused"] or not self.lyric_ready():
            return None
        mine = {"type": "final", "text": line, "lag": 0.0, "lyric": True}
        self.op_hub.publish(mine)
        self._lyric_op = mine.get("seq")
        if not self.s.d["publish"]:
            self.show_spanish(0, spanish or line)
            return 0
        ev = {"type": "final", "text": line}
        self.pub_hub.publish(ev)  # fills in ev["seq"]
        self.show_spanish(ev["seq"], spanish or line)  # no Spanish line: the words as written
        return ev["seq"]

    def show_spanish(self, seq, text):
        """The Spanish for lyric line `seq` (0: not sent to phones), here and on Spanish phones."""
        if not self.s.d["paused"] and self.s.d["translate"] != "off" and self._lyric_op:
            self.op_hub.publish({"type": "translation", "text": "", "es": text, "lag": 0.0,
                                 "seq": self._lyric_op, "keys": [self._lyric_op]})
        if seq and self.s.d["publish"] and not self.s.d["paused"] and self.s.d["translate"] != "off":
            self.pub_hub.publish({"type": "translation", "seq": seq, "keys": [seq], "text": text})

    # ---- events -----------------------------------------------------------
    def _on_level(self, db, loud, in_speech, prob=None):
        self._lv.append(float(db))
        now = time.time()
        if now - self._last_level_t >= 0.1:
            self._last_level_t = now
            gap = music = None
            if len(self._lv) == self._lv.maxlen:
                level, g = live.steadiness(self._lv)
                gap = round(g, 1)
                music = bool(level > self.s.d["band_min_level_db"] and g < self.s.d["band_gap_db"])
            self.music_at = (self.music_at or now) if music else 0.0
            if in_speech or loud:
                self.spoke_at = now
            self.op_hub.publish({"type": "level", "db": round(float(db), 1),
                                 "gap": gap, "music": music,
                                 "speaking": bool(in_speech or loud),
                                 "prob": None if prob is None else round(float(prob), 2)})

    def _detect(self, chunk):
        """Voice probability for this chunk, or None when voice detection is off."""
        if self.s.d["vad_mode"] != "neural" or self._vad_broken:
            self._vad_on = False
            return None
        try:
            if not self._vad_on:  # just switched on: start from a clean state
                self.nv.load()
                self.nv.reset()
                self._vad_on = True
            return self.nv(chunk)
        except ImportError:
            self.warning = ("Voice detection needs one more install: "
                            "pip install silero-vad-lite   (using loudness only until then)")
        except Exception as e:  # noqa: BLE001
            self.warning = f"Voice detection failed ({type(e).__name__}: {e}); using loudness only."
        self._vad_broken, self._vad_on = True, False
        print(f"[engine] {self.warning}", file=sys.stderr)
        self.op_hub.publish({"type": "state", **self.snapshot()})
        return None

    def _on_drop(self, text, reason):
        tx = self.tx
        kind = getattr(tx, "kind", "final")
        if kind == "ahead":
            tx.held.append((text, reason))  # reported if this turns out to be the finished line
        elif kind == "final":  # report what happens to finished sentences, not to previews
            self._report_drop(text, reason)

    def _report_drop(self, text, reason):
        ev = {"type": "dropped", "text": text[:200], "reason": reason, "t": time.time()}
        self._log(ev)  # kept for debugging
        self.op_hub.publish(ev)

    def _fix(self, text, key="corrections"):
        """Apply a list of "wrong => right" rules: Always correct, or "screen_rules"."""
        src = self.s.d[key]
        if self._rules.get(key, (None,))[0] != src:
            rules = []
            for line in src.splitlines():
                if "=>" in line:
                    a, b = line.split("=>", 1)
                    a, b = a.strip(), b.strip()
                    if a:
                        rules.append((translate.whole_words(a), a, b))
            self._rules[key] = src, rules
        for rx, a, b in self._rules[key][1]:
            text = rx.sub(lambda m, a=a, b=b: corrected(m.group(), a, b), text)
        return text

    def _load_translator(self):
        d = self.s.d
        if d["translate"] == "off":
            return
        try:
            m = d["translate_model"] or None
            if d["translate"] == "marian" and m and m.startswith("mlx-community/"):
                m = None   # the menu's Qwen choice is only for the LLM translator
            tr = translate.make_translator(d["translate"], m, d["translate_style"])
            tr.load()
        except Exception as e:  # noqa: BLE001
            self.trans_failed = True
            self.warning = (f"Español translation unavailable ({type(e).__name__}: {e}). "
                            "Captions continue in English.")
            print(f"[engine] {self.warning}", file=sys.stderr)
            self.op_hub.publish({"type": "state", **self.snapshot()})
            return
        self.groups = translate.GroupTracker(enabled=bool(d["translate_group"]))
        self.trans = translate.TranslationWorker(
            tr, lambda: self.s.d["translate_glossary"], self._on_translation,
            lambda: self.s.d["translate_context"])

    def _on_translation(self, keys, en, es, secs):
        revised = len(keys) > 1
        ops = [o for _, o in keys]
        heard = self._heard.get(ops[-1])  # for a sentence over several lines, its newest one
        # lag: the model's own time. delay: from the words being heard to the Spanish (what viewers feel).
        rec = {"type": "translation", "keys": ops, "text": en, "es": es, "revised": revised, "lag": round(secs, 2),
               "model": getattr(self.trans.tr, "model", "") if self.trans else "",
               "style": self.s.d["translate_style"], "context": int(self.s.d["translate_context"]), "t": time.time()}
        if heard is not None:
            rec["delay"] = round(time.time() - heard, 2)
        self._log(rec)
        ev = {"type": "translation", "text": en, "es": es, "seq": ops[0], "keys": ops,
              "revised": revised, "lag": round(secs, 2)}
        if heard is not None:
            ev["delay"] = round(time.time() - heard, 2)
            self.delays["es"].append(ev["delay"])
        self.op_hub.publish(ev)
        ks = [k for k, _ in keys if k is not None]
        if ks and self.s.d["publish"]:
            self.pub_hub.publish({"type": "translation", "seq": ks[0], "keys": ks,
                                  "text": es})

    def _emit(self, ev):
        if self.lyrics_on and ev["type"] == "partial":
            return  # a late guess must not sit under the lyrics
        heard = ev["text"]
        fixed = self._fix(heard)
        base, led = strip_ellipses(fixed)  # what Whisper is given for context
        shown = self._fix(base, "screen_rules")
        text = shown.strip()  # what people read, and what is translated
        ev = {**ev, "text": text}
        if led and ev["type"] == "final":
            ev["cont"] = True  # keep the "carries on" mark the dots stood for (Spanish grouping)
        publish = bool(self.s.d["publish"])
        if ev["type"] == "final" and text and hasattr(self.fn, "correct"):
            self.fn.correct(base)  # context for Whisper: the corrected text
        line, rejoin = self._line, bool(ev.pop("rejoin", False))
        rejoin = rejoin and bool(text and line and line["id"] == ev.get("id", 0) - 1)
        opev = dict(ev)
        if rejoin:  # the line before, with its last words: it takes that line's place everywhere
            opev.update(seq=line["op"], rejoin=True)
        self.op_hub.publish(opev)  # fills in opev["seq"] for finals
        if ev["type"] == "final" and text:
            self.lags.append(ev["lag"])
            rec = {**opev, "published": publish}
            if fixed != heard or shown != base:
                rec["heard"] = heard  # what Whisper wrote, before either list
            self._log(rec)
        if ev["type"] == "final" and text and "delay" in ev:
            self._heard[opev["seq"]] = time.time() - ev["delay"]
            self.delays["en"].append(ev["delay"])
            while len(self._heard) > 50:
                del self._heard[next(iter(self._heard))]
        worker, groups = self.trans, self.groups
        pev, grp = None, None
        if publish:
            pev = {"type": ev["type"], "text": text, "id": ev.get("id")}
        if ev["type"] == "final" and text and worker and groups:
            # matching the English means one piece of Spanish for each piece of English
            if rejoin:
                grp = groups.replace(text)
            groups.enabled = bool(self.s.d["translate_group"]) and self.s.d["spanish_breaks"] == "natural"
            gpu.enabled = bool(self.s.d["english_first"])
            if not rejoin:
                grp, cont = groups.add(text, ev.get("cont", False))
                if pev is not None and cont:
                    pev["cont"] = True  # tells the phone this line continues the one above
        if rejoin and pev is not None:
            pev = {**pev, "seq": line["pub"], "cont": line["cont"], "rejoin": True} if line["pub"] else None
        if pev is not None:
            self.pub_hub.publish(pev)  # fills in pev["seq"] for finals
        if ev["type"] == "final" and text:
            self._line = {"id": ev.get("id", 0), "op": opev.get("seq"),
                          "pub": pev.get("seq") if pev else None, "cont": bool(pev and pev.get("cont"))}
        if grp is not None:
            if not rejoin:
                grp["keys"].append((pev.get("seq") if pev else None, opev.get("seq")))  # phones, this Mac
            worker.submit(grp["id"], grp["keys"],
                          translate.join_texts(grp["texts"], grp["conts"]))


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------
MAX_LOGO = 2 * 1024 * 1024


def sniff_image(b):
    """Identify the image from its own bytes (never trust the filename or browser)."""
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[:4] == b"GIF8":
        return "image/gif"
    head = b[:4096].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if head.startswith((b"<svg", b"<?xml", b"<!doctype svg")) and b"<svg" in head:
        return "image/svg+xml"
    return None


class App:
    def __init__(self, settings, engine, op_hub, pub_hub, logo_path=None, pco_cache=None):
        self.s, self.engine = settings, engine
        self.op_hub, self.pub_hub = op_hub, pub_hub
        self.pin = settings.d["operator_pin"]
        self.logo_path = Path(logo_path or paths.data_dir() / "logo.dat")
        self.scheduler = schedule.Scheduler(settings, engine)
        self.lyrics = lyrics.Lyrics(settings, engine)
        self.relay = None  # push.Pusher when relay.json exists
        self.relay_url = ""  # the public link, when there is a relay
        self.campus = relay_setup.Setup()
        self.pending_import = None  # a settings file that was picked and shown, not yet applied
        self.viewer_url = ""  # the link on this network
        self.local_key = ""  # set by the Mac app: its window signs in with this instead of the PIN
        self.on_quit = None  # set by the Mac app: closes it
        self.mic = None  # set by the Mac app: () -> "" or why the microphone can't be used
        self.pin_guard = PinGuard()
        self.login = None  # set by the Mac app: (is it on, turn it on or off)
        self.planning = planning.Planning(
            settings, pco_cache or Path(settings.path).with_name("pco_times.json"))
        self.scheduler.dated = self.planning.windows
        self.words = words.Words(settings, Path(settings.path).parent, run=relay_setup.runner())
        self.sharing = sharing.Sharing(self, Path(settings.path).parent, clean, PROFILE_KEYS, sniff_image,
                                       MAX_LOGO, run=relay_setup.runner())
        self.versions = versions.Versions(self, Path(settings.path).parent, clean, run=relay_setup.runner())
        self.log = service_log.ServiceLog(self, Path(settings.path).parent)
        engine.record = self.log.record
        self.updater = updates.Updater(__version__, Path(settings.path).parent, engine, self.scheduler,
                                       paths.PACKAGED)

    def image_path(self, kind):
        """Where the "logo" or the "submark" is kept."""
        return self.logo_path if kind == "logo" else self.logo_path.with_name("submark.dat")

    def logo(self, kind="logo"):
        """(bytes, mime) of the current logo or submark, or None."""
        mime = self.s.d.get(f"{kind}_type")
        if not mime:
            return None
        try:
            return self.image_path(kind).read_bytes(), mime
        except OSError:
            return None

    def set_logo(self, data, kind="logo"):
        if len(data) > MAX_LOGO:
            raise ValueError(f"The {kind} must be under 2 MB.")
        mime = sniff_image(data)
        if mime is None:
            raise ValueError("Please choose a PNG, JPEG, WebP, GIF or SVG image.")
        path = self.image_path(kind)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        self.s.set_internal(**{f"{kind}_type": mime, f"{kind}_ver": int(time.time() * 1000)})
        self.engine.after_settings({"logo"})

    def clear_logo(self, kind="logo"):
        try:
            self.image_path(kind).unlink()
        except OSError:
            pass
        self.s.set_internal(**{f"{kind}_type": "", f"{kind}_ver": int(time.time() * 1000)})
        self.engine.after_settings({"logo"})

    def settings_for_log(self):
        """What a service's log keeps: every setting an operator can change, less accounts, addresses and vocabulary."""
        leave = {"pco_client_id", "lyrics_host", "file", "schedule", "prompt"}
        return {"server": __version__, "live": LIVE_VERSION,
                **{k: self.s.d.get(k) for k in SPEC if k not in leave}}

    def report_now(self):
        """For the monitoring website, by way of the relay (report.py)."""
        return report.now(self)

    def report_about(self):
        return report.about(self, next_word_date(self), __version__)

    def state_for_menu(self):
        """What the Mac app's menu needs; cheap enough to ask every second."""
        return {"settings": self.s.public(), "engine": self.engine.snapshot(),
                "schedule": self.scheduler.info(), "public_url": self.relay_url,
                "update": self.updater.status()["available"]}

    def state(self):
        try:
            devices, dev_err = list_devices(), ""
        except Exception as e:  # noqa: BLE001
            devices, dev_err = [], f"{type(e).__name__}: {e}"
        return {"versions": {"server": __version__, "live": LIVE_VERSION},
                "settings": self.s.public(), "engine": self.engine.snapshot(),
                "schedule_status": self.scheduler.status(),
                "relay_status": self.relay.status if self.relay else "not set up",
                "public_url": self.relay_url, "viewer_url": self.viewer_url,
                "can_quit": bool(self.on_quit), "packaged": paths.PACKAGED, "login": self.login[0]() if self.login else None,
                "update": self.updater.status(), "mic_problem": self.mic() if self.mic else "",
                "schedule": self.scheduler.info(), "lyrics": self.lyrics.status(),
                "devices": devices, "device_error": dev_err,
                "profiles": list(self.s.profiles()), "profile": self.s.active_profile()}


def campus_action(app, body):
    """The Campuses page. Only from the Mac app: it runs ssh with this Mac user's key."""
    if not app.local_key:
        raise ValueError("Campuses are set up in the SundayBridge app.")
    if not isinstance(body, dict):
        raise ValueError("expected an object")
    act = body.get("action")
    connect = lambda: connect_relay(app, app.campus.folder)
    if act == "reveal":
        app.campus.reveal(body.get("name"))
        return {}
    if act == "key":
        return ssh_key.status()
    if act == "make_key":
        return ssh_key.create()
    if act == "fingerprint":
        return {"fingerprint": ssh_key.fingerprint(body.get("host"))}
    if act == "trust":
        ssh_key.trust(body.get("host"), str(body.get("fingerprint") or ""))
        return {}
    if act == "test":
        host = app.campus.test(body)
        app.s.set_internal(droplet=host)
        return {"host": host}
    if act == "list":
        found = app.campus.campuses(body)
        app.s.set_internal(droplet=found["host"])
        return found
    if act == "check":
        found = app.campus.check(body)
        app.s.set_internal(droplet=found["host"])
        return found
    if act == "site_update":  # captions carry on
        return app.campus.site_update(body)
    if act not in ("deploy", "remove", "site", "use", "pick"):
        raise ValueError("unknown action")
    # these interrupt captions on phones
    if app.engine.state == "running":
        raise ValueError("Captions are live on this Mac. Do this outside a service.")
    if act == "remove":
        return app.campus.remove(body, lambda: disconnect_relay(app))
    if act == "site":
        found = app.campus.site(body)
        app.s.set_internal(droplet=found["host"])
        return found
    if act == "pick":  # choose the campus file in a Mac window, then use it
        path = relay_setup.choose_file("Choose the campus file (relay-CAMPUS.json)")
        if path is None:
            return {}
        with open(path, encoding="utf-8", errors="replace") as f:
            return {"link": app.campus.use(f.read(2000), connect)}
    if act == "use":
        return {"link": app.campus.use(str(body.get("text") or ""), connect)}
    found = app.campus.deploy(body, connect)
    app.s.set_internal(droplet=found["host"])
    return found


def next_word_date(app):
    """The date the words box opens on: the next planned service, else the next scheduled time or Sunday."""
    today = app.words.today()
    event = app.planning.current_event()
    if event:
        return words.day_key(max(today, planning.local(event["start"]).date()))
    upcoming = app.scheduler.info()
    start = (upcoming.get("window") or upcoming.get("next") or [""])[0]
    if start:
        return words.day_key(max(today, datetime.fromisoformat(start).date()))
    return words.day_key(today + timedelta(days=(6 - today.weekday()) % 7))


def words_action(app, body):
    """The words box on the Schedule page. Sending to the campuses is only for the Mac app: it uses ssh."""
    if not isinstance(body, dict):
        raise ValueError("expected an object")
    act = body.get("action")
    try:
        key = words.day_key(str(body["date"])) if body.get("date") else next_word_date(app)
    except ValueError:
        raise ValueError("That isn't a date.") from None
    host = str(app.s.d.get("droplet") or "")
    if act == "add":
        app.words.add(key, body.get("text") or "")
    elif act == "remove":
        app.words.remove(key, str(body.get("text") or ""))
    elif act == "refresh":
        app.words.fetch()
    elif act == "send":
        if not app.local_key or not host:
            raise ValueError("Words are sent from a SundayBridge app that is set up for the server (Campuses).")
        app.words.send(relay_setup.Setup.values({"host": host, "domain": "example.org", "name": "words"})[0], key)
    elif act == "manuscript":
        return read_manuscript(app, key)
    elif act != "get":
        raise ValueError("unknown action")
    return {**app.words.view(key), "can_send": bool(app.local_key and host), "can_read": bool(app.local_key)}


def read_manuscript(app, key):
    """Asks for a manuscript with the Mac's own file window and lists what may be worth adding. Adds nothing."""
    if not app.local_key:
        raise ValueError("Manuscripts are read in the SundayBridge app.")
    path = relay_setup.choose_file("Choose the manuscript (Word or text)")
    if path is None:  # Cancel
        return {"found": None}
    text = finder.read_text(path)
    known = " ".join([str(app.s.d.get("prompt") or ""), str(app.s.d.get("prompt_names") or ""), *app.words.words(key)])
    try:
        found = finder.find(text, known)
    except ImportError:
        raise ValueError("The word finder is missing: pip install -r requirements-app.txt") from None
    return {"found": {**found, "file": Path(path).name}, "date": key, "label": words.label(key)}


def sharing_action(app, body):
    """Send to all campuses on the Campuses page: only from a Mac app set up for the server."""
    if not isinstance(body, dict) or body.get("action") not in ("get", "send"):
        raise ValueError("unknown action")
    host = str(app.s.d.get("droplet") or "")
    can_send = bool(app.local_key and host)
    if body["action"] == "send":
        if not can_send:
            raise ValueError("Settings are sent from a SundayBridge app that is set up for the server (Campuses).")
        app.sharing.send(relay_setup.Setup.values({"host": host, "domain": "example.org", "name": "settings"})[0])
    return {"can_send": can_send, "sends": transfer.contents(app) if can_send else [],
            "message": app.sharing.message()}


def versions_action(app, body):
    """Compare settings: this Mac beside a settings version on the server. Saving one needs the server's SSH key."""
    if not isinstance(body, dict):
        raise ValueError("expected an object")
    act, n, v = body.get("action"), int(body.get("n") or 0), app.versions
    host = str(app.s.d.get("droplet") or "") if app.local_key else ""
    if host:
        host = relay_setup.Setup.values({"host": host, "domain": "example.org", "name": "settings"})[0]
    if act == "refresh":
        v.fetch(host)
    elif act == "save":
        if not host:
            raise ValueError("Versions are saved from a SundayBridge app that is set up for the server (Campuses).")
        n = v.save(host, n, body.get("keys"), body.get("note"), __version__)
    elif act == "use":
        v.use(n, body.get("keys"))
    elif act == "undo":
        v.undo()
    elif act != "get":
        raise ValueError("unknown action")
    return {**v.view(n), "can_save": bool(host)}


def transfer_action(app, body):
    """Export and import on the Campuses page. Only from the Mac app: it opens the Mac's file windows."""
    if not app.local_key:
        raise ValueError("Settings are exported and imported in the SundayBridge app.")
    if not isinstance(body, dict):
        raise ValueError("expected an object")
    act = body.get("action")
    if act == "export":
        path = relay_setup.choose_new_file("Save these settings", "SundayBridge settings.json")
        if path is None:
            return {}
        try:
            transfer.write(path, transfer.export(app))
        except OSError as e:
            raise ValueError(f"Couldn't save the file: {e.strerror or e}") from None
        return {"saved": path}
    if act not in ("pick", "undo", "apply"):
        raise ValueError("unknown action")
    if app.engine.thread is not None and app.engine.thread.is_alive() and app.engine.transcribing:
        raise ValueError("Captions are live on this Mac. Import outside a service.")
    if act == "apply":  # what was last picked and shown
        incoming, app.pending_import = app.pending_import, None
        if incoming is None:
            raise ValueError("Choose the settings file again.")
        try:
            transfer.apply(app, incoming)
        except OSError as e:
            raise ValueError(f"The import stopped part way: {e.strerror or e}. Use Undo last import.") from None
        return {"done": True}
    app.pending_import = None
    if act == "undo":
        path = app.s.path.parent / transfer.BACKUP
        if not path.is_file():
            raise ValueError("Nothing has been imported on this Mac yet.")
    else:
        path = relay_setup.choose_file("Choose a SundayBridge settings file")
        if path is None:
            return {}
    try:
        incoming = transfer.read(path, clean, PROFILE_KEYS, sniff_image, MAX_LOGO)
    except OSError as e:
        raise ValueError(f"Couldn't read the file: {e.strerror or e}") from None
    app.pending_import = incoming
    return {"changes": transfer.changes(app, incoming), "from": incoming["from"], "made": incoming["made"]}


def services_action(app, body, window):
    """
    Past services, on the Schedule page. `window`: asked from the Mac app's own window, which saves a file through the
    Mac's file window; a browser gets the text and downloads it itself.
    """
    if not isinstance(body, dict):
        raise ValueError("expected an object")
    act, days = body.get("action"), int(body.get("days") or 0)
    if act in ("captions", "save"):
        ident = str(body.get("id") or "")
        summary, lines, name = app.log.one(ident)
        if act == "captions":
            return {"lines": lines, "vocab": summary.get("vocab")}
        lang = str(body.get("lang") or "both")
        if lang not in ("en", "es", "both"):
            raise ValueError("Choose English, Español or both.")
        text = service_log.as_text(summary, lines, name, lang)
        title = service_log.file_name(summary, name, lang)
        if not window:
            return {"name": title, "text": text}
        path = relay_setup.choose_new_file("Save the captions", title)
        if path is None:
            return {}
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as e:
            raise ValueError(f"Couldn't save the file: {e.strerror or e}") from None
        return {"saved": path}
    if act != "list":
        raise ValueError("unknown action")
    return app.log.view(days)


def pick_logo(app, kind="logo"):
    """The Mac app's logo and submark chooser (see relay_setup.choose_file)."""
    if not app.local_key:
        raise ValueError("Choose the logo in the SundayBridge app.")
    path = relay_setup.choose_file(f"Choose a {kind} image")
    if path is not None:
        with open(path, "rb") as f:
            app.set_logo(f.read(MAX_LOGO + 1), kind)


def sse_loop(h, hub, internal=False):
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream; charset=utf-8")
    h.send_header("Cache-Control", "no-cache")
    h.send_header("X-Accel-Buffering", "no")
    h.send_header("Connection", "keep-alive")
    h.end_headers()
    # a phone says which language it shows, so each can be counted
    spanish = not internal and "lang=es" in h.path.partition("?")[2].split("&")
    q = hub.subscribe(internal, spanish)
    try:
        h.wfile.write(b"retry: 2000\n\n")
        h.wfile.flush()
        while True:
            try:
                ev = q.get(timeout=15)
                data = b"data: " + json.dumps(ev, ensure_ascii=False).encode("utf-8") + b"\n\n"
            except queue.Empty:
                data = b": ping\n\n"
            h.wfile.write(data)
            h.wfile.flush()
    except OSError:
        pass
    finally:
        hub.unsubscribe(q)


def send(h, code, body, ctype="text/html; charset=utf-8", extra=None):
    if isinstance(body, str):
        body = body.encode("utf-8")
    h.send_response(code)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(body)))
    extra = extra or {}
    if "Cache-Control" not in extra:
        h.send_header("Cache-Control", "no-cache")
    for k, v in extra.items():
        h.send_header(k, v)
    h.end_headers()
    h.wfile.write(body)


def send_json(h, code, obj):
    send(h, code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")


def send_logo(h, app, kind="logo"):
    lg = app.logo(kind)
    if not lg:
        return send(h, 404, f"No {kind}", "text/plain")
    data, mime = lg
    # The URL carries a version number, so browsers and a tunnel may cache it.
    # "sandbox" stops any script in an SVG from running if opened directly.
    send(h, 200, data, mime, {"Cache-Control": "public, max-age=86400",
                              "X-Content-Type-Options": "nosniff",
                              "Content-Security-Policy": "sandbox"})


def make_public_handler(app):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            try:
                if path in ("/", "/index.html"):
                    send(self, 200, VIEWER_HTML)
                elif path == "/events":
                    sse_loop(self, app.pub_hub)
                elif path in ("/logo", "/submark"):
                    send_logo(self, app, path[1:])
                elif path == "/healthz":
                    send(self, 200, "ok", "text/plain")
                else:
                    send(self, 404, "Not found", "text/plain")
            except OSError:
                pass

    return H


class PinGuard:
    """
    Slows down guessing the operator PIN from the local network. After a few wrong tries from one
    address, or many from all of them, PIN sign-ins are refused for a while (the right PIN too).
    The Mac app's own window does not use the PIN and is never locked out.
    """
    TRIES, ALL_TRIES, FIRST_WAIT, LONGEST_WAIT, FORGET = 5, 30, 60.0, 900.0, 3600.0

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.seen = {}  # address, or "" for everyone -> [wrong tries, locked until, last wrong try, locks so far]

    def check(self, address, right):
        """True to let this PIN sign-in through."""
        with self.lock:
            now = self.clock()
            self.seen = {k: v for k, v in self.seen.items() if now - v[2] < self.FORGET or now < v[1]}
            if any(now < self.seen.get(k, (0, 0))[1] for k in (address, "")):
                return False
            if right:
                self.seen.pop(address, None)
                return True
            for key, limit in ((address, self.TRIES), ("", self.ALL_TRIES)):
                e = self.seen.setdefault(key, [0, 0.0, now, 0])
                e[0], e[2] = e[0] + 1, now
                if e[0] >= limit:
                    e[0], e[1] = 0, now + min(self.FIRST_WAIT * 2 ** e[3], self.LONGEST_WAIT)
                    e[3] += 1
                    print(f"[operator] too many wrong PINs from {key or 'the network'}; locked for a while",
                          file=sys.stderr)
            return False


def make_operator_handler(app):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _authed(self):
            h = self.headers.get("Authorization", "")
            if h.startswith("Basic "):
                try:
                    _, _, pw = base64.b64decode(h[6:]).decode("utf-8").partition(":")
                except Exception:  # noqa: BLE001
                    return False
                return app.pin_guard.check(self.client_address[0],
                                           hmac.compare_digest(pw.encode(), app.pin.encode()))
            # the Mac app's own window: a cookie set from a one-time address, this computer only
            if app.local_key and self._local():
                try:
                    cookie = SimpleCookie(self.headers.get("Cookie", "")).get("captions_app")
                except CookieError:
                    return False
                return bool(cookie) and hmac.compare_digest(cookie.value.encode(), app.local_key.encode())
            return False

        def _deny(self):
            send(self, 401, "Operator login required", "text/plain",
                 {"WWW-Authenticate": 'Basic realm="Captions operator"'})

        def _local(self):
            return self.client_address[0] in ("127.0.0.1", "::1")

        def _redirect_uri(self):
            return f"http://localhost:{self.server.server_address[1]}/pco/callback"

        def _pco_page(self, text):
            back = ("<a href='/app#planning'>Back to SundayBridge</a>" if app.local_key
                    else "<a href='/'>Back to the operator page</a>")
            send(self, 200, f"<!doctype html><meta charset=utf-8><title>Planning Center</title>"
                            f"<p>{text}</p><p>{back}</p>")

        def do_GET(self):
            # Planning Center sends the browser back here. No PIN: it is accepted only from this
            # computer and only with the one-time state of a sign-in started behind the PIN.
            if self.path.split("?")[0] == "/pco/callback" and self._local():
                query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
                why = app.planning.finish_login(query)
                return self._pco_page(f"Sign-in didn't finish. {why}" if why else
                                      "Connected to Planning Center.")
            # the setup walk-through opens in the Mac's browser, which has no sign-in; it is only text
            if self.path.split("?")[0] == "/relay-guide":
                return send(self, 200, guide.HTML)
            parts = urllib.parse.urlsplit(self.path)
            key = dict(urllib.parse.parse_qsl(parts.query)).get("key", "")
            if (parts.path == "/app" and key and app.local_key and self._local()
                    and hmac.compare_digest(key.encode(), app.local_key.encode())):
                return send(self, 302, "", extra={
                    "Location": "/app",
                    "Set-Cookie": f"captions_app={app.local_key}; HttpOnly; SameSite=Strict; Path=/"})
            if not self._authed():
                return self._deny()
            path = self.path.split("?")[0]
            try:
                if path in ("/", "/index.html"):
                    send(self, 200, OPERATOR_HTML)
                elif path == "/app":
                    send(self, 200, app_page.APP_HTML)
                elif path == "/phone":  # the phone page, for the app to show what phones see
                    send(self, 200, VIEWER_HTML)
                elif path == "/phone-events":  # the same feed; not counted as a phone watching
                    sse_loop(self, app.pub_hub, internal=True)
                elif path == "/events":
                    sse_loop(self, app.op_hub)
                elif path == "/api/state":
                    send_json(self, 200, app.state())
                elif path == "/pco/login":
                    if not self._local():
                        return self._pco_page("Connect from the Mac that runs the captions: open "
                                              "the operator page there as http://localhost.")
                    try:
                        url = app.planning.login_url(self._redirect_uri())
                    except ValueError as e:
                        return self._pco_page(str(e))
                    send(self, 302, "", extra={"Location": url})
                elif path == "/api/pco":
                    send_json(self, 200, app.planning.status())
                elif path == "/api/campus":
                    send_json(self, 200, app.campus.status())
                elif path in ("/api/pco/tree", "/api/pco/plans"):
                    query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
                    try:
                        send_json(self, 200, app.planning.tree() if path.endswith("tree")
                                  else {"plans": app.planning.plans(query.get("type", ""))})
                    except (ValueError, KeyError, RuntimeError, ConnectionError,
                            planning.pco.NotSignedIn) as e:
                        send_json(self, 400, {"error": str(e)})
                elif path in ("/logo", "/submark"):
                    send_logo(self, app, path[1:])
                else:
                    send(self, 404, "Not found", "text/plain")
            except OSError:
                pass

        def do_POST(self):
            if not self._authed():
                return self._deny()
            # A custom header cannot be sent by another website without our
            # permission, which blocks cross-site request forgery.
            if self.headers.get("X-Requested-With") != "operator":
                return send_json(self, 403, {"error": "missing X-Requested-With"})
            path = self.path.split("?")[0]
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_LOGO + 1024:
                    return send_json(self, 413, {"error": "That file is too large (limit 2 MB)."})
                raw = self.rfile.read(n) if n else b""
                eng = app.engine
                if path in ("/api/logo", "/api/submark"):  # raw image bytes, not JSON
                    app.set_logo(raw, path[5:])
                    return send_json(self, 200, app.state())
                body = json.loads(raw or b"{}")
                if path == "/api/settings":
                    if not isinstance(body, dict):
                        raise ValueError("expected an object")
                    eng.after_settings(app.s.update(body))
                elif path == "/api/profile":
                    if not isinstance(body, dict):
                        raise ValueError("expected an object")
                    eng.after_settings(app.s.profile_action(body.get("action"), body.get("name")))
                elif path == "/api/pco":
                    if not isinstance(body, dict):
                        raise ValueError("expected an object")
                    app.planning.action(body)
                    return send_json(self, 200, app.planning.status())
                elif path == "/api/start":
                    app.scheduler.operator("start")
                    eng.start(True)
                elif path == "/api/monitor":
                    app.scheduler.operator("monitor")
                    eng.start(False)
                elif path == "/api/stop":
                    app.scheduler.operator("stop")
                    eng.stop()
                elif path == "/api/restart":
                    eng.restart()
                elif path == "/api/quit":
                    if not app.on_quit:
                        raise ValueError("Only the SundayBridge app can be closed from here.")
                    app.on_quit()
                elif path == "/api/login":
                    if not app.login:
                        raise ValueError("Start at login is part of the SundayBridge app.")
                    app.login[1](bool(isinstance(body, dict) and body.get("on")))
                elif path == "/api/campus":
                    return send_json(self, 200, campus_action(app, body))
                elif path == "/api/transfer":
                    return send_json(self, 200, transfer_action(app, body))
                elif path == "/api/share":
                    return send_json(self, 200, sharing_action(app, body))
                elif path == "/api/versions":
                    return send_json(self, 200, versions_action(app, body))
                elif path == "/api/services":
                    window = not self.headers.get("Authorization")  # signed in with the app's own cookie
                    return send_json(self, 200, services_action(app, body, window))
                elif path == "/api/words":
                    return send_json(self, 200, words_action(app, body))
                elif path == "/api/update-check":
                    return send_json(self, 200, app.updater.check() if paths.PACKAGED else updates.check())
                elif path == "/api/update-install":
                    if not app.local_key:
                        raise ValueError("Updates are installed from the SundayBridge app.")
                    app.updater.install()
                elif path == "/api/clear":
                    app.pub_hub.publish({"type": "clear"})
                elif path in ("/api/logo/pick", "/api/submark/pick"):
                    pick_logo(app, path.split("/")[2])
                elif path in ("/api/logo/delete", "/api/submark/delete"):
                    app.clear_logo(path.split("/")[2])
                else:
                    return send(self, 404, "Not found", "text/plain")
                send_json(self, 200, app.state())
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                send_json(self, 400, {"error": str(e)})
            except OSError:
                pass

    return H


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
VIEWER_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#08060d" id="theme">
<meta name="color-scheme" content="dark">
<title>Live Captions</title>
<link rel="icon" href="data:," id="fav">
<style>
:root{color-scheme:dark;--slot:75vh;--bg:#08060d;--fg:#f5f1fc;--dim:#a79fc0;--line:rgba(255,255,255,.09);--chip:rgba(255,255,255,.07);--ok:#4ade80;--warn:#ffb020;--fs:24px;--accent:#ff9a1f;--on-accent:#1a0f00;--violet:#7c3aed;--fill:linear-gradient(100deg,#6c27d9,#a8438f,#b4562c);--on-fill:#fff}
html.solid{--fill:var(--accent);--on-fill:var(--on-accent)}
*{box-sizing:border-box}
html,body{margin:0}
html{overflow-anchor:none}   /* only our own code moves the page */
body{min-height:100vh;color:var(--fg);font-family:ui-sans-serif,-apple-system,BlinkMacSystemFont,"SF Pro Display","Segoe UI",Roboto,Helvetica,Arial,sans-serif;-webkit-text-size-adjust:100%;-webkit-font-smoothing:antialiased;
  background:radial-gradient(90% 55% at 100% 0%,rgba(109,40,217,.34),transparent 62%),radial-gradient(70% 50% at 0% 100%,rgba(124,58,237,.26),transparent 60%),var(--bg);background-attachment:fixed}
header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:8px;padding:10px 12px;background:rgba(8,6,13,.72);-webkit-backdrop-filter:blur(16px);backdrop-filter:blur(16px);border-bottom:1px solid var(--line)}
header::after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:2px;background:linear-gradient(90deg,var(--violet),var(--accent) 70%,transparent)}
#logo{display:none;width:auto;max-width:55vw;object-fit:contain;flex:0 1 auto;min-width:0}
#logo.mark{flex:none;max-width:30vw}   /* the submark keeps its size; the title shortens instead */
#logo.plate{box-sizing:content-box;background:#fff;padding:3px 8px;border-radius:8px}
#title{font-weight:700;font-size:17px;letter-spacing:.01em;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sp{flex:1}
@media (max-width:430px){header{gap:6px}header button{padding:6px 10px}}   /* room for the title beside the buttons */
.dot{width:10px;height:10px;border-radius:50%;background:var(--warn);flex:none;box-shadow:0 0 10px currentColor;color:var(--warn)}
.dot.on{background:var(--ok);color:var(--ok)}
button{font:inherit;color:var(--fg);background:var(--chip);border:1px solid var(--line);border-radius:999px;padding:6px 14px;min-width:44px;min-height:38px;cursor:pointer;transition:background .15s,border-color .15s}
button:hover,button:focus-visible{border-color:var(--accent);outline:none}
.dd{position:relative;flex:none}
.dd #lMenu{position:absolute;top:calc(100% + 6px);left:0;min-width:100%;display:flex;flex-direction:column;gap:2px;padding:4px;background:#17121f;border:1px solid var(--line);border-radius:14px;box-shadow:0 8px 24px rgba(0,0,0,.5)}
.dd #lMenu[hidden]{display:none}
.dd #lMenu button{border:0;border-radius:10px;background:transparent;text-align:left;white-space:nowrap}
.dd #lMenu button.on{background:var(--fill);color:var(--on-fill);font-weight:600}
main{padding:20px 20px calc(100vh - var(--slot));max-width:44rem;margin:0 auto}
#banner{display:none;margin:0 0 18px;padding:12px 16px;border-radius:14px;background:rgba(255,154,31,.10);border:1px solid rgba(255,154,31,.28);border-left:4px solid var(--accent);font-size:17px}
#idle{color:var(--dim);font-size:18px;text-align:center;margin-top:18vh}
#log p,#partial{font-size:var(--fs);line-height:1.5;font-weight:500;letter-spacing:-.005em;text-wrap:pretty}
#log p{margin:0 0 .8em}
#log p.wait{color:var(--dim)}
/* every line is a row; the newest confirmed row is "current" and sits at the fixed slot */
.ln{display:block}
.ln.e{animation:up .6s cubic-bezier(.2,.8,.2,1) both}   /* a new row rises in as one block */
@keyframes up{from{opacity:0;color:#c4b5fd}}   /* the movement is the page slide (toSlot) */
#partial{color:#c4b5fd;opacity:.85;min-height:1.5em}
#bar{position:absolute;left:6px;top:0;width:3px;height:0;border-radius:3px;opacity:0;pointer-events:none;z-index:1;
  background:linear-gradient(180deg,var(--accent),var(--violet));box-shadow:0 0 12px rgba(255,154,31,.45);
  transition:top .35s cubic-bezier(.2,.8,.2,1),height .35s cubic-bezier(.2,.8,.2,1),opacity .3s}
#music{display:none;text-align:center;color:var(--dim);font-size:calc(var(--fs)*.85);padding:.5em 0;letter-spacing:.02em}
@media (prefers-reduced-motion:reduce){.ln.e{animation:none}}
html.plain body{background:var(--bg)}
/* shown inside the operator's window, beside the other language (?embed=en or es) */
html.embed{--slot:88vh;scrollbar-width:none}
/* on a phone, on the website for every campus: a long row takes two lines there */
@media(max-width:480px) and (max-height:260px){html.embed{--slot:76vh}}
html.embed::-webkit-scrollbar{display:none}
html.embed body{background:transparent;min-height:0}
html.embed header,html.embed #banner{display:none}
html.embed main{max-width:none;padding:4px 6px calc(100vh - var(--slot)) 16px}
html.embed #idle{font-size:13px;margin-top:20vh}
#jump{display:none;position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:var(--fill);color:var(--on-fill);border-color:transparent;font-weight:600;box-shadow:0 6px 24px rgba(124,58,237,.35),0 2px 12px rgba(0,0,0,.5)}
/* a color of your own, in place of the gradient */
html.solid header::after{background:linear-gradient(90deg,var(--accent) 70%,transparent)}
html.solid #bar{background:var(--accent);box-shadow:0 0 12px var(--accent)}
html.solid #banner{background:rgba(255,255,255,.06);border-color:var(--line);border-left-color:var(--accent)}
html.solid #jump{box-shadow:0 2px 12px rgba(0,0,0,.5)}
</style>
</head>
<body>
<header>
  <img id="logo" alt="">
  <div id="title">Live Captions</div>
  <span class="sp"></span>
  <div id="lang" class="dd" style="display:none"><button id="lCur" aria-haspopup="listbox" aria-expanded="false"><span id="lName">English</span> &#9662;</button><div id="lMenu" role="listbox" hidden><button role="option" data-l="en">English</button><button role="option" data-l="es">Espa&ntilde;ol</button></div></div>
  <span id="dot" class="dot" title="Connection"></span>
  <button id="smaller" aria-label="Smaller text">A&minus;</button>
  <button id="bigger" aria-label="Larger text">A+</button>
</header>
<main>
  <div id="banner"></div>
  <div id="idle">Captions will appear here when the service begins.</div>
  <div id="spacer"></div>
  <div id="log"></div>
  <div id="partial"></div>
  <div id="music"></div>
</main>
<div id="bar"></div>
<button id="jump">Jump to live &darr;</button>
<script>
(function(){
  var $=function(id){return document.getElementById(id)};
  var log=$('log'),part=$('partial'),idle=$('idle'),banner=$('banner'),jump=$('jump'),
      music=$('music'),bar=$('bar'),spacer=$('spacer'),logoEl=$('logo'),fav=$('fav'),root=document.documentElement;
  var lastSeq=0,boot=null,stick=true,live=false,size=24,curBatch=0,batchNo=0;
  var provs={},lastFinalId=0,guessId=0;   // lines being spoken: id -> {p,prev,conf,cw}
  var showGuess=true,showDots=true,breaks='natural',carry=null;   // carry: words already white that belong to the next line
  var dotsFor=0,SPANISH_WAIT=3500;     // the line the Spanish "\u2026" stands for; how long before English is shown instead
  var lang='en',canTr=false,rows={},shortLang=false;
  // inside the operator's window: one language, small text, and nothing is remembered
  var embed=((window.location&&location.search||'').match(/[?&]embed=(en|es)\b/)||[])[1]||'';
  if(embed)root.classList.add('embed');
  try{lang=embed||(localStorage.getItem('lang')==='es'?'es':'en')}catch(e){}
  var reduce=!!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches);
  try{size=embed?15:(parseInt(localStorage.getItem('fs'),10)||24)}catch(e){}

  // ---- scrolling: place the page once, then slide the text into place -----------
  // Scrolling a little on every frame stuttered on phones: some lines jumped or overshot.
  var lastSetY=-1,slides=[],SLIDE_MS=550,mainEl=document.querySelector('main');
  var SLOT=embed?0.88:0.75;            // the newest row sits this far down the screen, always
  var small=embed&&window.matchMedia?matchMedia('(max-width:480px) and (max-height:260px)'):null;
  function slotPx(){return window.innerHeight*(small&&small.matches?0.76:SLOT)}
  // Layout position in the page, ignoring the rise animation, so scrolling and the bar never chase a moving row.
  function docTop(el){var y=0;for(;el;el=el.offsetParent)y+=el.offsetTop;return y}
  // The white rows at the anchor: every row of the line that the newest row belongs to. This is what the bar marks.
  function curRows(){
    var k=curBatch?log.querySelector('.ln[data-b="'+curBatch+'"]'):null,p=k&&k.parentNode,out=[];
    if(p&&p.style.display!=='none')Array.prototype.forEach.call(p.children,function(d){if(d.offsetParent)out.push(d)});
    if(out.length)return out;
    for(var e=log.lastElementChild;e;e=e.previousElementSibling){
      if(e.style.display!=='none'&&e.children.length)return Array.prototype.slice.call(e.children);
    }
    return [];
  }
  function curRow(){var r=curRows();return r.length?r[r.length-1]:null}
  function layoutSlot(){        // blank space above the first line so even it can sit at the slot
    var base=docTop(log)-spacer.offsetHeight;
    spacer.style.height=Math.max(0,slotPx()-base)+'px';
  }
  function targetY(){
    var c=curRow();
    return c?Math.max(0,docTop(c)-slotPx()):0;
  }
  function nearTarget(){return Math.abs(targetY()-window.scrollY)<=90}
  function snap(){lastSetY=targetY();window.scrollTo(0,lastSetY)}
  function slideOffset(){            // how far the text still is from its place, if a slide is running
    var m=getComputedStyle(mainEl).transform;
    return m&&m!=='none'?parseFloat(m.slice(m.indexOf('(')+1).split(',')[5])||0:0;
  }
  function toSlot(smooth){
    if(reduce||!smooth||!mainEl.animate){snap();return}
    var y=targetY();
    if(Math.abs(y-window.scrollY)<=0.5)return;           // already there: leave a running slide alone
    var from=window.scrollY,left=slideOffset();
    slides.forEach(function(a){a.cancel()});slides=[];
    snap();
    var d=window.scrollY-from+left;
    if(!d||Math.abs(d)>window.innerHeight)return;         // too far to slide: just be there
    slides=[mainEl,bar].map(function(el){
      return el.animate([{transform:'translateY('+d+'px)'},{transform:'translateY(0)'}],
                        {duration:SLIDE_MS,easing:'cubic-bezier(.25,.6,.3,1)'});
    });
  }
  function syncFree(){
    document.body.classList.toggle('free',!stick);
    bar.style.opacity=curRow()?1:0;
  }
  window.addEventListener('resize',function(){layoutSlot();markFocus();if(stick)toSlot(false)});
  // inside the operator's window the column is hidden while another tab shows, and loses its place
  if(embed)setInterval(function(){
    if(!stick||touching||!window.innerHeight||Math.abs(targetY()-window.scrollY)<=2)return;
    layoutSlot();markFocus();toSlot(false);
  },500);

  function setSize(n){
    size=Math.max(14,Math.min(64,n));
    root.style.setProperty('--fs',size+'px');
    if(!embed)try{localStorage.setItem('fs',size)}catch(e){}
    markFocus();
    if(stick)toSlot(true);
  }
  setSize(size);
  if(embed)window.addEventListener('keydown',function(e){   // M still works after a click in here
    if((e.key==='m'||e.key==='M')&&!e.metaKey&&!e.ctrlKey)try{parent.document.getElementById('liveOn').click()}catch(x){}
  });
  $('smaller').onclick=function(){setSize(size-2)};
  $('bigger').onclick=function(){setSize(size+2)};

  // Only the reader's own scrolling pauses auto-follow; our glide must not.
  var touching=false,touchTimer=null;
  ['wheel','touchstart','touchmove','keydown','mousedown'].forEach(function(n){
    window.addEventListener(n,function(e){
      if(e.target&&e.target.closest&&e.target.closest('button'))return;
      touching=true;clearTimeout(touchTimer);
      touchTimer=setTimeout(function(){touching=false},900);
    },{passive:true});
  });
  window.addEventListener('scroll',function(){
    var ours=Math.abs(window.scrollY-lastSetY)<=2;
    if(nearTarget())stick=true;else if(touching&&!ours)stick=false;
    jump.style.display=stick?'none':'block';syncFree();
  });
  jump.onclick=function(){
    touching=false;clearTimeout(touchTimer);
    stick=true;toSlot(true);jump.style.display='none';syncFree();
  };

  // ---- branding ---------------------------------------------------------------
  function onColor(hex){
    var r=parseInt(hex.substr(1,2),16),g=parseInt(hex.substr(3,2),16),b=parseInt(hex.substr(5,2),16);
    return (0.299*r+0.587*g+0.114*b)>160?'#111111':'#ffffff';
  }
  function brand(ev){
    // "submark": the submark, the title and EN/ES. Otherwise: the full logo and the language\u2019s name.
    var small=ev.header==='submark',pic=small?ev.submark:ev.logo;
    shortLang=small;langBtn();
    var t=ev.title||'';
    $('title').textContent=t;
    document.title=t||'Live Captions';
    var icon=ev.submark||ev.logo||'data:,';
    if(fav.getAttribute('href')!==icon)fav.href=icon;
    if(pic){
      if(logoEl.getAttribute('src')!==pic)logoEl.src=pic;
      logoEl.alt=t;logoEl.style.display='block';
      logoEl.style.height=(ev.logo_size||36)+'px';
      logoEl.className=(small?'mark':'')+(ev.logo_plate?' plate':'');
    }else{
      logoEl.style.display='none';logoEl.removeAttribute('src');
    }
    $('title').style.display=(pic&&!small)?'none':'';   // with no picture the title stands in
    var own=ev.accent_style==='custom'&&/^#[0-9a-f]{6}$/i.test(ev.accent||''),accent=own?ev.accent:'#ff9a1f';
    root.classList.toggle('solid',own);
    root.classList.toggle('plain',ev.background==='plain');
    root.style.setProperty('--accent',accent);
    root.style.setProperty('--on-accent',own?onColor(accent):'#1a0f00');
  }

  // ---- Spanish ------------------------------------------------------------------
  function row(seq){return rows[seq]||(rows[seq]={})}
  function paint(r){
    if(!r.p)return;
    var es=canTr&&lang==='es';
    // Nothing is shown until the Spanish is here: English first and then a swap looked like a refresh.
    var waiting=es&&!r.es&&!r.late;
    // (a line that continues the one above is folded into it)
    r.p.style.display=(es&&(r.hide||waiting||(r.cont&&!r.late)))?'none':'';
    if(waiting){r.animFrom=null;return}
    var txt=(es&&r.es)?r.es:r.en,key=((es&&r.es)?'es|'+breaks+'|'+(breaks==='rows'?enWords:'')+'|':'en|'+enWords+'|')+txt;
    if(r.key!==key){                    // rows already showing this text are left exactly as they are
      r.key=key;
      var words=(txt||'').split(/\s+/).filter(Boolean);
      var like=(es&&r.es&&breaks==='rows')?matchRows(words,rowsOf((r.en||'').split(/\s+/).filter(Boolean),true)):(es&&r.es)?rowsOf(words,true,true):null;
      renderRows(r.p,words,r.animFrom==null?1e9:r.animFrom,like);
    }
    r.animFrom=null;
    r.p.className=(es&&!r.es)?'wait':'';  // English, dimmed: the Spanish did not come
  }
  // Short rows (about 8 words), cut left to right so a finished row never changes while the line grows.
  var MAXW=8,enWords=MAXW,early=false,MINW=3,GUESSW=10,JOIN=/^(and|but|so|that|who|which|because|when|where|then|or|if|while)$/;
  function wnorm(w){return w.toLowerCase().replace(/[^a-z0-9\u00c0-\u024f']/g,'')}
  function rowMax(es){return es?MAXW:enWords}                   // "English row length"
  function rowBreak(es){return rowMax(es)<7?3:4}                // a comma or an "and" can end a row this long
  function rowsOf(words,done,es){
    var rows=[],cur=[],max=rowMax(es),brk=rowBreak(es);
    for(var i=0;i<words.length;i++){
      var w=words[i];
      if(cur.length>=brk&&JOIN.test(wnorm(w))){rows.push(cur);cur=[]}      // break before and/but/so/that...
      cur.push(w);
      if(cur.length>=max||(/[.?!\u2026]$/.test(w)&&cur.length>=MINW)||(/[,;:\u2014]$/.test(w)&&cur.length>=brk)){rows.push(cur);cur=[]}
    }
    if(cur.length)rows.push(cur);
    var n=rows.length;
    if(done&&n>1&&rows[n-1].length<MINW&&rows[n-2].length+rows[n-1].length<=max+(max<8?1:3)){rows[n-2]=rows[n-2].concat(rows.pop())}
    return rows;
  }
  // Spanish in as many rows as the English has, each taking about the same share of the sentence,
  // and ending at a comma or full stop where one is close.
  function matchRows(words,english){
    var n=Math.min(english.length,words.length);
    if(n<2)return words.length?[words]:[];
    var lens=english.slice(0,n).map(function(r){return r.join(' ').length});
    var total=lens.reduce(function(a,b){return a+b},0);
    var at=[],run=0;words.forEach(function(w){run+=w.length+1;at.push(run)});
    var out=[],start=0,acc=0;
    for(var k=0;k<n-1;k++){
      acc+=lens[k];
      var want=acc/total*run,best=start,score=1e9;
      for(var i=start;i<=words.length-(n-k);i++){
        var s=Math.abs(at[i]-want)-(/[,.;:?!\u2026\u2014]$/.test(words[i])?6:0);
        if(s<score){score=s;best=i}
      }
      out.push(words.slice(start,best+1));start=best+1;
    }
    out.push(words.slice(start));
    return out;
  }
  // A batch is a set of rows that rise in together. The newest batch is what the bar marks.
  function stamp(d,b,quiet){
    if(quiet)return;
    d.dataset.b=b;
    if(!reduce)d.className='ln e';
  }
  // No later line is showing: this is the newest one, even if a line still waiting for Spanish follows it.
  function newest(p){
    for(var e=p.nextElementSibling;e;e=e.nextElementSibling)if(e.children.length&&e.style.display!=='none')return false;
    return true;
  }
  // Rebuild a whole line (Spanish, or a language switch). Rows from animFrom on rise in together.
  function renderRows(p,words,animFrom,given){
    var rs=given||rowsOf(words,true),b=0;
    rs.forEach(function(r,i){
      var t=r.join(' '),old=p.children[i];
      if(old&&old.textContent===t)return;
      var d=document.createElement('div');d.className='ln';d.textContent=t;
      if(i>=animFrom&&newest(p)){if(!b)b=++batchNo;stamp(d,b,false)}
      if(old)p.replaceChild(d,old);else p.appendChild(d);
    });
    while(p.children.length>rs.length)p.removeChild(p.lastChild);
    if(b)curBatch=b;
  }
  // Add rows after the ones already showing. They never touch what is there. They rise in as one batch,
  // unless this is not the newest line, which just gets its rows quietly.
  function commitRows(p,words,done){
    var rs=rowsOf(words,done),quiet=!!p.nextElementSibling,b=quiet?0:++batchNo;
    rs.forEach(function(r){
      var d=document.createElement('div');d.className='ln';d.textContent=r.join(' ');
      stamp(d,b,quiet);p.appendChild(d);
    });
    if(b)curBatch=b;
  }
  // rows that can no longer grow: every row except a last one that is still open
  function doneRows(words){
    var rs=rowsOf(words,false),n=rs.length;
    if(n){
      var l=rs[n-1],w=l[l.length-1];
      if(!(l.length>=rowMax()||(/[.?!\u2026]$/.test(w)&&l.length>=MINW)||(/[,;:\u2014]$/.test(w)&&l.length>=rowBreak())))rs.pop();
    }
    return rs;
  }
  function setGuess(words){
    part.textContent='';
    if(!showGuess||!words.length)return;
    rowsOf(words,false).forEach(function(r){var d=document.createElement('div');d.className='ln';d.textContent=r.join(' ');part.appendChild(d)});
  }
  // Words that two previews in a row agree on, in order: the only words we call confirmed.
  function agreed(a,b){var k=0;while(k<a.length&&k<b.length&&wnorm(a[k])===wnorm(b[k]))k++;return k}
  // A preview can run past the point where the line is then cut. Those words are already white at the end of
  // this line, and the next line starts with them: remember them so they are not written a second time.
  function overflow(cw,fw){
    var k=Math.min(3,fw.length);
    if(k<2)return [];
    var tail=fw.slice(-k).map(wnorm);
    for(var j=cw.length-1;j>=k;j--){
      if(agreed(cw.slice(j-k,j),tail)===k)return cw.slice(j);
    }
    return [];
  }
  function unshown(id,words){
    if(!carry||id!==carry.id)return words;
    var k=agreed(carry.words,words);
    if(k<carry.words.length&&words.length>k){                  // the end of the line before was misheard
      setWords(carry.p,carry.line.concat(carry.words),carry.line.concat(carry.words.slice(0,k)),true);
      carry.words=carry.words.slice(0,k);
      return words.slice(k);
    }
    return (k>=2||k===carry.words.length)?words.slice(k):words;
  }
  // Rows shown from previews can turn out wrong, so they are corrected in place: the finished line always wins.
  // While the wording holds, each row keeps its words; if it changed, the line is laid out again.
  var HOLD=2;                                                  // the last words of a preview are the likeliest to change
  function setWords(p,had,words,done){
    if(p.children.length&&words.length>=had.length&&agreed(had,words)===had.length){
      var at=0;
      Array.prototype.forEach.call(p.children,function(d){
        var n=d.textContent.split(' ').length,t=words.slice(at,at+n).join(' ');
        if(d.textContent!==t)d.textContent=t;                  // a capital or a comma
        at+=n;
      });
      if(words.length>at)commitRows(p,words.slice(at),done);
    }else renderRows(p,words,p.children.length,rowsOf(words,done));
  }
  function getProv(id){return provs[id]||(provs[id]={id:id,p:null,prev:null,conf:0,cw:[]})}
  function dropProv(id){var q=provs[id];if(q&&q.p&&q.p.parentNode)q.p.parentNode.removeChild(q.p);delete provs[id]}
  function dropAllProv(){Object.keys(provs).forEach(dropProv)}
  // The white rows at the anchor carry the bar. The bar sits in the page, so it moves with the text and
  // always covers exactly those rows, however many there are.
  function markFocus(){
    var keep=curRows();
    Array.prototype.forEach.call(log.querySelectorAll('.ln.cur'),function(o){if(keep.indexOf(o)<0)o.classList.remove('cur')});
    keep.forEach(function(o){if(!o.classList.contains('cur'))o.classList.add('cur')});
    layoutSlot();
    if(keep.length){
      var t=docTop(keep[0]),h=docTop(keep[keep.length-1])+keep[keep.length-1].offsetHeight-t;
      if(bar.style.top!==t+'px')bar.style.top=t+'px';
      if(bar.style.height!==h+'px')bar.style.height=h+'px';
    }else bar.style.height='0';
    syncFree();
  }
  function paintAll(){Object.keys(rows).forEach(function(k){paint(rows[k])});markFocus();if(stick)toSlot(false)}
  function langBtn(){
    var b=$('lang');
    b.style.display=canTr?'':'none';
    $('lName').textContent=shortLang?lang.toUpperCase():lang==='es'?'Espa\u00f1ol':'English';
    Array.prototype.forEach.call($('lMenu').children,function(o){o.className=o.getAttribute('data-l')===lang?'on':''});
    root.lang=(canTr&&lang==='es')?'es':'en';
  }
  function lMenu(open){$('lMenu').hidden=!open;$('lCur').setAttribute('aria-expanded',open?'true':'false')}
  $('lCur').onclick=function(e){e.stopPropagation();lMenu($('lMenu').hidden)};
  document.addEventListener('click',function(){lMenu(false)});
  $('lMenu').onclick=function(e){
    var t=e.target&&e.target.getAttribute&&e.target.getAttribute('data-l');
    lMenu(false);
    if(!t||t===lang)return;
    lang=t;
    try{localStorage.setItem('lang',lang)}catch(e){}
    part.textContent='';dropAllProv();langBtn();paintAll();
    if(!embed&&feed&&feed.close){feed.close();connect()}   // reconnect so this phone is counted under its language
  };

  // Only the last 400 lines are kept. Taking one off the top moves everything below it up, so the page
  // and the bar move with it, at once: otherwise each new line hopped and slid the wrong way.
  function trim(){
    while(log.children.length>400){
      var tall=log.offsetHeight,y=window.scrollY;
      delete rows[log.firstChild.dataset.seq];log.removeChild(log.firstChild);
      var by=log.offsetHeight-tall;
      if(!by)continue;                                     // it was a hidden line
      window.scrollTo(0,y+by);lastSetY=window.scrollY;   // not scrollBy: a page at its end has already moved
      bar.style.transition='none';
      bar.style.top=((parseFloat(bar.style.top)||0)+by)+'px';
      bar.offsetHeight;                                    // apply it before transitions are back on
      bar.style.transition='';
    }
  }
  function refreshIdle(){idle.style.display=(log.children.length||live)?'none':'block'}
  function handle(ev){
    if(ev.type==='status'){
      if(ev.boot&&ev.boot!==boot){boot=ev.boot;lastSeq=0;rows={};carry=null}
      showGuess=ev.show_guess!==false;
      showDots=ev.show_guess_es!==false;
      if(!((ev.translate&&lang==='es')?showDots:showGuess))part.textContent='';
      live=!!ev.live;
      canTr=!!ev.translate;breaks=ev.spanish_breaks||'natural';enWords=ev.row_words||(ev.short_rows?5:MAXW);early=!!ev.early_rows;langBtn();paintAll();
      brand(ev);
      music.textContent=(ev.pause_label||'').trim();
      music.style.display=ev.paused&&music.textContent?'block':'none';
      if(ev.paused)part.textContent='';
      banner.textContent=ev.banner||'';banner.style.display=ev.banner?'block':'none';
      refreshIdle();
    }else if(ev.type==='partial'){
      if(canTr&&lang==='es'){dotsFor=0;part.textContent=ev.text&&showDots?'\u2026':'';return}
      if(ev.id!=null&&ev.id<=lastFinalId)return;               // a late preview of a line already posted
      var words=unshown(ev.id,(ev.text||'').split(/\s+/).filter(Boolean));
      if(!words.length)return;
      if(ev.id!=null&&ev.id<guessId)return;
      guessId=ev.id||0;
      var pv=getProv(ev.id),k=pv.prev?agreed(pv.prev,words):0;pv.prev=words;
      if(early){
        var er=doneRows(words.slice(0,Math.max(k,words.length-HOLD))),en=0;
        er.forEach(function(r){en+=r.length});
        if(en&&(en>=pv.cw.length||agreed(pv.cw,words)<en)){     // a shorter preview only takes away words it corrects
          if(!pv.p){pv.p=document.createElement('p');log.appendChild(pv.p);refreshIdle()}
          setWords(pv.p,pv.cw,words.slice(0,en),false);
          pv.cw=words.slice(0,en);
        }
      }else if(k>pv.conf){                                      // only grow; a correction waits for the final
        pv.conf=k;
        var dr=doneRows(words.slice(0,k)),n=0;
        dr.forEach(function(r){n+=r.length});
        // a row turns white only once it is complete, and only if the white rows before it are still what was said
        if(n>pv.cw.length&&agreed(pv.cw,words)===pv.cw.length){
          if(!pv.p){pv.p=document.createElement('p');log.appendChild(pv.p);refreshIdle()}
          commitRows(pv.p,words.slice(pv.cw.length,n),false);
          pv.cw=words.slice(0,n);
        }
      }
      setGuess(words.slice(pv.cw.length,pv.cw.length+GUESSW));          // the rest is still a guess: purple, no bar
    }else if(ev.type==='translation'){
      (ev.keys||[ev.seq]).forEach(function(k,i){
        // text already on screen is replaced where it is; only rows that were not there rise in
        var tr=row(k);tr.done=true;tr.hide=i>0;tr.es=i>0?'':ev.text;
        if(tr.es)tr.animFrom=tr.p?tr.p.children.length:0;
        paint(tr);
        if(k===dotsFor){dotsFor=0;part.textContent=''}
      });
    }else if(ev.type==='final'&&ev.rejoin&&ev.seq<=lastSeq){       // the last words of a line that was cut: it is put right in place
      if(ev.id!=null){lastFinalId=Math.max(lastFinalId,ev.id);dropProv(ev.id)}
      carry=null;
      var was=rows[ev.seq];
      if(!canTr||lang!=='es')part.textContent='';
      if(was&&was.p&&was.en!==ev.text){
        was.en=ev.text;
        if(!(canTr&&lang==='es')){
          var shown=Array.prototype.map.call(was.p.children,function(d){return d.textContent}).join(' ').split(/\s+/).filter(Boolean);
          setWords(was.p,shown,ev.text.split(/\s+/).filter(Boolean),true);
          was.key='en|'+enWords+'|'+ev.text;
        }
        paint(was);
      }
    }else if(ev.type==='final'){
      var es=canTr&&lang==='es';
      dotsFor=es&&ev.text&&showDots&&ev.seq>lastSeq?ev.seq:0;
      part.textContent=dotsFor?'\u2026':'';        // Spanish: the dots stay until its words are here
      var pv2=null;
      if(ev.id!=null){
        lastFinalId=Math.max(lastFinalId,ev.id);
        pv2=provs[ev.id]||null;
        Object.keys(provs).forEach(function(i){if(+i!==ev.id&&+i<ev.id)dropProv(i)});   // earlier previews that never posted
      }
      if(ev.text&&ev.seq>lastSeq){
        lastSeq=ev.seq;
        var p=(pv2&&pv2.p)||document.createElement('p');
        if(!(pv2&&pv2.p))log.appendChild(p);
        var r=row(ev.seq);r.p=p;r.animFrom=0;r.en=ev.text;r.cont=!!ev.cont;p.dataset.seq=ev.seq;
        var all=(ev.text||'').split(/\s+/).filter(Boolean),fw=unshown(ev.id,all),over=[];
        if(((pv2&&pv2.p)||fw.length<all.length)&&!(canTr&&lang==='es')){   // rows already white stay; only the rest is added
          var cw=pv2?pv2.cw:[];
          over=overflow(cw,fw);
          setWords(p,cw,fw.concat(over),true);
          r.key='en|'+enWords+'|'+ev.text;
        }
        carry=over.length?{id:ev.id+1,words:over,p:p,line:fw}:null;
        if(pv2)delete provs[ev.id];
        paint(r);
        if(canTr&&!r.done)setTimeout(function(){    // Spanish never came: show the English
          if(r.done)return;
          r.late=true;r.animFrom=0;paint(r);
          if(dotsFor===ev.seq){dotsFor=0;part.textContent=''}
          markFocus();if(stick)toSlot(true);
        },SPANISH_WAIT);
        trim();
        refreshIdle();
      }else if(pv2)dropProv(ev.id);                            // nothing left to say: the preview goes
    }else if(ev.type==='clear'){
      log.textContent='';part.textContent='';rows={};provs={};carry=null;refreshIdle();
    }
    markFocus();
    if(stick)toSlot(true);
  }
  var feed=null;
  function connect(){
    var es=feed=new EventSource(embed?'phone-events':'events'+(lang==='es'?'?lang=es':''));
    es.onopen=function(){$('dot').className='dot on'};
    es.onerror=function(){$('dot').className='dot'};
    es.onmessage=function(m){try{handle(JSON.parse(m.data))}catch(e){}};
  }
  connect();
})();
</script>
</body>
</html>
"""

OPERATOR_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Captions Operator</title>
<style>
:root{color-scheme:dark;--bg:#08060d;--card:#141019;--fg:#f5f1fc;--dim:#a79fc0;--line:#2a2338;--acc:#ff9a1f;--on-acc:#1a0f00;--ok:#4ade80;--bad:#ff6b6b;--warn:#ffb020}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:70rem;margin:0 auto;padding:14px}
h1{font-size:18px;margin:0}
h2{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--dim);margin:0 0 10px}
.top{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px}
.span{grid-column:1/-1}
label{display:block;font-size:13px;color:var(--dim);margin:10px 0 3px}
input[type=text],input[type=number],select,textarea{width:100%;font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:7px 9px}
textarea{min-height:84px;resize:vertical}
input[type=range]{width:100%}
button{font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:9px;padding:8px 14px;cursor:pointer}
button.primary{background:var(--acc);border-color:var(--acc);color:var(--on-acc)}
button.danger{color:var(--bad);border-color:var(--bad)}
button:disabled{opacity:.4;cursor:default}
.pill{padding:4px 12px;border-radius:99px;background:var(--line);font-size:13px;font-weight:600}
.pill.run{background:var(--ok);color:var(--on-acc)}.pill.mon{background:var(--warn);color:var(--on-acc)}
.meter{position:relative;height:26px;border-radius:7px;background:var(--bg);border:1px solid var(--line);overflow:hidden}
#fill{position:absolute;left:0;top:0;bottom:0;width:0;background:var(--dim);transition:width .08s linear}
#fill.sp{background:var(--ok)}
#mark{position:absolute;top:0;bottom:0;width:2px;background:var(--bad)}
.row{display:flex;justify-content:space-between;align-items:center;gap:8px}
.chans{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}
.chans button{min-width:44px;padding:6px 0}
.chans button.on{background:var(--acc);border-color:var(--acc);color:var(--on-acc)}
.note{font-size:12px;color:var(--dim);margin-top:4px}
.latency{display:inline-flex;align-items:center;gap:4px;margin-left:6px;padding:1px 7px;border-radius:4px;font-size:11px;font-weight:600;vertical-align:1px;color:#0b1a2b;background:#8fc7ff}
details{margin-top:14px;border-top:1px solid var(--line);padding-top:8px}
summary{cursor:pointer;font-size:13px;color:var(--dim);padding:4px 0}
#mfill{position:absolute;left:0;top:0;bottom:0;width:0;background:var(--dim);transition:width .15s linear}
#mfill.on{background:#b48cff}
#mmark{position:absolute;top:0;bottom:0;width:2px;background:var(--bad)}
.tag{margin-left:8px;padding:2px 8px;border-radius:99px;background:var(--line);font-size:11px;letter-spacing:0;text-transform:none}
.tag.on{background:#b48cff;color:#1a0f00}
#err{color:var(--bad);font-size:13px;margin:6px 0 0;white-space:pre-wrap}
#msg{color:var(--bad);font-size:13px}
#lines{height:230px;overflow:auto;font-size:14px}
#lines div{padding:3px 0;border-bottom:1px solid var(--line)}
#lines small{color:var(--dim);margin-left:8px}
#lines div.es{color:#2458c9;border-bottom:1px solid var(--line);padding-left:14px}
#partial{color:var(--dim);min-height:1.4em;margin-top:6px}
.logobox{width:120px;height:64px;flex:none;border:1px dashed var(--line);border-radius:8px;display:flex;align-items:center;justify-content:center;background:var(--bg);overflow:hidden}
.logobox img{max-width:100%;max-height:100%;display:none}
.two{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.sw{display:flex;align-items:center;gap:8px;font-size:14px;color:var(--fg);margin:0}
.meter.small{height:14px;margin-top:10px}
#pfill{position:absolute;left:0;top:0;bottom:0;width:0;background:var(--acc);transition:width .08s linear}
#pmark{position:absolute;top:0;bottom:0;width:2px;background:var(--bad)}
.srow{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-top:10px;padding-top:10px;border-top:1px solid var(--line)}
.srow .sw{gap:4px;font-size:13px}
.srow input[type=time]{font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:6px 8px}
#bPause{font-weight:600}
#bPause.on{background:var(--warn);border-color:var(--warn);color:var(--on-acc)}
#warn{color:var(--warn);font-size:13px;margin:6px 0 0}
#dropped{height:200px;overflow:auto;font-size:13px}
#dropped div{padding:3px 0;border-bottom:1px solid var(--line)}
#dropped small{color:var(--bad);margin-left:8px}
code{background:var(--bg);padding:1px 5px;border-radius:5px;font-size:12px}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <h1>Captions operator</h1><span id="ver" class="note" title="server.py / live.py versions"></span>
    <span id="pill" class="pill">Stopped</span>
    <button id="bStart" class="primary">Start captions</button>
    <button id="bMon">Monitor input only</button>
    <button id="bStop" class="danger">Stop</button>
    <button id="bPause" title="Keyboard shortcut: M">&#9208; Mute captions (M)</button>
    <button id="bRestart" style="display:none">Restart to apply changes</button>
    <span style="flex:1"></span>
    <label class="sw"><input type="checkbox" data-k="publish"> Publish to viewers</label>
    <button id="bClear">Clear viewer screen</button>
  </div>
  <div class="note" style="margin:0 0 12px"><em>Monitor input only</em> shows the sound meters without making captions. <em>Stop</em> ends captions or monitoring. <em>Publish to viewers</em> sends captions to phones; untick it to rehearse without them seeing anything. Most changes save by themselves and apply right away.</div>
  <div id="err"></div><div id="warn"></div><div id="msg"></div>

  <div class="grid">
    <div class="card span">
      <h2>Input level</h2>
      <div class="meter"><div id="fill"></div><div id="mark"></div></div>
      <div class="row" style="margin-top:6px">
        <span id="db" class="note">&mdash; dBFS</span>
        <span class="note">Red line = speech threshold. The bar turns green when speech is detected.</span>
      </div>
      <label>Speech threshold <output id="thrv"></output> dBFS</label>
      <div class="note">How loud the sound must be to count as someone speaking. Set it just above the room's background noise: too low and hum or breathing starts lines, too high and quiet speech is missed.</div>
      <input type="range" data-k="threshold_db" min="-80" max="-10" step="1">

      <h2 style="margin-top:18px">Music detection <span id="musState" class="tag"></span></h2>
      <div class="note" style="margin:0 0 8px">Music never goes quiet, so the program watches the last 3 seconds. When the quietest moments are almost as loud as the rest, a band is playing. Then lines are cut shorter (<em>Longest line while music plays</em>) and low-confidence text is dropped.</div>
      <div class="meter small"><div id="mfill"></div><div id="mmark"></div></div>
      <div class="row" style="margin-top:6px">
        <span id="mv" class="note">steadiness: waiting for audio</span>
        <span class="note">Red line = music threshold. Bar past the line = music.</span>
      </div>
      <label class="sw"><input type="checkbox" data-k="band_auto"> Auto detection <span class="note">(on = built-in settings that were tuned on real services; moving the slider turns it off)</span></label>
      <label>Music sensitivity <output id="msv"></output></label>
      <div class="note">Slide right to treat more of the sound as music (more lines shortened and filtered), left to treat less. Watch the bar during a song and during the sermon, and put the red line between them.</div>
      <input type="range" id="musSens" min="1" max="29" step="1">

      <details>
        <summary>More: voice detection (Silero)</summary>
        <label>Speech detector</label>
        <div class="note">Optional second opinion on whether a sound is a human voice, not just loud. Needs a one-time <code>pip install silero-vad-lite</code>.</div>
        <select data-k="vad_mode">
          <option value="energy">Loudness only</option>
          <option value="neural">Loudness + voice detection (Silero)</option>
        </select>
        <div class="meter small"><div id="pfill"></div><div id="pmark"></div></div>
        <div class="row" style="margin-top:6px">
          <span id="pv" class="note">voice probability: off</span>
          <span class="note">Red line = voice threshold</span>
        </div>
        <label>Voice threshold <output id="vtv"></output></label>
        <div class="note">How sure the detector must be that it hears a voice. It helps ignore instruments; sung vocals can still look like speech to it. Watch the blue bar during music and during speaking to choose.</div>
        <input type="range" data-k="vad_threshold" min="0.05" max="0.95" step="0.05">
      </details>
    </div>

    <div class="card span">
      <h2>Settings profile <span id="profState" class="tag"></span></h2>
      <div class="note">A saved set of the sound detection, line length, music and filter settings. <em>Apply</em> switches to the chosen set; <em>Recommended</em> is the tested starting point. Input, models, word lists, translation and branding are not included. Save your current settings before experimenting so you can come back to them.</div>
      <div class="row">
        <select id="profSel"></select>
        <button id="bProfApply" class="primary">Apply</button>
        <button id="bProfDel" class="danger">Delete</button>
      </div>
      <div class="row">
        <input type="text" id="profName" maxlength="40" placeholder="Name, e.g. Slow speaker">
        <button id="bProfSave">Save current settings</button>
      </div>
    </div>

    <div class="card span" id="schedCard">
      <h2>Weekly schedule</h2>
      <label class="sw"><input type="checkbox" data-k="schedule_on"> Start and stop captions at these times</label>
      <div class="note">Uses this computer's clock. Start a few minutes early so the models can load. If captions fail during a scheduled time they are started again. Pressing Stop keeps them off until the next scheduled time. The computer must be on and awake with this program running.</div>
      <div id="schedRows"></div>
      <div class="row" style="justify-content:flex-start;margin-top:10px">
        <button id="bSchedAdd">Add a time</button>
        <button id="bSchedSave" class="primary" disabled>Save schedule</button>
        <span class="note" id="schedMsg" role="status"></span>
      </div>
      <div class="note" id="schedState" style="margin-top:8px"></div>
    </div>

    <div class="card span">
      <h2>Planning Center <span id="pcoState" class="tag"></span></h2>
      <div class="note">Schedules captions from the service times in your plans. Nothing is ever changed in Planning Center. The times are used while <span><em>Start and stop captions at these times</em> is ticked above.</span></div>
      <label>Client ID</label>
      <input type="text" data-k="pco_client_id" autocomplete="off">
      <div class="note">Identifies your church's app registration in Planning Center. Paste its Client ID here (there is no password or secret to enter), register the redirect address <code id="pcoRedirect"></code>, then press <em>Connect</em>.</div>
      <div class="row" style="justify-content:flex-start;margin-top:10px">
        <a id="pcoConnect" href="/pco/login"><button class="primary">Connect</button></a>
        <button id="pcoSync">Refresh times</button>
        <button id="pcoOff" class="danger">Disconnect</button>
        <span id="pcoMsg" class="note" role="status"></span>
      </div>
      <div class="two">
        <div><label>Start this many minutes before</label><input type="number" data-k="pco_before" min="0" max="180" step="5"><div class="note">How early captions start before each service time.</div></div>
        <div><label>Stop this many minutes after</label><input type="number" data-k="pco_after" min="0" max="180" step="5"><div class="note">How long captions keep running after a service time ends, in case it runs over.</div></div>
      </div>
      <label>Linked service types and folders, and one-off plans</label>
      <div class="note">Which plans set the schedule. A service type or folder includes its future plans; a one-off plan adds just that one.</div>
      <div id="pcoLinks"></div>
      <div class="row" style="justify-content:flex-start;margin-top:8px">
        <button id="pcoAdd">Add service type or folder</button>
        <button id="pcoOne">Add a one-off plan</button>
      </div>
      <div id="pcoPick"></div>
      <div>
      <label>Names for captions <span class="note" id="pcoNameCount"></span></label>
      <div class="note" id="pcoNamePlan"></div>
      <div id="pcoNames" style="display:flex;flex-wrap:wrap;gap:8px;margin-top:6px"></div>
      <div class="note" id="pcoNameErr" role="status"></div>
      <div id="pcoPeople"></div>
      <label>Upcoming times from Planning Center</label>
      <div id="pcoEvents"></div>
      </div>
    </div>

    <div class="card">
      <h2>Input</h2>
      <label>Source</label>
      <div class="note">Use <em>Live audio device</em> for services. Replaying a recording is only for testing.</div>
      <select data-k="source"><option value="device">Live audio device</option><option value="file">Replay a recording (testing)</option></select>
      <div id="devBox">
        <label>Audio device</label>
      <div class="note">Where the sound comes from. <em>Auto</em> picks Dante if it is there.</div>
        <select id="dev" data-k="device"></select>
        <label>Channels</label>
        <div class="note">Which channel of that device to listen to, usually the speaking mic or a speech mix. Pick several to mix them.</div>
        <div id="chans" class="chans"></div>
        <div class="note" id="devErr"></div>
      </div>
      <div id="fileBox" style="display:none">
        <label>Recording path</label>
      <div class="note">Full path of a .wav file on this computer.</div>
        <input type="text" data-k="file" placeholder="/Users/you/service.wav">
        <div class="note">Start at skips into the recording. Speed 1 plays it as it was recorded.</div>
        <div class="two">
          <div><label>Start at (seconds)</label><input type="number" data-k="file_start" min="0" step="1"></div>
          <div><label>Speed</label><input type="number" data-k="file_speed" min="0.5" max="8" step="0.5"></div>
        </div>
      </div>
      <div class="note">Changing input or model needs a restart (a button appears).</div>
    </div>

    <div class="card">
      <h2>Sentence detection (applies instantly)</h2>
      <label>Longest sentence before a forced cut (s)__LATENCY__</label>
      <div class="note">Changes the audio the model hears. Speech with no pause is cut and transcribed after about this long. Shorter: finished English and Español arrive sooner, in smaller pieces, but the model hears less at a time, so accuracy can drop. To change only how the text looks, use English row length (below).</div>
      <input type="number" data-k="max_utt" min="3" max="30" step="1">
      <label>Longest line while music plays under the speaker (s)__LATENCY__</label>
      <div class="note">Changes the audio the model hears. The same limit, used only while music is detected, because a band gives no pauses to cut on. 0 = use the limit above.</div>
      <input type="number" data-k="band_max_utt" min="0" max="30" step="0.5">
      <label>English row length (words)</label>
      <div class="note">Changes only how the text looks: about how many words go in each row on phones. Fewer = shorter rows that are easier to follow while listening. The model hears the same audio, so accuracy stays the same. 8 is the usual. Español rows change only when Español line breaks is Match English rows.</div>
      <input type="number" data-k="row_words" min="3" max="10" step="1">
      <label class="sw"><input type="checkbox" data-k="early_rows"> Show English rows sooner__LATENCY__</label>
      <div class="note">A full row appears after one live preview instead of two that agree. The last two words heard are held back, and a row is corrected in place if the finished line differs, so white words can change after they appear. Finished lines and Español are the same either way. Shorter rows fill up sooner.</div>

      <details>
        <summary>More: pauses and timing</summary>
        <label>Pause that ends a sentence (s)__LATENCY__</label>
        <div class="note">Changes the audio the model hears. How long it must be quiet before a sentence counts as finished. A pause even slightly shorter than this is missed, and the line runs on to the next long enough pause or the forced cut. So a change of 0.1 can bring finished captions a second or more sooner or later. Shorter: captions arrive sooner, but a breath can split a sentence, which can lower accuracy.</div>
        <input type="number" data-k="hangover" min="0.2" max="3" step="0.1">
        <label>Lead-in kept before speech (s)</label>
        <div class="note">Audio saved from just before the speech began, so the first word is not clipped.</div>
        <input type="number" data-k="preroll" min="0" max="1.5" step="0.1">
        <label>Minimum speech to trigger (s)</label>
        <div class="note">Sounds shorter than this (a cough, a door) do not start a line.</div>
        <input type="number" data-k="min_speech" min="0.1" max="1" step="0.05">
        <label class="sw"><input type="checkbox" data-k="show_guess"> Show guessed words (purple) on English phones</label>
        <label class="sw"><input type="checkbox" data-k="show_guess_es"> Show &ldquo;&hellip;&rdquo; (purple) on Español phones while someone speaks</label>
        <div class="note">Off: phones show only white text. On: unconfirmed words also appear in purple below it, and may change.</div>
        <label>Live preview refresh (s)__LATENCY__</label>
        <div class="note">Does not change how sentences are cut or transcribed. How often the app takes an early look at a sentence still being spoken. Shorter: English words appear sooner and fewer at a time, for more computer work. Longer: more words land at once. While an LLM Español translation is running, at most every 3 seconds.</div>
        <input type="number" data-k="partial_every" min="0.5" max="10" step="0.5">
        <label>Forced cut looks back for a pause (s)</label>
        <div class="note">Changes where the audio is cut. When a sentence reaches the limit, the app looks this far back for the quietest spot and cuts there, so words are not split.</div>
        <input type="number" data-k="cut_search" min="0" max="8" step="0.5">
        <label>Wait past the limit for a real pause (s)</label>
        <div class="note">Changes the audio the model hears. A sentence may run this much past the limit while the app waits for a real pause. Longer: cleaner cuts, but a longer wait. 0 = cut right at the limit. Over music this wait is capped at 1 s.</div>
        <input type="number" data-k="cut_grace" min="0" max="6" step="0.5">
      </details>
    </div>

    <div class="card">
      <h2>Transcription</h2>
      <label>Model__LATENCY__</label>
      <input type="text" data-k="model" list="models">
      <datalist id="models">
        <option value="mlx-community/whisper-large-v3-turbo">
        <option value="mlx-community/whisper-small-mlx">
        <option value="mlx-community/whisper-base-mlx">
      </datalist>
      <div class="note">The speech-to-text model (Whisper). large-v3-turbo is the default and most accurate of these; small and base are lighter but make more mistakes. A new one is downloaded the first time.</div>
      <label>Spoken language (code)</label>
      <input type="text" data-k="language" list="langs">
      <datalist id="langs"><option value="en"><option value="es"></datalist>
      <div class="note">The language being spoken, as a two-letter code: en for English. Español translation expects English.</div>
      <label>General vocabulary</label>
      <div class="note">Words the model should expect: names, places, books of the Bible. Helps it spell them right, without guaranteeing it. Scheduled people's names are added automatically.</div>
      <textarea data-k="prompt"></textarea>
      <label>Always correct</label>
      <div class="note">Fixes words it keeps getting wrong, one per line: wrong =&gt; right. Whole words only, capitals ignored. Corrected lines also guide the speech model on the next line, so use this for names and real mistakes.</div>
      <textarea data-k="corrections" placeholder="pastor john =&gt; Pastor Jon"></textarea>
      <label>Lines of context</label>
      <div class="note">How many finished lines the speech model reads from just before this one, so it knows how a sentence began. 1 = only the line before, 0 = off. More can help when a pause splits a sentence, but a misheard word can carry further. Lines over 30 seconds old are left out, and so is anything beyond about 60 words. Español has its own setting, with the translation settings.</div>
      <input type="number" data-k="context_lines" min="0" max="4" step="1">
      <div class="note">The hint, context and word lists apply from the next sentence. Model and language need a restart.</div>
    </div>

    <div class="card">
      <h2>Español translation</h2>
      <label>Translator__LATENCY_ES__</label>
      <div class="note">Turns the captions into Español on this computer. Marian is quick and literal. LLM reads more naturally but is slower and needs much more memory. A change needs a restart.</div>
      <select data-k="translate">
        <option value="off">Off (English only)</option>
        <option value="marian">Marian: small and fast</option>
        <option value="llm">LLM (MLX): more natural</option>
      </select>
      <label>Model__LATENCY_ES__</label>
      <div class="note">Which LLM to use when Translator is LLM. Qwen 3B is lighter and faster. A change needs a restart.</div>
      <select data-k="translate_model"><option value="">Usual for the translator (Marian, or Qwen 7B for LLM)</option><option value="mlx-community/Qwen2.5-7B-Instruct-4bit">Qwen 7B: most natural, about 4.5 GB of memory</option><option value="mlx-community/Qwen2.5-3B-Instruct-4bit">Qwen 3B: lighter and faster, about 2 GB</option><option value="mlx-community/Qwen3-4B-4bit">Qwen3 4B: newer, about as light as 3B (to test)</option><option value="mlx-community/gemma-3-4b-it-4bit">Gemma 3 4B: Google, often idiomatic Español, about 3 GB (to test)</option><option value="mlx-community/Qwen3-1.7B-4bit">Qwen3 1.7B: fastest LLM, about 1 GB (to test)</option></select>
      <label>Español style</label>
      <div class="note">LLM only. Conversational asks for spoken Español the way an interpreter would say it, rephrased freely. A change needs a restart.</div>
      <select data-k="translate_style"><option value="standard">Standard</option><option value="conversational">Conversational</option></select>
      <label>Lines of context for Español</label>
      <div class="note">LLM only; Marian uses no context. How many earlier sentences, with their Español, the model reads before translating the next one. Fewer is a little faster. More helps it keep names, wording and who is being spoken to the same. 3 is the usual, 0 = none.</div>
      <input type="number" data-k="translate_context" min="0" max="3" step="1">
      <label>Glossary</label>
      <div class="note">Terms to translate your way, one per line: English =&gt; Español. Repeat a name on both sides to keep it untranslated.</div>
      <textarea data-k="translate_glossary" placeholder="Romans =&gt; Romanos&#10;Pastor Jon =&gt; Pastor Jon"></textarea>
      <label class="sw"><input type="checkbox" data-k="translate_group"> Retranslate the whole sentence when a line continues (smoother Español)</label>
      <label class="sw"><input type="checkbox" data-k="english_first"> English first: Español pauses while English is being heard, and skips lines when it falls behind</label>
      <label>Español line breaks</label>
      <select data-k="spanish_breaks"><option value="natural">Natural</option><option value="chunks">Match English chunks</option><option value="rows">Match English rows</option></select>
      <div class="note">On: when a sentence spills onto a second line, its Español is redone as one sentence, so earlier Español text may change.</div>
      <div class="note">With a translator on, phones get an English / Español switch. Español follows the English by a moment; until then it shows dimmed.</div>
    </div>

    <div class="card">
      <h2>Caption text</h2>
      <label>Text cleanup</label>
      <div class="note">Changes how captions read, one per line: heard =&gt; shown. Whole words only, capitals ignored. For style, not mistakes: Espa&ntilde;ol is translated from the cleaned text, but the speech model never sees it.</div>
      <textarea data-k="screen_rules" placeholder="jesus's =&gt; jesus'"></textarea>
      <label>Ignore these phrases</label>
      <div class="note">One per line. A line is thrown away only when the whole of it is one of these. Common false phrases are already ignored.</div>
      <textarea data-k="blocklist" placeholder="thanks for watching"></textarea>
    </div>

    <div class="card">
      <h2>Hallucination filters (apply instantly)</h2>
      <label class="sw"><input type="checkbox" data-k="silent_text"> Drop short text that has no sound under it</label>
      <div class="note">Whisper sometimes invents &ldquo;Thank you.&rdquo; over a quiet ending. This removes short text when there is almost no sound in the audio behind it.</div>
      <label class="sw"><input type="checkbox" data-k="added_words"> Remove words added over silence</label>
      <div class="note">Whisper can finish a sentence for the speaker during a pause. A second check removes ending words it is very unsure of that have no sound under them. It never adds words. Transcribes most lines twice, so captions take longer.</div>
      <label class="sw"><input type="checkbox" data-k="band_filter"> Over music, keep only text the model is sure of</label>
      <div class="note">While music is detected, drops guessed lyrics and other low-confidence text. Detection can also react to fast speech, so the <em>Recommended</em> profile leaves this off.</div>
      <label class="sw"><input type="checkbox" data-k="drop_annotations"> Hide sound descriptions like [Music] and &#9834;</label>
      <label class="sw"><input type="checkbox" data-k="mute_censored"> Mute censored words</label>
      <div class="note">Whisper labels non-speech sounds. Viewers do not need them.</div>

      <details>
        <summary>More: filter thresholds</summary>
        <label>Music needs the line to be louder than (dB)</label>
        <div class="note">A quiet room can look &ldquo;steady&rdquo; too. Below this level nothing counts as music. Changing it turns Auto detection off.</div>
        <input type="number" data-k="band_min_level_db" min="-60" max="0" step="1">
        <label>Over music, drop text with confidence below</label>
        <div class="note">Confidence is the model's average log-probability (closer to 0 = surer). Raise toward 0 to drop more over music.</div>
        <input type="number" data-k="band_min_logprob" min="-3" max="0" step="0.05">
        <label>Not speech: drop if no-speech probability above <output id="nsv"></output></label>
        <div class="note">The model's own guess that a segment is not speech. Lower = stricter.</div>
        <input type="range" data-k="max_no_speech" min="0.1" max="1" step="0.05">
        <label>Low confidence: drop if average log-probability below <output id="lpv"></output></label>
        <div class="note">Applies everywhere, not only over music. Raise toward 0 = stricter.</div>
        <input type="range" data-k="min_logprob" min="-3" max="0" step="0.1">
        <label>Repetitive text: drop if compression ratio above <output id="crv"></output></label>
        <div class="note">Catches loops such as the same phrase repeated. Lower = stricter.</div>
        <input type="range" data-k="max_compression" min="1" max="5" step="0.1">
        <label>Ignore results shorter than (words)</label>
        <div class="note">Drops one-word scraps. 1 keeps everything.</div>
        <input type="number" data-k="min_words" min="0" max="20" step="1">
        <div class="note">Stricter settings remove more music nonsense but can also remove real speech, so check the &ldquo;Filtered out&rdquo; list below.</div>
      </details>
    </div>

    <div class="card">
      <h2>Viewer page</h2>
      <label>Title</label>
      <div class="note">The name at the top of the phone page and on its browser tab.</div>
      <input type="text" data-k="title">
      <label>Announcement banner</label>
      <div class="note">A message shown above the captions on phones. Blank = none.</div><input type="text" data-k="banner" placeholder="Welcome! Service starts at 10:00">
      <label>Message while muted</label>
      <div class="note">What phones show while captions are muted. Blank = nothing.</div><input type="text" data-k="pause_label">
      <div class="note" id="viewers"></div>
      <div class="note" id="relayState"></div>
    </div>

    <div class="card">
      <h2>Branding</h2>
      <label>Logo</label>
      <div class="note">Shown at the top of the phone page. PNG, JPEG, WebP, GIF or SVG, under 2 MB.</div>
      <div class="row" style="justify-content:flex-start;gap:12px">
        <div class="logobox"><img id="logoPrev" alt=""><span id="noLogo" class="note">No logo</span></div>
        <div>
          <input type="file" id="logoFile" accept="image/png,image/jpeg,image/webp,image/gif,image/svg+xml">
          <button id="bLogoDel" style="margin-top:8px">Remove logo</button>
        </div>
      </div>
      <label>Submark</label>
      <div class="note">A small mark, used when the phone page shows submark and title.</div>
      <div class="row" style="justify-content:flex-start;gap:12px">
        <div class="logobox"><img id="submarkPrev" alt=""><span id="noSubmark" class="note">No submark</span></div>
        <div>
          <input type="file" id="submarkFile" accept="image/png,image/jpeg,image/webp,image/gif,image/svg+xml">
          <button id="bSubmarkDel" style="margin-top:8px">Remove submark</button>
        </div>
      </div>
      <label>Phone view logo/title</label>
      <select data-k="phone_header"><option value="logo">Full logo</option><option value="submark">Submark and title</option></select>
      <label>Logo height <output id="lsv"></output> px</label>
      <div class="note">How tall the logo or submark is on phones.</div>
      <input type="range" data-k="logo_size" min="20" max="80" step="2">
      <label class="sw" style="margin-top:10px"><input type="checkbox" data-k="logo_plate"> White background behind the logo</label>
      <div class="note">Helps a dark logo show up on the dark page.</div>
      <label>Background</label>
      <select data-k="background"><option value="gradient">Gradient</option><option value="plain">Plain</option></select>
      <label>Accent</label>
      <select data-k="accent_style"><option value="gradient">Gradient</option><option value="custom">Custom color</option></select>
      <label>Accent color</label>
      <div class="note">Highlight color on the phone page: top line, banner and "Jump to live" button.</div>
      <input type="color" data-k="accent" style="width:64px;height:36px;padding:2px">
    </div>

    <div class="card span">
      <div class="row"><h2>Filtered out (viewers never see these)</h2><button id="bDropClear">Clear</button></div>
      <div class="note">Text the filters removed, with the reason. If real speech shows up here, loosen the filter named.</div>
      <div id="dropped"></div>
    </div>

    <div class="card span">
      <div class="row"><h2>Captions with Español and delay</h2><span id="lagv" class="note"></span></div>
      <div class="note">For checking quality: each line with its delay in seconds, and the Español when translation is on.</div>
      <div id="lines"></div>
      <div id="partial"></div>
    </div>
  </div>
</div>
<script>
(function(){
  var $=function(id){return document.getElementById(id)};
  var S={},E={},DEV=[],timers={};
  var HDR={'X-Requested-With':'operator','Content-Type':'application/json'};
  var MAXG=30;
  var OUT={threshold_db:'thrv',logo_size:'lsv',vad_threshold:'vtv',max_no_speech:'nsv',min_logprob:'lpv',max_compression:'crv'};

  function api(path,body){
    return fetch(path,{method:body===undefined?'GET':'POST',headers:HDR,
      body:body===undefined?undefined:JSON.stringify(body)}).then(function(r){
      return r.json().then(function(j){if(!r.ok)throw new Error(j.error||('HTTP '+r.status));return j});
    });
  }
  function msg(t){$('msg').textContent=t||''}
  function applyState(st){
    if(st.settings)S=st.settings;
    if(st.engine)E=st.engine;
    if(st.devices)DEV=st.devices;
    if(st.versions)$('ver').textContent='server v'+st.versions.server+' · live v'+st.versions.live;
    $('devErr').textContent=st.device_error||'';
    if(st.profiles)renderProfiles(st.profiles,st.profile);
    if(st.schedule_status)$('schedState').textContent=st.schedule_status;
    if(st.relay_status)$('relayState').textContent='Public relay: '+st.relay_status;
    fill();renderSchedule();renderState();
  }
  var DAYS=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'],schedSeen=null,schedDirty=false;
  function schedNote(text,bad){var n=$('schedMsg');n.textContent=text;n.style.color=bad?'var(--bad)':''}
  function schedEdited(){schedDirty=true;$('bSchedSave').disabled=false;schedNote('Not saved yet.')}
  function renderSchedule(){
    var saved=JSON.stringify(S.schedule||[]);
    if(schedDirty||saved===schedSeen)return;      // never overwrite edits that are not saved
    schedSeen=saved;$('schedRows').textContent='';
    (S.schedule||[]).forEach(addScheduleRow);
  }
  function addScheduleRow(entry){
    var row=document.createElement('div');row.className='srow';
    DAYS.forEach(function(name,i){
      var l=document.createElement('label');l.className='sw';
      var c=document.createElement('input');c.type='checkbox';c.value=i;c.checked=entry.days.indexOf(i)>=0;
      c.onchange=schedEdited;l.appendChild(c);l.appendChild(document.createTextNode(name));row.appendChild(l);
    });
    ['start','stop'].forEach(function(k){
      var l=document.createElement('label');l.className='sw';l.appendChild(document.createTextNode(k));
      var t=document.createElement('input');t.type='time';t.className=k;t.value=entry[k]||'';
      t.oninput=schedEdited;t.onchange=schedEdited;l.appendChild(t);row.appendChild(l);
    });
    var b=document.createElement('button');b.textContent='Remove';b.className='danger';
    b.onclick=function(){row.remove();schedEdited()};row.appendChild(b);
    $('schedRows').appendChild(row);
  }
  function saveSchedule(){
    var list=[],problem='';
    Array.prototype.forEach.call($('schedRows').children,function(row,i){
      var e={days:Array.prototype.map.call(row.querySelectorAll('input[type=checkbox]:checked'),function(c){return +c.value}),
        start:row.querySelector('.start').value,stop:row.querySelector('.stop').value};
      var why=!e.days.length?'choose a day':(!e.start||!e.stop)?'fill in both times, including AM/PM':
        e.start===e.stop?'start and stop must differ':'';
      if(why&&!problem)problem='Not saved. Row '+(i+1)+': '+why+'.';
      list.push(e);
    });
    if(problem){schedNote(problem,true);return}
    $('bSchedSave').disabled=true;schedNote('Saving\u2026');
    api('/api/settings',{schedule:list}).then(function(s){
      schedDirty=false;schedSeen=null;applyState(s);
      schedNote(s.settings.schedule_on?'Saved.':'Saved, but the schedule is off. '+'Tick the box above to use it.');
    }).catch(function(e){$('bSchedSave').disabled=false;schedNote('Not saved: '+e.message,true)});
  }
  $('bSchedSave').onclick=saveSchedule;
  $('bSchedAdd').onclick=function(){addScheduleRow({days:[6],start:'',stop:''});schedEdited()};
  window.addEventListener('beforeunload',function(e){if(schedDirty){e.preventDefault();e.returnValue=''}});
  function renderProfiles(names,active){
    var sel=$('profSel'),keep=sel.value;
    sel.innerHTML='';
    names.forEach(function(n){var o=document.createElement('option');o.value=n;o.textContent=n;sel.appendChild(o)});
    sel.value=names.indexOf(keep)>=0?keep:(active||names[0]);
    $('profState').textContent=active?'now: '+active:'now: unsaved changes';
    $('bProfDel').disabled=sel.value==='Recommended';
  }
  $('profSel').onchange=function(){$('bProfDel').disabled=this.value==='Recommended'};
  function profile(action,name){
    msg('');
    Object.keys(timers).forEach(function(k){clearTimeout(timers[k])});   // a pending edit must not land on top
    api('/api/profile',{action:action,name:name}).then(applyState).catch(function(e){msg(e.message)});
  }
  $('bProfApply').onclick=function(){profile('apply',$('profSel').value)};
  $('bProfDel').onclick=function(){
    var n=$('profSel').value;
    if(confirm('Delete the profile "'+n+'"?'))profile('delete',n);
  };
  $('bProfSave').onclick=function(){
    var n=$('profName').value.trim();
    if(!n){msg('Type a name for the profile first.');return}
    var have=Array.prototype.some.call($('profSel').options,function(o){return o.value===n});
    if(have&&!confirm('Replace the profile "'+n+'"?'))return;
    profile('save',n);$('profName').value='';
  };
  function save(k,v,delay){
    clearTimeout(timers[k]);
    timers[k]=setTimeout(function(){
      var o={};o[k]=v;
      api('/api/settings',o).then(function(s){msg('');applyState(s)}).catch(function(e){msg(k+': '+e.message)});
    },delay||0);
  }
  function val(el){
    if(el.type==='checkbox')return el.checked;
    if(el.type==='number'||el.type==='range')return parseFloat(el.value);
    return el.value;
  }
  // generic binding for every control with data-k
  Array.prototype.forEach.call(document.querySelectorAll('[data-k]'),function(el){
    var k=el.getAttribute('data-k');
    var ev=(el.tagName==='SELECT'||el.type==='checkbox')?'change':'input';
    el.addEventListener(ev,function(){
      var v=val(el);
      if(typeof v==='number'&&isNaN(v))return;
      if(OUT[k])$(OUT[k]).textContent=v;
      if(k==='schedule_on'&&!schedDirty)schedNote('');
      if(k==='threshold_db')moveMark(v);
      if(k==='vad_threshold')moveVMark(v);
      save(k,v,(el.tagName==='SELECT'||el.type==='checkbox')?0:400);
    });
  });
  function fill(){
    Array.prototype.forEach.call(document.querySelectorAll('[data-k]'),function(el){
      var k=el.getAttribute('data-k');
      if(document.activeElement===el||!(k in S))return;
      if(el.id==='dev')return;
      if(el.tagName==='SELECT'&&!el.querySelector('option[value="'+String(S[k]).replace(/"/g,'')+'"]')){var o=document.createElement('option');o.value=o.textContent=S[k];el.appendChild(o)}
      if(el.type==='checkbox')el.checked=!!S[k];else el.value=S[k];
    });
    Object.keys(OUT).forEach(function(k){if(k in S)$(OUT[k]).textContent=S[k]});
    moveMark(S.threshold_db);moveVMark(S.vad_threshold);moveMus(S.band_gap_db);
    var has=!!S.logo_type,img=$('logoPrev'),u='/logo?v='+S.logo_ver;
    if(has){if(img.getAttribute('src')!==u)img.src=u}else img.removeAttribute('src');
    img.style.display=has?'block':'none';
    $('noLogo').style.display=has?'none':'block';
    $('bLogoDel').disabled=!has;
    var sm=!!S.submark_type,simg=$('submarkPrev'),su='/submark?v='+S.submark_ver;
    if(sm){if(simg.getAttribute('src')!==su)simg.src=su}else simg.removeAttribute('src');
    simg.style.display=sm?'block':'none';$('noSubmark').style.display=sm?'none':'block';$('bSubmarkDel').disabled=!sm;
    var isFile=S.source==='file';
    $('devBox').style.display=isFile?'none':'block';
    $('fileBox').style.display=isFile?'block':'none';
    renderDevices();
  }
  function renderDevices(){
    var sel=$('dev');
    if(document.activeElement!==sel){
      sel.innerHTML='';
      var auto=document.createElement('option');auto.value='';auto.textContent='Auto (Dante if present)';sel.appendChild(auto);
      DEV.forEach(function(d){
        var o=document.createElement('option');o.value=d.name;
        o.textContent=d.name+' ('+d.channels+' ch, '+d.rate+' Hz)';sel.appendChild(o);
      });
      sel.value=S.device||'';
    }
    // channel buttons for the selected device
    var d=DEV.filter(function(x){return x.name===S.device})[0]
          ||DEV.filter(function(x){return /dante/i.test(x.name)})[0]||DEV[0];
    var n=Math.min(d?d.channels:2,64),box=$('chans');box.innerHTML='';
    var chosen=S.channels||[0];
    for(var i=0;i<n;i++){(function(i){
      var b=document.createElement('button');b.textContent=i+1;
      if(chosen.indexOf(i)>=0)b.className='on';
      b.onclick=function(){
        var c=chosen.slice(),j=c.indexOf(i);
        if(j>=0){if(c.length>1)c.splice(j,1)}else c.push(i);
        c.sort(function(a,b){return a-b});save('channels',c,0);
      };
      box.appendChild(b);
    })(i)}
  }
  function moveMus(gap){
    if(typeof gap!=='number')return;
    var sens=Math.round(MAXG-gap);
    $('mmark').style.left=Math.max(0,Math.min(100,sens/MAXG*100))+'%';
    $('msv').textContent=sens;
    if(document.activeElement!==$('musSens'))$('musSens').value=sens;
  }
  $('musSens').addEventListener('input',function(){
    var sens=parseFloat(this.value);if(isNaN(sens))return;
    moveMus(MAXG-sens);save('band_gap_db',MAXG-sens,400);
  });
  function moveMark(v){$('mark').style.left=Math.max(0,Math.min(100,(v+80)/80*100))+'%'}

  // ---- Planning Center ----------------------------------------------------------
  $('pcoRedirect').textContent='http://localhost:'+(location.port||80)+'/pco/callback';
  function pcoNote(t,bad){var n=$('pcoMsg');n.textContent=t||'';n.style.color=bad?'var(--bad)':''}
  function line(parent,text,button,onclick,depth){
    var row=document.createElement('div');row.className='row';row.style.cssText='margin-top:4px;padding-left:'+(depth||0)*18+'px';
    var s=document.createElement('span');s.textContent=text;row.appendChild(s);
    if(button){var b=document.createElement('button');b.textContent=button;b.onclick=onclick;row.appendChild(b)}
    parent.appendChild(row);return s;
  }
  function showPco(p){
    $('pcoState').textContent=p.signed_in?'connected':'not connected';
    $('pcoSync').disabled=$('pcoOff').disabled=$('pcoAdd').disabled=$('pcoOne').disabled=!p.signed_in;
    pcoNote(p.signed_in&&(p.error||p.notice)||(p.synced?'Times read '+p.synced:''),!!(p.signed_in&&(p.error||p.notice)));
    var l=$('pcoLinks');l.textContent='';
    p.links.forEach(function(x){line(l,(x.id.indexOf('folder:')===0?'Folder: ':'Service type: ')+x.name,'Remove',function(){pcoDo({action:'unlink',id:x.id})})});
    p.plans.forEach(function(x){line(l,'One-off: '+x.name+(x.missing?' (no longer in Planning Center)':''),'Remove',function(){pcoDo({action:'remove_plan',id:x.id})})});
    if(!l.children.length)line(l,'Nothing linked yet.');
    var ev=$('pcoEvents');ev.textContent='';
    p.events.forEach(function(e){
      var s=line(ev,e.when+' \u00b7 '+e.name+(e.skipped?' (skipped)':''),e.skipped?'Restore':'Skip',
        function(){pcoDo({action:e.skipped?'unskip':'skip',id:e.id})});
      if(e.skipped)s.style.opacity=.5;
    });
    if(!p.events.length)line(ev,'No upcoming service times.');
    showNames(p.names);
  }
  // ---- names for the transcription prompt: pills, and the people scheduled -------
  var NAMES=null,peopleOpen=false,asking=null;
  function face(p){
    var box=document.createElement('span');
    box.style.cssText='flex:none;width:28px;height:28px;border-radius:50%;overflow:hidden;display:flex;align-items:center;justify-content:center;background:#5b2a9e;color:#fff;font-size:11px;font-weight:700';
    var initials=p.name.split(' ').map(function(w){return w.charAt(0)}).slice(0,2).join('').toUpperCase();
    if(p.photo){var img=document.createElement('img');img.alt='';img.referrerPolicy='no-referrer';img.src=p.photo;
      img.style.cssText='width:100%;height:100%;object-fit:cover';img.onerror=function(){box.textContent=initials};box.appendChild(img)}
    else box.textContent=initials;
    return box;
  }
  function who(p,detail){
    var s=document.createElement('span'),a=document.createElement('span'),b=document.createElement('span');
    a.textContent=p.name;b.textContent=detail||p.position;b.className='note';a.style.display=b.style.display='block';
    s.style.lineHeight='1.2';s.appendChild(a);s.appendChild(b);return s;
  }
  function timesOf(n,id){var c=n.chosen.filter(function(p){return p.id===id})[0];return c?c.times:[]}
  function labels(n,keys){return n.times.filter(function(t){return keys.indexOf(t.key)>=0}).map(function(t){return t.label})}
  function button(text,onclick){var b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=onclick;return b}
  function showNames(n){
    // a refresh must not reset the checkboxes someone is ticking
    if(asking&&n&&NAMES&&n.plan===NAMES.plan&&$('pcoWhich'))return;
    asking=null;NAMES=n;
    var pills=$('pcoNames');pills.textContent='';
    $('pcoNameErr').textContent=n&&n.error||'';
    $('pcoNameCount').textContent=n?n.times.map(function(t){return (n.times.length>1?t.label+': ':'')+t.count+' of '+n.max+(n.times.length>1&&t.current?' (now or next)':'')}).join(' · '):'';
    $('pcoNamePlan').textContent=n?'For '+n.title+'. Added to the transcription hint so they are spelled right more often.':'No upcoming plan.';
    if(!n){$('pcoPeople').textContent='';peopleOpen=false;return}
    n.chosen.forEach(function(p){
      var pill=document.createElement('span');pill.className='pcoPill';
      pill.style.cssText='display:flex;align-items:center;gap:8px;padding:4px 6px 4px 4px;border-radius:999px;border:1px solid #8884';
      var detail=p.position;
      if(n.times.length>1)detail+=' · '+(p.times.length===n.times.length?'all services':labels(n,p.times).join(', '));
      pill.appendChild(face(p));pill.appendChild(who(p,detail));
      if(n.times.length>1){var c=button('Services',function(){asking={row:p,at:'pill'};showPeople()});c.setAttribute('aria-label','Choose services for '+p.name);pill.appendChild(c)}
      var x=button('×',function(){pcoDo({action:'name_remove',plan:n.plan,id:p.id})});x.setAttribute('aria-label','Remove '+p.name);
      pill.appendChild(x);pills.appendChild(pill);
    });
    var add=button(peopleOpen?'Done':'Add person',function(){peopleOpen=!peopleOpen;showNames(NAMES)});
    add.id='pcoAddPerson';
    if(peopleOpen||n.times.some(function(t){return t.count<n.max}))pills.appendChild(add);
    showPeople();
  }
  function saveName(n,row,times){
    asking=null;
    pcoDo({action:'name_set',plan:n.plan,id:row.id,team:row.team,position:row.position,times:times});
  }
  // "which services?" with every service ticked for a new person
  function which(n,row){
    var form=document.createElement('div');form.id='pcoWhich';
    form.style.cssText='margin:6px 0;padding:10px;border:1px solid #8884;border-radius:8px';
    var q=document.createElement('div');q.textContent='Which services is '+row.name+' on?';q.style.fontWeight='700';form.appendChild(q);
    var now=timesOf(n,row.id),boxes=[];
    n.times.forEach(function(t){
      var l=document.createElement('label'),c=document.createElement('input');l.className='sw';c.type='checkbox';
      c.value=t.key;c.checked=now.length?now.indexOf(t.key)>=0:t.count<n.max;
      c.disabled=!c.checked&&t.count>=n.max&&now.indexOf(t.key)<0;
      l.appendChild(c);l.appendChild(document.createTextNode(' '+t.label+(c.disabled?' (full)':'')));form.appendChild(l);boxes.push(c);
    });
    var bar=document.createElement('div');bar.className='row';bar.style.justifyContent='flex-start';
    var ok=button('Save',function(){saveName(n,row,boxes.filter(function(c){return c.checked}).map(function(c){return c.value}))});ok.className='primary';ok.id='pcoWhichSave';
    bar.appendChild(ok);bar.appendChild(button('Cancel',function(){asking=null;showPeople()}));form.appendChild(bar);
    return form;
  }
  function showPeople(){
    var box=$('pcoPeople');box.textContent='';
    var n=NAMES;if(!n)return;
    if(asking&&asking.at==='pill')box.appendChild(which(n,asking.row));
    if(!peopleOpen)return;
    var teams={},order=[];
    n.scheduled.forEach(function(p){var t=p.team_name||'Other';if(!teams[t]){teams[t]=[];order.push(t)}teams[t].push(p)});
    if(!order.length)line(box,'Nobody is scheduled on this plan yet.');
    order.forEach(function(t){
      line(box,t).style.fontWeight='700';
      teams[t].forEach(function(p){
        var row=document.createElement('div');row.className='row';row.style.cssText='margin-top:4px;justify-content:flex-start;gap:8px';
        row.appendChild(face(p));var w=who(p);w.style.flex='1';row.appendChild(w);
        var on=timesOf(n,p.id).length,all=on===n.times.length;
        var b=button(all?'Added':(on?'Add to more':'Add'),function(){
          if(n.times.length>1){asking={row:p,at:'list'};showPeople()}else saveName(n,p,[n.times[0].key]);
        });
        b.disabled=all||n.times.every(function(t){return t.count>=n.max});
        row.appendChild(b);box.appendChild(row);
        if(asking&&asking.at==='list'&&asking.row===p)box.appendChild(which(n,p));
      });
    });
    if(n.positions.length){
      line(box,'Positions filled in automatically').style.fontWeight='700';
      n.positions.forEach(function(x){
        line(box,(x.team_name?x.team_name+': ':'')+x.position,'Forget',function(){pcoDo({action:'name_forget',type:n.type,team:x.team,position:x.position})});
      });
    }
  }
  function pcoLoad(){api('/api/pco').then(showPco).catch(function(){})}
  function pcoDo(body){
    pcoNote('Working\u2026');
    api('/api/pco',body).then(function(p){showPco(p);api('/api/state').then(function(s){$('schedState').textContent=s.schedule_status})})
      .catch(function(e){pcoNote(e.message,true)});
  }
  $('pcoSync').onclick=function(){pcoDo({action:'sync'})};
  $('pcoOff').onclick=function(){if(confirm('Disconnect Planning Center? Its scheduled times are removed.'))pcoDo({action:'disconnect'})};
  function closeButton(box){line(box,'','Close',function(){box.textContent=''})}
  function pcoTree(then){
    var box=$('pcoPick');box.textContent='';pcoNote('Reading Planning Center\u2026');
    api('/api/pco/tree').then(function(t){pcoNote('');closeButton(box);then(box,t)}).catch(function(e){pcoNote(e.message,true)});
  }
  // folders and the service types in them, indented; add(kind,item) is offered on each
  function walk(box,t,parent,depth,folderButton,typeButton){
    var known={};t.folders.forEach(function(f){known[f.id]=1});
    var here=function(x){return parent?x.parent===parent:!known[x.parent]};
    t.folders.filter(here).forEach(function(f){
      line(box,'Folder: '+f.name,folderButton&&'Add whole folder',folderButton&&function(){folderButton(f)},depth);
      if(depth<8)walk(box,t,f.id,depth+1,folderButton,typeButton);
    });
    t.types.filter(here).forEach(function(s){line(box,s.name,typeButton.label,function(){typeButton.run(s)},depth)});
  }
  $('pcoAdd').onclick=function(){pcoTree(function(box,t){
    var add=function(kind,x){box.textContent='';pcoDo({action:'link',id:kind+':'+x.id,name:x.name})};
    walk(box,t,'',0,function(f){add('folder',f)},{label:'Add',run:function(s){add('st',s)}});
  })};
  $('pcoOne').onclick=function(){pcoTree(function(box,t){
    walk(box,t,'',0,null,{label:'Show plans',run:function(s){
      pcoNote('Reading plans\u2026');
      api('/api/pco/plans?type='+encodeURIComponent(s.id)).then(function(r){
        pcoNote('');box.textContent='';closeButton(box);
        r.plans.forEach(function(p){
          var name=s.name+', '+p.dates+(p.title?' \u00b7 '+p.title:'');
          line(box,name,'Add',function(){box.textContent='';pcoDo({action:'add_plan',id:p.id,type:s.id,name:name})});
        });
        if(!r.plans.length)line(box,'No upcoming plans.');
      }).catch(function(e){pcoNote(e.message,true)});
    }});
  })};
  pcoLoad();setInterval(pcoLoad,30000);

  var LABEL={stopped:'Stopped',loading:'Loading model…',running:'Live',monitoring:'Monitoring'};
  function renderState(){
    var st=E.state||'stopped',pill=$('pill');
    pill.textContent=LABEL[st]||st;
    pill.className='pill'+(st==='running'?' run':st==='monitoring'||st==='loading'?' mon':'');
    var idle=st==='stopped';
    $('bStart').disabled=!idle;$('bMon').disabled=!idle;$('bStop').disabled=idle;
    $('bRestart').style.display=(E.pending_restart&&!idle)?'inline-block':'none';
    $('err').textContent=E.error||'';
    $('warn').textContent=E.warning||'';
    updatePause();
    if(idle){$('pfill').style.width='0';$('pv').textContent='voice probability: off'}
    $('viewers').textContent=(E.viewers||0)+' viewer(s) connected';
    $('lagv').textContent=E.avg_lag!=null?('avg delay after a pause: '+E.avg_lag+' s'):'';
    if(idle){$('fill').style.width='0';$('fill').className='';$('db').textContent='— dBFS'}
  }
  function act(path){return function(){msg('');api(path,{}).then(applyState).catch(function(e){msg(e.message)})}}
  $('bStart').onclick=act('/api/start');
  $('bMon').onclick=function(){act('/api/monitor')()};
  $('bStop').onclick=act('/api/stop');$('bRestart').onclick=act('/api/restart');
  $('bClear').onclick=function(){$('lines').textContent='';act('/api/clear')()};

  ['logo','submark'].forEach(function(kind){$(kind+'File').onchange=function(){
    var f=this.files[0];this.value='';
    if(!f)return;
    if(f.size>2*1024*1024){msg('The picture must be under 2 MB.');return}
    msg('');
    fetch('/api/'+kind,{method:'POST',
      headers:{'X-Requested-With':'operator','Content-Type':'application/octet-stream'},body:f})
      .then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.error||('HTTP '+r.status));return j})})
      .then(applyState).catch(function(e){msg(e.message)});
  }});
  $('bLogoDel').onclick=act('/api/logo/delete');$('bSubmarkDel').onclick=act('/api/submark/delete');

  function updatePause(){
    var b=$('bPause'),p=!!S.paused;
    b.className=p?'on':'';
    b.innerHTML=p?'&#9654; Unmute captions (M)':'&#9208; Mute captions (M)';
  }
  $('bPause').onclick=function(){
    S.paused=!S.paused;updatePause();   // instant feedback; the server confirms
    save('paused',!!S.paused,0);
  };
  document.addEventListener('keydown',function(e){
    if((e.key!=='m'&&e.key!=='M')||e.ctrlKey||e.metaKey||e.altKey)return;
    var t=e.target&&e.target.tagName;
    if(t==='INPUT'||t==='TEXTAREA'||t==='SELECT')return;
    e.preventDefault();$('bPause').click();
  });
  function addDropped(ev){
    var d=document.createElement('div');d.textContent=ev.text;
    var s=document.createElement('small');s.textContent=ev.reason;d.appendChild(s);
    var box=$('dropped');box.appendChild(d);
    while(box.children.length>80)box.removeChild(box.firstChild);
    box.scrollTop=box.scrollHeight;
  }
  $('bDropClear').onclick=function(){$('dropped').textContent=''};
  function moveVMark(v){$('pmark').style.left=Math.max(0,Math.min(100,v*100))+'%'}

  function addLine(ev){
    var d=document.createElement('div');d.textContent=ev.text;d.dataset.seq=ev.seq;
    var s=document.createElement('small');s.textContent=ev.lag.toFixed(1)+'s';d.appendChild(s);
    var box=$('lines'),old=ev.rejoin&&box.querySelector('[data-seq="'+ev.seq+'"]');
    if(old){box.replaceChild(d,old);return}
    box.appendChild(d);
    while(box.children.length>60)box.removeChild(box.firstChild);
    box.scrollTop=box.scrollHeight;
  }
  function addEs(ev){
    var d=document.createElement('div');d.className='es';d.textContent=(ev.revised?'\u21bb ':'\u2192 ')+ev.es;
    var s=document.createElement('small');s.textContent=ev.lag.toFixed(1)+'s';d.appendChild(s);
    var box=$('lines');box.appendChild(d);
    while(box.children.length>120)box.removeChild(box.firstChild);
    box.scrollTop=box.scrollHeight;
  }
  function handle(ev){
    if(ev.type==='level'){
      var pct=Math.max(0,Math.min(100,(ev.db+80)/80*100));
      $('fill').style.width=pct+'%';$('fill').className=ev.speaking?'sp':'';
      $('db').textContent=ev.db.toFixed(1)+' dBFS';
      if(ev.gap==null){$('mfill').style.width='0';$('mfill').className='';$('mv').textContent='steadiness: waiting for audio';$('musState').textContent='';$('musState').className='tag'}
      else{
        $('mfill').style.width=Math.max(0,Math.min(100,(MAXG-ev.gap)/MAXG*100))+'%';
        $('mfill').className=ev.music?'on':'';
        $('mv').textContent='steadiness: '+(MAXG-ev.gap).toFixed(0)+' (quiet moments are '+ev.gap.toFixed(0)+' dB below the level)';
        $('musState').textContent=ev.music?'music detected':'no music';
        $('musState').className='tag'+(ev.music?' on':'');
      }
      if(ev.prob==null){$('pfill').style.width='0';$('pv').textContent='voice probability: off (loudness only)'}
      else{$('pfill').style.width=(ev.prob*100)+'%';$('pv').textContent='voice probability: '+ev.prob.toFixed(2)}
    }else if(ev.type==='dropped'){addDropped(ev)
    }else if(ev.type==='translation'){addEs(ev)
    }else if(ev.type==='state'){E=ev;renderState()}
    else if(ev.type==='partial'){$('partial').textContent='… '+ev.text}
    else if(ev.type==='final'){$('partial').textContent='';if(ev.text)addLine(ev)}
  }
  var es=new EventSource('events');
  es.onmessage=function(m){try{handle(JSON.parse(m.data))}catch(e){}};
  api('/api/state').then(applyState).catch(function(e){msg(e.message)});
  setInterval(function(){api('/api/state').then(function(s){E=s.engine;$('schedState').textContent=s.schedule_status;$('relayState').textContent='Public relay: '+s.relay_status;if(s.profiles&&document.activeElement!==$('profSel'))renderProfiles(s.profiles,s.profile);renderState()}).catch(function(){})},5000);
})();
</script>
</body>
</html>
"""
OPERATOR_HTML = OPERATOR_HTML.replace("__LATENCY__", app_settings.latency()).replace(
    "__LATENCY_ES__", app_settings.latency(spanish=True))


# --------------------------------------------------------------------------
# Startup
# --------------------------------------------------------------------------
def build(settings_path, fn_factory=None, source_factory=None, logpath=None,
          logo_path=None, vad_factory=None):
    settings = Settings(settings_path)
    pub_hub, op_hub = Hub(40), Hub(30)
    engine = Engine(settings, op_hub, pub_hub, fn_factory, source_factory, logpath,
                    vad_factory)
    return App(settings, engine, op_hub, pub_hub, logo_path)


def serve(app, viewer_addr, operator_addr):
    pub = ThreadingHTTPServer(viewer_addr, make_public_handler(app))
    op = ThreadingHTTPServer(operator_addr, make_operator_handler(app))
    for srv in (pub, op):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    app.engine.push_status()
    return pub, op


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def start_services(app):
    """The schedule, Planning Center and the public relay (used by server.py and the Mac app)."""
    app.planning.start_thread()
    app.scheduler.start_thread()
    app.lyrics.start_thread()
    app.updater.start_thread()
    connect_relay(app)
    app.words.start_thread()
    app.sharing.start_thread()
    app.log.start_thread()


def disconnect_relay(app):
    """This Mac's campus is gone: stop sending to the public relay."""
    if app.relay:
        app.relay.close()
        app.relay = None
    app.relay_url = ""


def connect_relay(app, folder=None):
    """Starts sending to the public relay in relay.json, or switches to it if it has changed."""
    try:
        cfg = push.load_config((folder or paths.data_dir()) / "relay.json")
        if cfg:
            if app.relay:
                app.relay.close()
            app.relay = push.Pusher(app, *cfg)
            app.relay.start_thread()
            app.relay_url = cfg[0].rstrip("/") + "/"
            app.words.wake.set()  # fetch this campus's shared words now
            app.sharing.wake.set()
            app.log.wake.set()
            print(f"  Public   : {cfg[0]}\n")
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"relay.json can't be used ({e}); captions stay on this network.", file=sys.stderr)


def shut_down(app):
    """Stops everything for quitting. Phones are cleared at once if they hold lines from these captions."""
    app.scheduler.close()
    app.planning.close()
    app.lyrics.close()
    clear = app.scheduler.lines_to_clear()
    app.engine.stop()
    app.log.close()
    if clear:
        app.pub_hub.publish({"type": "clear"})
        time.sleep(1.0)  # let it reach the phones and the public relay


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--viewer-port", type=int, default=8080)
    ap.add_argument("--operator-port", type=int, default=8081)
    ap.add_argument("--operator-host", default="0.0.0.0",
                    help="use 127.0.0.1 to allow the operator panel from this Mac only")
    ap.add_argument("--version", action="version",
                    version=f"server.py {__version__} (live.py {LIVE_VERSION})")
    ap.add_argument("--autostart", action="store_true")
    args = ap.parse_args()

    app = build(paths.prepare() / "settings.json")
    try:
        pub, op = serve(app, ("0.0.0.0", args.viewer_port),
                        (args.operator_host, args.operator_port))
    except OSError as e:
        sys.exit(f"Could not open a port ({e}). Is another copy already running?")
    ip = lan_ip()
    app.viewer_url = f"http://{ip}:{args.viewer_port}"
    print(f"\nLive captions server running.  (server.py {__version__}, live.py {LIVE_VERSION})")
    print(f"  Viewers  : http://{ip}:{args.viewer_port}")
    print(f"  Operator : http://{ip}:{args.operator_port}   user: operator   PIN: {app.pin}")
    print("  Ctrl-C to quit.\n")
    if args.autostart:
        app.engine.start(True)
    start_services(app)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down ...")
        shut_down(app)
        pub.shutdown()
        op.shutdown()


if __name__ == "__main__":
    main()
