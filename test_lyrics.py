#!/usr/bin/env python3
"""AbleSet lyrics: reading OSC, when lyrics take over from captions, and what reaches phones."""
import socket
import tempfile
import threading
import time
from pathlib import Path

import lyrics
import server

# OSC, including a bundle, and rubbish
msg = lyrics.encode("/lyrics/1-line/current", "first made up line")
assert lyrics.decode(msg) == [("/lyrics/1-line/current", ["first made up line"])]
bundle = b"#bundle\0" + b"\0" * 8 + b"".join(len(m).to_bytes(4, "big") + m
                                             for m in (msg, lyrics.encode("/global/isPlaying", 1)))
assert [a for a, _ in lyrics.decode(bundle)] == ["/lyrics/1-line/current", "/global/isPlaying"]
assert lyrics.decode(b"junk") == [] and lyrics.decode(msg[:30]) in ([], lyrics.decode(msg[:30]))

assert lyrics.clean("[blue] **Plain** [G]words [D/F#]here") == "Plain words here"
assert lyrics.clean("![art](x.png)") == "" and lyrics.clean("[Am] [G]") == "" and lyrics.clean("...") == ""
assert lyrics.pick_track(["2-line", "1-line"]) == "1-line"
assert lyrics.pick_track(["2-line", "1-line"], "2-line") == "2-line" and lyrics.pick_track([]) == ""

tmp = Path(tempfile.mkdtemp())
app = server.build(tmp / "settings.json", lambda *a: (lambda audio: ""), None, tmp / "log.jsonl")
eng, ly = app.engine, app.lyrics
now = [100.0]
ly.clock = lambda: now[0]
feed = app.pub_hub.subscribe()


def got():
    out = []
    while not feed.empty():
        e = feed.get()
        if e["type"] in ("final", "translation"):
            out.append((e["type"], e["text"]))
    return out


def send(line=None, playing=None, track="1-line"):
    if line is not None:
        ly.message(f"/lyrics/{track}/current", [line])
    if playing is not None:
        ly.message("/global/isPlaying", [int(playing)])
    ly.tick()


app.s.update({"lyrics_host": "playback.local"})
eng.state = "running"
send("made up line one", playing=False)
assert not eng.lyrics_on and got() == []                # a stopped song shows nothing
send(playing=True)
assert eng.lyrics_on and got() == [("final", "made up line one")]
send("two line version", track="2-line")
send()
assert got() == []                                      # other track, and no repeats
cfg = server.Cfg(app.s.d, eng.lyric_state)
assert cfg.lyrics == "line" and not cfg.paused           # captions step aside, phones see no mute
eng._emit({"type": "partial", "text": "a late guess", "id": 1, "lag": 0.1})
assert got() == []
send("")                                                # gap between lines: held briefly
assert eng.lyrics_on and cfg.lyrics == "gap"
now[0] += lyrics.HOLD + 0.1
send(playing=True)
assert not eng.lyrics_on and cfg.lyrics is None          # then captions come back
send("made up line one")
assert got() == [("final", "made up line one")]
send(playing=False)
assert not eng.lyrics_on                                # stopping ends it at once
send("made up line two", playing=True)
got()
now[0] += lyrics.LOST + 1
ly.tick()
assert not eng.lyrics_on                                # AbleSet gone: captions

# the first lyric waits for the sentence said before the song, so nothing lands under it
import threading
import time
import types

import live
import numpy as np

send(playing=False)
got()
release = threading.Event()


def slow(audio):
    release.wait(5)
    return "the last thing said"


eng.tx = live.Transcriber(slow, eng._emit)
eng.tx.submit_final(7, np.zeros(live.SR, dtype=np.float32))   # still being transcribed
send("held first line", playing=True)
eng.tx.submit_mark(eng.lyrics_taken)                          # what live.run does as the song starts
send()
assert eng.lyrics_on and got() == []
release.set()
eng.tx.wait_idle()
send()
assert got() == [("final", "the last thing said"), ("final", "held first line")]
send(playing=False)
send("stuck first line", playing=True)                        # never confirmed: do not wait for ever
assert got() == []
eng._song_t -= server.LYRIC_WAIT
send()
assert got() == [("final", "stuck first line")]
eng.tx.close()
eng.tx = None

app.s.update({"paused": True})
send("muted line", playing=True)
assert got() == []                                      # muted: nothing
app.s.update({"paused": False, "publish": False})
send("hidden line")
assert got() == []
app.s.update({"publish": True, "translate": list(server.translate.BACKENDS)[0]})
send("spanish viewers line")
assert got() == [("final", "spanish viewers line"), ("translation", "spanish viewers line")]

# a Spanish lyrics track
assert lyrics.pick_spanish(["1-line", "spanish"]) == "spanish" and lyrics.pick_spanish(["1-line", "2-line"]) == ""
assert lyrics.pick_spanish(["español", "es-2-line", "es-1-line"]) == "es-1-line"
assert lyrics.pick_track(["es-1-line", "2-line"]) == "2-line"            # never the English choice
assert lyrics.pick_spanish(["1-line", "otro"], "otro") == "otro"
es = lyrics.Lyrics(app.s, eng, clock=lambda: now[0])
es.message("/global/isPlaying", [1])
es.message("/lyrics/1-line/current", ["english one"])
es.message("/lyrics/spanish/current", ["[C]español uno"])
es.tick()
assert got() == []                       # a moment for the pair to arrive
now[0] += lyrics.PAIR + 0.01
es.tick()
assert got() == [("final", "english one"), ("translation", "español uno")]
es.message("/lyrics/1-line/current", ["english two"])   # its Spanish is late
es.tick()
now[0] += lyrics.PAIR + 0.01
es.tick()
got()
es.message("/lyrics/spanish/current", ["español dos"])
es.tick()
assert got() == [("translation", "español dos")]
es.message("/lyrics/1-line/current", ["english three"])
es.message("/lyrics/spanish/current", [""])             # no Spanish for this line
es.tick()
now[0] += lyrics.PAIR + 0.01
es.tick()
assert got() == [("final", "english three"), ("translation", "english three")]
assert es.status()["track_es"] == "spanish" and "switch" not in es.status()["note_es"]
app.s.update({"translate": "off"})
assert "switch" in es.status()["note_es"]
es.message("/global/isPlaying", [0])
es.tick()
eng.state = "stopped"
send("rehearsal line")
assert got() == []                                      # not captioning: nothing goes out
assert "line" not in (tmp / "log.jsonl").read_text()    # lyrics are never logged

# the 2-line track heard first must not slip out before the 1-line one is known
eng.state = "running"
early = lyrics.Lyrics(app.s, eng, clock=lambda: now[0])
early.message("/global/isPlaying", [1])
early.message("/lyrics/2-line/current", ["two line words"])
early.tick()
assert got() == []
early.message("/lyrics/1-line/current", ["one line words"])
early.tick()
assert [t for k, t in got() if k == "final"] == ["one line words"]
early.message("/global/isPlaying", [0])
early.tick()

# over the network, with a stand-in AbleSet
ableset = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
ableset.bind(("127.0.0.1", 0))
ableset.settimeout(5)
ly = lyrics.Lyrics(app.s, eng)
app.s.update({"lyrics_host": "127.0.0.1"})
eng.state = "running"
t = threading.Thread(target=ly.run_forever, args=(0, ableset.getsockname()[1]), daemon=True)
t.start()
packet, mac = ableset.recvfrom(1024)
address, args = lyrics.decode(packet)[0]
assert address == "/subscribe" and args == [mac[1], "SundayBridge"]
assert lyrics.decode(ableset.recvfrom(1024)[0])[0][0] == "/getValues"
ableset.sendto(lyrics.encode("/global/isPlaying", 1), ("127.0.0.1", mac[1]))
ableset.sendto(lyrics.encode("/lyrics/1-line/current", "[C]over the wire"), ("127.0.0.1", mac[1]))
time.sleep(0.8)
assert got() == [("final", "over the wire")] and ly.status()["note"] == "Connected"
assert ly.status()["tracks"] == ["1-line"] and ly.status()["live"]
ly.close()
t.join(5)
assert lyrics.decode(ableset.recvfrom(1024)[0])[0][0] == "/unsubscribe"
print("lyrics ok")

# a saved track name: capitals, spacing and "+LYRICS" don't matter
import lyrics as _ly
have = ["1 line +LYRICS", "Spanish +LYRICS", "Letras ES"]
assert _ly.pick_track(have, "spanish") == "Spanish +LYRICS"
assert _ly.pick_spanish(have, "letras  es") == "Letras ES"
assert _ly.pick_track(have, "1 Line") == "1 line +LYRICS"
assert _ly.pick_track(have, "Choir") == "Choir"  # not sent yet: wait for exactly that one
print("saved track names ok")

# switched off from the dashboard: still listening, captions carry on
class _Engine:
    lyric_line, said = False, []

    def set_lyrics(self, on):
        self.said.append(on)


class _Settings:
    d = {"lyrics_host": "x", "lyrics_track": "", "lyrics_track_es": "", "lyrics_on": False}


quiet = _ly.Lyrics(_Settings(), _Engine(), clock=lambda: 100.0)
quiet.message("/lyrics/1 line/current", ["words"])
quiet.message("/global/isPlaying", [1])
quiet.tick()
assert not quiet.live and not quiet.engine.said and not quiet.engine.lyric_line and quiet.connected()
print("lyrics switch ok")
