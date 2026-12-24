# Church live transcription: Phase 1 (offline benchmark)

## Setup (on the Mac mini)

```bash
brew install ffmpeg
python3 -m venv .venv && source .venv/bin/activate
pip install mlx-whisper jiwer
```

## Run

Pick a 5-minute stretch of the sermon (not worship music), e.g. starting at 10:00:

```bash
python bench.py service.wav --start 600 --duration 300
```

Run it twice: the first run downloads models and is slower.
Models are cached in ~/.cache/huggingface.

## Optional: measure accuracy

1. Open out/whisper-large-v3-turbo.txt (the best model's output).
2. Correct it by hand while listening to the same 5 minutes.
3. Save as ref.txt and rerun with `--reference ref.txt`.

## What to report back

- The results table (time, RTF, WER if you made a reference)
- Which model's transcript read best
- Words it got wrong (names, scripture books, terms)
- Mac mini memory pressure (Activity Monitor) during the large model run

## What the numbers mean

- RTF (real-time factor) = processing time / audio length.
  Live use needs this well under 1.0, ideally under 0.5, so there is headroom
  for translation and the web server running at the same time.
- On the 8 GB M1, expect the large model to be tight. If it is slow or swaps,
  small is the likely fallback until the M4 arrives.

## Phase 4: Spanish translation

Whisper only translates *into* English, so each finished English sentence is
translated by a second, local model. Two backends are included so you can
compare them on your own sermons:

| backend | install | size | character |
|---|---|---|---|
| `marian` (Helsinki-NLP/opus-mt-en-es) | `pip install transformers sentencepiece torch` | ~300 MB | very fast, literal |
| `llm` (MLX, default Qwen2.5-7B-Instruct 4-bit) | `pip install mlx-lm` | ~4.5 GB | slower, more natural, follows a glossary |

On an 8 GB Mac use a 3B model for `llm`:
`--llm-model mlx-community/Qwen2.5-3B-Instruct-4bit`.
(If a model repo name fails to download, check it on huggingface.co/mlx-community.)

### 1. Compare them

```bash
python bench_translate.py                      # 12 built-in sermon-style sentences
python bench_translate.py --from-log --n 40    # your real sentences from the service logs
```

It prints each sentence with both Spanish versions and the time each took, then
the average and slowest time per sentence. Aim for an average well under 1 s.
Run it twice (the first run downloads). Have a Spanish speaker read the output,
especially scripture phrases, names, and half-finished sentences.

### 2. Use it live

In the operator panel, open **Spanish translation**, choose the translator, add
a glossary (`Romans => Romanos`), then press Stop and Start (the translator
loads with the models). Viewers get an **Español / English** button. Spanish
appears a moment after the English; until then they see the English dimmed.
If translation can't load, captions continue in English and the operator
panel shows why.

Only finished sentences are translated (not the live preview). Spanish viewers
see "…" while the preview is running.

### Shorter lines and smoother Spanish

- **Line length:** lower *Longest sentence before a forced cut* (try 7 to 8 s) in
  the operator panel. At the limit the cut waits for a real pause, meaning two quiet
  0.1 s chunks in a row within the last *Forced cut looks back* seconds (default
  2.5). If there is none yet it keeps listening for up to *Wait up to this long past
  the limit* (default 2 s, so lines can run that much longer than the limit) and only
  then cuts at the single quietest chunk. One quiet chunk alone is not a pause: the
  closure of a consonant ("Testa|ment") looks the same, and a cut there clips the
  word. The audio after the cut starts the next line.
- **Continuing lines:** a line that comes from a forced cut is marked as continuing
  the one above (`"cont": true` in the captions log); a line that starts in lower
  case or with "..." counts too. The Spanish then follows the whole sentence: the
  continuing line is hidden in Spanish mode and the Spanish above it is
  retranslated from the full sentence (the seam is cleaned up: Whisper's full stop
  or "..." is dropped and a joining word like "Of" loses its capital). English
  lines stay short. A sentence is joined from at most 3 lines and 60 words. Turn
  this off with *Retranslate the whole sentence when a line continues*.
- `python bench_translate.py --from-log --group` shows what the translators produce
  for whole sentences.

### Lines of context for Whisper (live 1.9.17, server 1.67.0)

After the vocabulary hint, Whisper is given the last finished lines (after your *Always correct* rules, but
never *Text cleanup*), so it knows how a sentence began and which names are in play. *Lines of context* sets how
many: 1 is only the line before, up to 4, 0 = off. It applies from the next line. Lines more than 30 s old are left
out, one line gives at most 30 words, several at most 60, and a restart starts empty. It replaces the earlier
*Context words from the previous line*, which never reached past one line.
Español has its own setting, *Lines of context for Español* (0 to 3, usually 3): the earlier sentences, with their
Spanish, that the LLM translator is given. Marian uses none.
If a line starts by repeating five or more words of the context (Whisper
sometimes copies it), that line is transcribed again without context and the
second result is used; the copied version is listed under *Filtered out*. A line
the speaker really repeated comes out the same both ways.

Whisper sometimes writes "Thank you." over a quiet ending (it learned that from
subtitled video). A short piece of text (4 words or fewer) whose own stretch of
audio is silent is dropped and listed under *Filtered out* as "no sound under this
text"; no audio is cut, so soft last words are safe. Untick *Drop short text that
has no sound under it* (or use `--keep-silent-text` with `live.py`) to turn it off.

To measure whether it helps on your own recording:

```bash
python bench_cuts.py service.wav --start 600 --duration 300 --context-lines 0 1 3
python bench_cuts.py service.wav --start 600 --duration 300 --reference ref.txt   # best
```

It replays the clip through the same cutting and filtering as the live captions
using your `settings.json`, once per setting, and prints the word error rate.
Without `--reference` it compares against one Whisper run over the whole clip.
Read `out/cuts-ctx0.txt` against `out/cuts-ctx1.txt` too: a context can make
Whisper repeat a line, which a number won't show.

`python test_translation_flow.py` and `python test_live_cut.py` check the
plumbing and the quiet-moment cut without any model.

## Weekly schedule (server 1.23.0)

On the operator page, add days with start and stop times, press *Save schedule*, and tick *Start and
stop captions at these times*. Times use the Mac's clock; start a few minutes early so the models can load. If captions stop
with an error during a scheduled time (including a live input that goes quiet for 10 s, meaning no
data at all, not a quiet room), they are started again about 30 s later. Pressing Stop keeps them off
until the next scheduled time.

The schedule only works while the Mac is on and `server.py` is running. To keep it running:

```bash
python autostart_mac.py install    # inside the .venv; starts at login, restarts if it quits
```

Also set the Mac to log in automatically (not available with FileVault on) and to start up after a
power failure (System Settings, Energy). Before relying on it:

- Restart the Mac and check the operator page loads without opening Terminal.
- Run one scheduled start and confirm the input level meter moves. macOS may refuse microphone
  access to a program started this way, which looks like silence rather than an error.
- Unplug or quit the audio source during a scheduled time and check captions come back.

`python test_schedule.py` checks the schedule without a model.

## Public relay on DigitalOcean (server 1.25.0)

One droplet serves every campus. Each campus Mac sends its caption feed over HTTPS to its own
address, and phones open `https://DOMAIN/CAMPUS/`. Nothing connects in to the Macs, so the routers
need no open ports, and the operator panels are never public.

First time on DigitalOcean? The step-by-step guide is in the app: Public link and relay, **Setup guide**
(its text is in `guide.py`). In short:

1. Create an Ubuntu 24.04 droplet used only for this, with your SSH key.
2. Point a domain name (for example `captions.yourchurch.org`) at its IP address with an A record.
3. On a campus Mac, in this folder: `python deploy_relay.py root@DROPLET_IP DOMAIN CAMPUS`
   (CAMPUS is lower-case, for example `north`).
4. Restart `server.py`. The operator page (Viewer page card) should say *Public relay: connected*.

**Another campus**, now or later, is step 3 again with a new name. Either run it on that campus's Mac
(its SSH key must be allowed on the droplet), or run it on your own Mac with `--other-mac` and copy
the `relay-CAMPUS.json` it writes to that Mac as `relay.json`. Never give two Macs the same file.
`--remove` takes a campus off.

Any run of the script updates and restarts the relays for all campuses, so `git pull` first and avoid
service times. If the domain changes, run it again for every campus.

**Alerts:** in DigitalOcean, create an Uptime check per campus on `https://DOMAIN/CAMPUS/mac-health`
with a downtime alert by email or Slack. It fails when that Mac has not been heard from for a minute,
or when captions are scheduled but have not run for three minutes.

`python test_planning.py` checks Planning Center against a stand-in.

## Website for every campus (server 1.70.0)

`monitor.py` runs on the same droplet, at its own address, and shows every campus in one place: the dashboard
with live captions, the schedule with names and vocabulary, past services with View and Download, viewers by
campus and combined, and each Mac's settings. It is read only. If it stops, captions carry on.

1. Update SundayBridge on each campus Mac. An older one still shows as connected and counted, but not its
   schedule, vocabulary or settings.
2. Choose its address, for example `monitor.captions.yourchurch.org`, and point it at the droplet with an A
   record. An `sslip.io` address needs nothing: put `monitor.` in front of it.
3. In Settings, Campuses, press **Set up the website** and follow it. An Organization Administrator registers it
   in Planning Center as its own OAuth application, with the callback address shown there. Do this outside
   service times: it restarts every campus's relay.
4. Press **Open and sign in**. Whoever uses that link becomes the owner. It works once, for a day.
5. Add people under Settings, Sign-ins. They are looked up in Planning Center People, so the owner's account
   needs access to it.

To take the website off again, run `ssh root@DROPLET_IP bash /opt/captions-before/undo.sh`. It puts back the code,
relay settings and Caddy settings that were there before step 3, and restarts every campus. Step 3 saves that copy
the first time it runs.

**Update the website**, beside it, puts this app's version of the website on the server. It asks for nothing and restarts
no campus. (`update_website.sh` does the same from Terminal.)

Running step 3 again with a new Client ID and Secret replaces the registration and gives a new owner's link; people already
added stay. Left blank, the saved ones are kept. Always
use an up-to-date SundayBridge to set up a campus, or the server goes back to older code without the website.

The relays give their information only to a program on the droplet with the read-only key in
`/etc/captions-monitor`, never through the public address. Who may sign in is in
`/var/lib/captions-monitor/people.json`.

`python test_monitor.py` checks it against made-up campuses, and `python test_monitor.py --look` shows it with
them at `http://127.0.0.1:8090` (add `--drop` for a campus that has lost its connection).

`python test_relay.py` checks the Mac-to-relay path and the campus setup on one computer.

## Planning Center (server 1.26.0)

Captions can be scheduled from the service times in Planning Center Services. The app only reads.

1. In Planning Center's developer page, register an OAuth application with the redirect address
   `http://localhost:8081/pco/callback`. Sign-in uses PKCE, so only the **Client ID** is needed.
2. On each campus Mac, open the operator page **on that Mac** (`http://localhost:8081`), paste the
   Client ID, press **Connect** and sign in.
3. **Add service type or folder.** A folder takes in every service type inside it, now and later.
4. Tick *Start and stop captions at these times*.

Plan times of type "service" are used (rehearsals are not), starting and stopping the chosen minutes
before and after. A one-off plan with no service time uses all its times. Times are read again every
3 hours and saved on the Mac, so an internet outage does not cancel a service. *Skip* leaves one
time out. A one-off plan that has been deleted in Planning Center is skipped with a warning until you remove
it from the list; the rest keep refreshing. Weekly times added by hand work alongside these.

### Names for captions (server 1.27.0)

On the operator page's Planning Center card, **Add person** lists who is scheduled on the current or
next plan. Pick up to five per service time; with several services you are asked which ones the
person is on. Their names are added to the transcription hint so they are spelled right more often
(not always: use Corrections for a name that stays wrong). The positions you pick are remembered per
service type and time and filled in on later plans, so check the pills when someone new is
scheduled. People you add or remove for one service stay that way if its time changes in Planning
Center. Removing a person affects that plan only; **Forget** stops a position being filled in.

## SundayBridge, the Mac app (server 1.28.0)

The same server with a menu bar icon and its own window. In the project folder, inside `.venv`:

    pip install pyobjc-framework-Cocoa pyobjc-framework-WebKit
    python autostart_mac.py uninstall     # only if you installed it before
    python sundaybridge.py

- Menu bar icon: filled circle is live, ring is ready, triangle is a problem.
- Closing the window keeps captions running. Quit from the menu bar; it asks first while live.
- The dashboard shows Spanish beside the English when translation is on. Stop is there only for captions
  started by hand; scheduled captions end on their own.
- Finished captions, their Spanish and anything filtered out are logged for each service (see Services,
  below). Song lyrics are not logged.
- "Start at login" is in the menu bar and takes effect at the next login.
- Operator controls work on this Mac only. To use the operator page from another computer, run
  `server.py` instead.
- The window has Dashboard and Schedule, and a gear menu for Settings: Appearance, Public link and
  relay, Audio, Lyrics, Planning Center, Schedule, Advanced settings, About, and Quit. Everything
  on the operator page can be set there.
- "Check for updates" (About) asks GitHub through this Mac's own Git sign-in, the one `git pull`
  uses, so no extra key is needed. It only looks; update with `git pull`.
- The viewer page phones see is unchanged and is still called Live Captions.

`deploy_relay.py` now asks you to type the campus name before it reuses a campus that exists for
another Mac, changes the server's domain, or removes a campus. To add `app_page.py` to the relay,
run `deploy_relay.py` again outside service times.
(Server 1.35.0 added `app_settings.py` and `updates.py`; the next deploy copies them.)

**Set up this campus** (Settings, Public link and relay) does what `deploy_relay.py` does:
it looks at the droplet, shows what the run could break, asks for the campus name to be typed when
something could, and then sets it up. It uses this Mac's SSH key and never asks for a password.
Under **Other options** it can instead make `relay-CAMPUS.json` for another Mac; on that Mac choose
"Use a campus file on this Mac", also under Other options.
It will not run while captions are live. Removing a campus is still done with `deploy_relay.py`.
**SSH key** beside it uses or creates this Mac's key, gives the one line to paste in the droplet's
console, and tests the connection (server 1.38.0).

## Where the data is (server 1.52.0)

On a Mac, `settings.json`, `relay.json`, the pictures, `pco_times.json` and the `services` folder are in
`~/Library/Application Support/SundayBridge`. The first start copies them there from the project folder
and leaves the originals alone. Where this file says they are beside the code, look there instead;
a `relay-CAMPUS.json` written for another Mac is there too.

## Services: caption logs and viewers (server 1.65.0)

**Past**, beside Upcoming on the Schedule page, lists each service with its captions, Español and viewers
in place of what is coming up. View opens the captions; Download saves English, Español or both as text.

- One Planning Center service time is one log, even when captions run on between two services. A weekly
  time is one log, and so is each run started by hand.
- Phones are counted every 15 seconds. For a Planning Center service only the time from its start to its
  end counts. Nothing is counted while the public link is down.
- **Show custom vocabulary**, in View, lists what that service had to help with spelling: the people picked
  from Planning Center, the weekend's words (manuscript words included) and the general vocabulary. A name or
  word taken off during the service stays listed.
- The settings a service began with, and each change during it with its time, are kept in its `ID.json` under
  `settings`. The app does not show them. PIN, account ids, addresses and the schedule are left out.
- Averages by campus and combined are worked out (`averages` in `service_log.py`) but not shown in the app:
  they are meant for the monitoring website. Per service is the average of the services' averages. Per week
  adds up the services from Monday to Sunday, and combined adds up every campus. Someone at two services
  counts twice. A week is averaged once it is over. Captions started by hand are listed but not averaged.
- The files are in the data folder's `services` folder. `transcript.jsonl`, the single log used before, is
  no longer added to; it is split up once and listed as "Earlier captions", without viewer numbers.

**For the website:** a Mac sends each finished service to its own relay with its campus key, without the
filtered-out text. The relay keeps it in `/var/lib/captions-relay/CAMPUS` on the droplet (`ID.json` for the
service and its viewers minute by minute, `ID.captions.json` for the captions), which only root can read;
no web page shows it yet. The app shows only its own campus. This needs
**Set up this campus** once, outside every campus's services; services logged before that are sent then.
Removing a campus leaves its logs on the droplet.

## The packaged app (unsigned test build)

To make a release: Actions, **Build SundayBridge app**, **Run workflow** on `main`. When it finishes,
download **SundayBridge.zip** from the repository's Releases page. Each version
in `server.py` can be released once. It needs an Apple silicon Mac with macOS 15 or later.

1. On a Mac that already runs captions from this folder, first `git pull` and run `python sundaybridge.py`
   once (this moves the data), then quit it.
2. Unzip until you have `SundayBridge.app` and move it to Applications.
3. Open it. macOS blocks it because it is unsigned: System Settings, Privacy & Security, **Open Anyway**.
4. Allow the microphone. A new build may ask again.
5. To have it start at login, tick **Start at login** (this replaces the project folder's entry).

Its log is `server.log` in the data folder. Replaying a recording still needs `brew install ffmpeg`.
### Updating (server 1.55.0)

The app looks at this repository's Releases page when it opens and every few hours, so **the repository
has to be public**. When there is a newer version it asks; the same button is under Settings, About.
**Update** downloads it, checks it, replaces the app and opens it again. It is refused while captions are
live or due within 30 minutes. The app is unsigned, so macOS may ask for the microphone or the network
again: stay at the Mac until it is back. If an update does not open, download the zip from the Releases
page and replace the app by hand.

A copy older than 1.55.0 has no Update button: replace it by hand once.

### Test builds (server 1.61.0)

To try a change without it reaching the service Macs, use a separate test Mac (or a second user account).

1. Actions, **Build SundayBridge app**, **Run workflow**: pick the branch to try and tick **Test build**.
   It publishes `v<version>-test.<run number>` on the Releases page, marked TEST BUILD.
2. On the test Mac, install that zip by hand once, the same way as above.
3. From then on that Mac is offered every newer test build, from any branch, through the usual Update button.
   It is also offered a regular release when one is newer, and installing it puts the Mac back on regular
   releases. To leave test builds sooner, install a regular release by hand.

Service Macs are never offered a test build, and test builds don't use up a version number, so the next
regular release can still be published from `main`. Delete old test releases on the Releases page now and then.
A Mac that runs from the project folder can test a branch with `git checkout <branch>` instead.

## Copying settings between campuses (server 1.54.0)

In the app, Settings, Campuses: **Export settings** saves one file; on the other Mac, **Import settings**
shows what would change and asks first. **Undo last import** puts back what it replaced. It carries the
general vocabulary, Always correct, Text cleanup and ignored phrases, translation and glossary, the phone page's look and
pictures, the sentence and filter settings and saved profiles, the Planning Center Client ID and timing,
and the church name. Audio input, speech threshold, speech model, campus name, banner, schedule, lyrics,
operator PIN and relay settings stay on each Mac. Import is refused while captions are live.

## Send settings to all campuses (server 1.58.0)

**Settings, Campuses, Send to all campuses** sends what **Export settings** saves. It shows the list before
sending. Each campus picks it up within 5 minutes and applies it when its captions are off; **Undo last
import** puts back what it replaced. The server needs **Set up this campus** once after updating, outside any
service, and every campus needs 1.58.0 or later.

## Compare settings (server 1.70.0)

**Settings, Compare settings** shows this Mac's settings beside a version saved on the server, with what differs
highlighted. Each version has a number, a date and an optional comment.

- **Save as version N** saves the newest version with the ticked settings from this Mac. No other Mac changes. It needs
  the server's SSH key, after Campuses has been used on that Mac.
- **Use version N here** takes the ticked settings from the version. It is refused while captions are live, and
  **Undo** puts back what it replaced.
- The speech model and spoken language are compared too. Room and campus settings, pictures and saved profiles are not.
- A Mac without the server's SSH key reads versions through its campus's relay, so the server needs **Set up this
  campus** once after updating, outside any service.
- A setting added to the app must be listed in `versions.py`, as compared or as staying on each Mac; `test_versions.py`
  fails otherwise.

## Manuscript word finder (server 1.60.0)

In the words row, **Read manuscript…** takes a Word (.docx) or text file and lists names and unusual words,
with where each appears. Nothing is added until it is ticked. It runs on the Mac; the file goes nowhere. It
misses some and suggests some you do not need.

The Mac app is in the Dock and Command-Tab, with the submark from Appearance as its picture while it runs.
The window shows the logo from Appearance in its top left corner.

## Words for a weekend (server 1.56.0)

On the Schedule page, the words row in the next service's card holds quoted authors, names and places.
Pick a date under **Coming up** to edit another one. **General vocabulary** opens the everyday list. They are added
to the speech model's hint on that date only. Saturday and Sunday count as one weekend.

- **Send to all campuses** (on a Mac with the server's SSH key, after Campuses has been used on it) makes the list
  the shared one. Each campus picks it up within 5 minutes, using its own campus key.
- A campus can add and remove words. Its changes stay when the list is sent again.
- **Once, after updating:** the server needs the new code, so use **Set up this campus** outside any service.
  Every campus Mac needs 1.56.0 or later.
- The speech model reads only a limited hint. The box says how much room is left.

## Song lyrics from AbleSet (server 1.29.0)

Needs AbleSet Standard or Pro on the same network. In SundayBridge, under Settings, Lyrics, type the address
of the AbleSet computer (for example `playback.local` or its IP address).

- While a lyric line is up and the song is playing, phones show the line instead of captions. What was
  said just before a song, and from the moment its last line clears, is still captioned. The first
  lyric of a song waits for that last sentence to appear (at most 4 seconds).
  A gap of more than 2 seconds, a stopped song, or losing AbleSet brings captions back.
- The "1 line" lyrics track is picked by itself; change it there, from the tracks AbleSet sends, if it picks another.
- Lyrics only appear while captions are running, and switching Live captions off silences them too.
- The "Live lyrics" switch on the dashboard turns them off (captions carry on through songs). It
  stays off until switched on again.
- The dot by "Live lyrics" is green while AbleSet is answering and amber while it is not, whether or not
  captions are running. Hold the pointer over it to read why. It can take about 10 seconds to notice a lost connection.
- Lyrics are plain text (no chords or styling), are never machine translated and are not logged.
- Spanish: add a lyrics track in Ableton named for example `Spanish +LYRICS` (or `Español`, or `ES`),
  with its clips lined up with the 1-line clips. Phones set to Spanish show it. Where it has no
  line they show the English one. Spanish translation must be on, as that gives phones the switch.
- macOS may ask to allow incoming connections the first time (UDP port 39055).
- To see what AbleSet sends, during a rehearsal: `python lyrics.py ADDRESS`

## Next phases

2. Live capture from Dante Virtual Soundcard + VAD + rolling transcription
3. Web server + phone page (English)
4. Spanish translation (done: see above; still to do: pick the winner, tune)
5. Relay/tunnel, load test, dress rehearsal

### Short display lines (server 1.11.0)

The phone page splits each finished line into short display lines of about 14 words, at sentence
and clause breaks, in English and Spanish. This changes only how the text is laid out; the audio
chunks and the transcript are untouched, so it costs no accuracy. The live preview shows only the
last 14 words. A benchmark at `--max-utt 15` against `--max-utt 7` gave nearly the same text, so
`max_utt` now defaults to 7 s.

### Tuning music handling (bench_cuts --stats)

`python bench_cuts.py service.wav --start 60 --duration 1200 --context-lines 1 --stats`
also writes `out/cuts-ctx1-stats.tsv`: one row per line Whisper produced, kept or dropped, with its
time, the model's scores, the loudness of the line and of its quietest tenth (`floor_db`, high when a
band plays steadily under a voice) and a tonal/noise measure (`flatness`). Fill the first column with
`S` (spoken) or `M` (sung) to see which numbers separate them.

### Music filter (live 1.9.4, server 1.11.2)

Over a steady band, Whisper writes sung words and gets many wrong. A band never stops, so the
quietest tenth of a line stays close to the line's own level; speech has pauses, so its quietest
tenth falls far below its level. When the two are within `band_gap_db` (default 6 dB) and the line is
louder than `band_min_level_db` (default -32 dB, so a quiet room does not count), a segment needs at
least `band_min_logprob` (default -0.30) confidence to be shown. This leans toward cutting too much
while music plays; raise the confidence number toward -0.45 to let more through. Because a line is
compared with itself, it does not depend on how loud the mix is.

Checked on both recordings in 7-second windows: 11/14 worship 116 of 120 flagged, sermon 4 of 463;
11/28 music 75 of 86 flagged, sermon 3 of 307. (A fixed -26 dB cutoff caught only 11 of 86 on 11/28.)
Turn the filter off with the "Over music" switch on the operator page. A run of three or more
identical segments (Whisper looping) is kept once.

### Live line (server 1.12.2)

The line being spoken now appears in the log, in purple, once two live previews in a row agree on its
words, so only words the model repeated are shown. It grows but never shrinks or flickers; a
correction waits for the final text, which replaces it in place and turns it white. If the final text is
empty (the music filter or another filter removed it) the preview is removed. The preview rate is
"Live preview refresh" on the operator page: a shorter time shows words sooner and uses more of the Mac.
While an LLM Spanish translation is running, previews come at most every 3 seconds, so the Spanish is not held up.

### Fixed reading position (server 1.13.0)

The newest confirmed row always sits at the same spot on the phone (56% down the screen), marked by a
gradient bar that never moves; the text scrolls up through it. Below it, purple words are still guesses
(no bar). When two live previews agree on words, those words slide up from the guess area into the
current row and turn white; the final text confirms the line in place. Older rows fade; scroll away and
every row turns solid white until you tap "Jump to live". Rows are cut left to right at about 8 words,
so a finished row doesn't move while a line grows. If the finished line differs from the previews, its rows are
corrected in place. Tests: `test_viewer_flow.py` (headless Chrome) and
`test_viewer_split.py`.

## Shorter lines while music plays under the speaker

A band never goes quiet, so there are no pauses to cut on and lines ran to the full length limit (7 s plus a wait for a pause). `live.py` now checks the last 3 s with the same rule as the music filter. While a band is detected, lines are cut at `band_max_utt` (default 4 s, with at most 1 s of waiting for a quiet spot). The band has to be heard for a full second first, so speech that is steady for a moment is not cut short. Each finished line in the service log has `end` (`pause`, `limit`, `music` or `other`) and `db`, its loudness. Speech without a band is unaffected. Set it to 0 to turn it off. It is also on the operator page, under the line-length settings.

The viewer's language control shows the current language (English or Español); tapping it opens a small menu to choose the other.

## Operator page: music meter and Advanced sections

- **Music detection** has its own live meter under the speech threshold. It shows how steady the last 3 s are; when the bar passes the red line, music is detected (shown as a tag). **Auto detection** (on by default) uses the built-in tuned values. Moving **Music sensitivity** (or changing the minimum music level) turns Auto off and uses your value; turning Auto back on restores the built-in values.
- Settings you rarely change are folded into **Advanced** sections, and every setting has a short description.
- The slide-up of newly confirmed text on the viewer now moves as one piece instead of word by word.

## Long pauses and guessed words (server 1.20.0, live 1.9.7)

- Phones no longer show the purple guessed words. Turn them back on with *Show guessed words (purple) on phones*
  (operator page). White words still appear early, once two previews agree on a full row.
- A forced cut that landed in a long pause left a silent scrap that was sent to Whisper. It is now skipped.
- A preview could turn words white that the cut then moved to the next line, which wrote them again. The phone
  page now skips them.

## Words left over after a cut (server 1.69.3, live 1.9.19)

A line at its length limit is cut at the best gap there is. When the speaker then stops within 2 seconds, those last
words are heard again together with the line, and the finished line is corrected where it stands, in English and
Español. The line itself is never held back for this. Phones on a public link get it once the relay is updated; the
Mac notices an older relay and sends it those words as a small line of their own.

## Español stuck on one line (server 1.69.4)

An LLM translator could answer a new line with the Español of an earlier one it was given as context, and then repeat
it for every line after. It could also make up a paragraph for a few words, and repeat that. A repeat, or Español more
than twice as long as its English, is now translated again without context. If that is no better, it is skipped and
phones keep the English for that line. The server log says when this happens.

## Settings profiles (server 1.21.0)

The operator page has a **Settings profile** card. **Recommended** is built in: the standard values, with the music
filter off because music detection also fires on fast speech. Type a name and press
**Save current settings** to keep your own. A profile holds the detection, line-cutting, music and filter
settings, not the input, models, word lists, translation or branding.

## Words added over silence (live 1.9.10, server 1.22.3)

With the vocabulary and previous line as context, Whisper turned "to change the lives" (then a pause) into
"to change the lives of Jesus". *Remove words added over silence* (off by default) runs a second pass with word
timestamps. An ending word with confidence under 0.3 over audio below the speech threshold is removed from the
caption, after a check without the prompt. The second pass's text is never shown: with word timestamps on,
Whisper also wrote nonsense over silence. The check transcribes most lines twice.
