#!/usr/bin/env python3
"""
Song lyrics from AbleSet (Standard or Pro), over OSC on this network.

While a lyric line is up and the song is playing, the line is shown on phones like a caption and
transcription stops. Otherwise captions carry on as usual. Lyrics are never written to the log.

To see what your AbleSet actually sends (use a rehearsal):  python lyrics.py ABLESET-ADDRESS
"""
import re
import socket
import struct
import sys
import threading
import time

ABLESET_PORT = 39051
LISTEN_PORT = 39055
PAIR = 0.25     # wait this long for the Spanish line that goes with a new one
SETTLE = 1.0    # at first, how long to wait to hear of a "1 line" track
HOLD = 2.0      # seconds a gap between lines may last before captions come back
LOST = 6.0      # AbleSet sends a heartbeat every 2 s; this long without anything means it is gone


# ---- OSC: just enough of it ----------------------------------------------------------------
def _pad(b):
    return b + b"\0" * (4 - len(b) % 4)


def encode(address, *args):
    tags, data = ",", b""
    for a in args:
        if isinstance(a, int):
            tags, data = tags + "i", data + struct.pack(">i", a)
        else:
            tags, data = tags + "s", data + _pad(str(a).encode("utf-8"))
    return _pad(address.encode()) + _pad(tags.encode()) + data


def _string(b, i):
    end = b.index(b"\0", i)
    return b[i:end].decode("utf-8", "replace"), (end + 4) // 4 * 4


def decode(packet):
    """[(address, [args])] from one packet or bundle. Anything unreadable gives nothing."""
    try:
        if packet.startswith(b"#bundle\0"):
            out, i = [], 16
            while i + 4 <= len(packet):
                size = struct.unpack(">i", packet[i:i + 4])[0]
                if size <= 0:
                    break
                out += decode(packet[i + 4:i + 4 + size])
                i += 4 + size
            return out
        address, i = _string(packet, 0)
        if not address.startswith("/"):
            return []
        args = []
        if i < len(packet):
            tags, i = _string(packet, i)
            for t in tags[1:]:
                if t in "if":
                    args.append(struct.unpack(">" + t, packet[i:i + 4])[0])
                    i += 4
                elif t in "hd":
                    args.append(struct.unpack(">" + ("q" if t == "h" else "d"), packet[i:i + 8])[0])
                    i += 8
                elif t in "sS":
                    s, i = _string(packet, i)
                    args.append(s)
                elif t in "TFN":
                    args.append({"T": True, "F": False, "N": None}[t])
                else:
                    break
        return [(address, args)]
    except (ValueError, struct.error, RecursionError):
        return []


def clean(text):
    """Plain text: no chords, colours, images, bold or other styling."""
    text = str(text or "").replace("\\n", " ")
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)   # images
    text = re.sub(r"\[[^\]]*\]", "", text)             # [chords] and [colour]
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"\*\*|__|[*`]", "", text)
    text = " ".join(text.split())
    return text if re.search(r"\w", text) else ""


def is_one_line(track):
    return bool(re.search(r"(^|-)(1|one)(-|line|$)", track))


def is_spanish(track):
    return bool(re.search(r"spanish|espa[nñ]ol|(^|-)es(-|$)", track))


def find_track(tracks, wanted):
    """The track a saved name means: changed capitals, spacing or "+LYRICS" don't lose it."""
    def plain(name):
        return " ".join(name.lower().replace("+lyrics", "").split())
    if wanted in tracks:
        return wanted
    return next((t for t in sorted(tracks) if plain(t) == plain(wanted)), wanted)


def pick_spanish(tracks, wanted=""):
    """The chosen Spanish track, or on its own one named Spanish, Español or ES."""
    if wanted:
        return find_track(tracks, wanted)
    found = sorted((t for t in tracks if is_spanish(t)), key=lambda t: (not is_one_line(t), t))
    return found[0] if found else ""


def pick_track(tracks, wanted=""):
    """The chosen track, or on its own the "1 line" one."""
    if wanted:
        return find_track(tracks, wanted)
    rest = sorted(t for t in tracks if not is_spanish(t))
    ones = [t for t in rest if is_one_line(t)]
    return (ones or rest or [""])[0]


class Lyrics:
    def __init__(self, settings, engine, clock=time.monotonic):
        self.s, self.engine, self.clock = settings, engine, clock
        self.lines = {}       # track -> current line
        self.since = None     # when the first track was heard
        self.playing = False
        self.heard = None     # when AbleSet last sent anything
        self.stranger = ""    # another address that is sending, if the one in settings is silent
        self.shown = ""       # the line last put on screen
        self.shown_es, self.seq = "", 0  # its Spanish, and the number phones know it by
        self.waiting = ("", 0.0)         # a new line waiting for its Spanish
        self.up_at = None     # when a line was last up
        self.live = False
        self.error = ""
        self._quit = threading.Event()

    # ---- what arrives ----------------------------------------------------------------------
    def message(self, address, args):
        self.heard = self.clock()
        m = re.fullmatch(r"/lyrics/([^/]+)/current", address)
        if m:
            if not self.lines:
                self.since = self.clock()
            self.lines[m.group(1)] = clean(args[0] if args else "")
        elif address == "/global/isPlaying" and args:
            self.playing = bool(args[0])

    def connected(self):
        return self.heard is not None and self.clock() - self.heard < LOST

    def track(self):
        return pick_track(self.lines, self.s.d.get("lyrics_track", ""))

    def track_es(self):
        track = pick_spanish(self.lines, self.s.d.get("lyrics_track_es", ""))
        return "" if track == self.track() else track

    def tick(self):
        now = self.clock()
        up = (self.connected() and self.playing and bool(self.s.d.get("lyrics_host"))
              and self.s.d.get("lyrics_on", True))  # switched off: keep listening, show captions
        track = self.track()
        line = self.lines.get(track, "") if up else ""
        # picking on its own: give a "1 line" track a moment to be heard before showing another
        if line and not self.s.d.get("lyrics_track") and not is_one_line(track) and now - self.since < SETTLE:
            line = ""
        if line:
            self.up_at = now
        live = bool(line) or bool(up and self.up_at is not None and now - self.up_at < HOLD)
        self.engine.lyric_line = bool(line)
        if live != self.live:
            self.live = live
            self.engine.set_lyrics(live)
        if not live:
            self.shown, self.waiting = "", ("", 0.0)
            return
        if not line:
            return
        track_es = self.track_es()
        es = self.lines.get(track_es, "")
        if line != self.shown:
            if track_es:
                if self.waiting[0] != line:
                    self.waiting = (line, now)
                if now - self.waiting[1] < PAIR:
                    return
            seq = self.engine.show_lyric(line, es)  # None while muted or not captioning
            if seq is not None:
                self.shown, self.shown_es, self.seq = line, es, seq
        elif es and es != self.shown_es:  # the Spanish came late: put it right
            self.engine.show_spanish(self.seq, es)
            self.shown_es = es

    def status(self):
        host = self.s.d.get("lyrics_host", "")
        if not host:
            note = "Off"
        elif self.error:
            note = self.error
        elif self.connected():
            note = "Connected" + ("" if self.lines else ", no lyrics heard yet")
        elif self.stranger:
            note = f"Nothing from {host}, but {self.stranger} is sending. Use that address?"
        else:
            note = "Waiting for AbleSet"
        track_es = self.track_es()
        note_es = "Phones set to Spanish see this track"
        if not track_es:
            note_es = "No Spanish track found: Spanish phones see the English line"
        elif self.s.d.get("translate", "off") == "off":
            note_es = "Turn on Spanish translation under Advanced settings, or phones have no Spanish switch"
        return {"on": bool(host), "connected": self.connected(), "live": self.live, "note": note,
                "tracks": sorted(self.lines), "track": self.track(), "track_es": track_es, "note_es": note_es}

    # ---- the network -----------------------------------------------------------------------
    def run_forever(self, port=LISTEN_PORT, ableset_port=ABLESET_PORT):
        sock, host, address, asked = None, "", "", None
        while not self._quit.is_set():
            try:
                want = self.s.d.get("lyrics_host", "").strip()
                if want != host:
                    host, address, asked = want, "", None
                    self.lines, self.playing, self.heard, self.stranger, self.error = {}, False, None, "", ""
                if not host:
                    self.tick()
                    self._quit.wait(0.5)
                    continue
                if sock is None:
                    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    sock.bind(("0.0.0.0", port))
                    sock.settimeout(0.2)
                    port = sock.getsockname()[1]
                now = self.clock()
                # ask at the start, and again whenever AbleSet goes quiet (it may have restarted)
                if not self.connected() and (asked is None or now - asked > LOST):
                    asked = now
                    address = socket.gethostbyname(host)
                    sock.sendto(encode("/subscribe", port, "SundayBridge"), (address, ableset_port))
                    sock.sendto(encode("/getValues"), (address, ableset_port))
                    self.error = ""
                try:
                    packet, sender = sock.recvfrom(65535)
                except socket.timeout:
                    packet = None
                if packet:
                    # only the computer named in settings may put words on the screen
                    if sender[0] == address:
                        for message in decode(packet):
                            self.message(*message)
                    else:
                        self.stranger = sender[0]
                self.tick()
            except socket.gaierror:
                self.error = f"Can't find a computer called {host}"
                self.tick()
                self._quit.wait(2)
            except Exception as e:  # noqa: BLE001  (captions must carry on whatever happens here)
                self.error = f"Lyrics problem: {e}"
                print(f"[lyrics] {type(e).__name__}: {e}", file=sys.stderr)
                self.tick()
                self._quit.wait(2)
        if sock:
            try:
                sock.sendto(encode("/unsubscribe"), (address, ableset_port))
            except OSError:
                pass
            sock.close()

    def start_thread(self):
        threading.Thread(target=self.run_forever, daemon=True).start()

    def close(self):
        self._quit.set()


def watch(host):
    """Print what AbleSet sends. Uses its own port, so SundayBridge can stay open."""
    address = socket.gethostbyname(host)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", LISTEN_PORT + 1))
    sock.sendto(encode("/subscribe", LISTEN_PORT + 1, "SundayBridge check"), (address, ABLESET_PORT))
    sock.sendto(encode("/getValues"), (address, ABLESET_PORT))
    print(f"Listening to {address}. Press play in AbleSet. Ctrl-C to stop.")
    start = time.monotonic()
    try:
        while True:
            for a, args in decode(sock.recvfrom(65535)[0]):
                if a.startswith("/lyrics/") or a == "/global/isPlaying":
                    print(f"{time.monotonic() - start:7.1f}s  {a}  {args}")
    except KeyboardInterrupt:
        sock.sendto(encode("/unsubscribe"), (address, ABLESET_PORT))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    watch(sys.argv[1])
