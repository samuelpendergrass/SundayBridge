"""
The app window's Settings screen: a side panel of areas, opened from the gear menu.
app_page.py puts these three pieces into APP_HTML. The script runs inside the app page's own
function, so it uses that page's S (state), P (Planning Center), api, h, render and the rest.
"""

# (id, name) in the order of the gear menu and the side panel
AREAS = (("appearance", "Appearance"), ("audio", "Audio"), ("lyrics", "Lyrics"), ("planning", "Planning Center"),
         ("schedule", "Schedule"), ("link", "Public link and relay"), ("campuses", "Campuses"),
         ("compare", "Compare settings"),
         ("advanced", "Advanced settings"), ("about", "About"))


def _menu(extra):
    rows = "".join(f'<button type="button"{extra} data-go="{k}">{name}</button>' for k, name in AREAS)
    return rows + '<hr><button type="button"' + extra + ' class="quit" data-quit>Quit</button>'


GEAR = ('<div class="gearBox"><button type="button" id="gear" aria-label="Settings" aria-haspopup="menu" '
        'aria-expanded="false"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" '
        'stroke-width="1.7" aria-hidden="true"><circle cx="12" cy="12" r="3.2"/><path stroke-linejoin="round" '
        'd="M10.3 2.8h3.4l.5 2.4 1.7.7 2-1.4 2.4 2.4-1.4 2 .7 1.7 2.4.5v3.4l-2.4.5-.7 1.7 1.4 2-2.4 2.4-2-1.4-1.7.7'
        '-.5 2.4h-3.4l-.5-2.4-1.7-.7-2 1.4-2.4-2.4 1.4-2-.7-1.7-2.4-.5v-3.4l2.4-.5.7-1.7-1.4-2 2.4-2.4 2 1.4 1.7-.7z"/>'
        '</svg></button><div id="gearMenu" role="menu" hidden>' + _menu(' role="menuitem"') + '</div></div>')

CSS = r"""
.gearBox{position:relative;flex:none}
#gear{width:32px;height:32px;border-radius:8px;border:1px solid #ffffff24;background:#ffffff12;color:var(--ink);display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}
#gear[aria-expanded=true]{background:#ffffff2e}
#gearMenu{position:absolute;right:0;top:38px;z-index:6;min-width:200px;padding:5px;border-radius:10px;background:#1a1130;border:1px solid var(--line);box-shadow:0 10px 30px #000a;display:flex;flex-direction:column}
#gearMenu[hidden]{display:none}
#gearMenu button,#side button{border:0;background:transparent;color:var(--ink);font:inherit;text-align:left;padding:7px 10px;border-radius:6px;cursor:pointer;white-space:nowrap}
#gearMenu button:hover,#gearMenu button:focus-visible,#side button:hover{background:#ffffff1f}
#side button[aria-current=page]{background:#ffffff2e;font-weight:600}
#gearMenu button.quit,#side button.quit{background:var(--btn);border-radius:18px;text-align:center;font-weight:600;padding:8px 14px}
#gearMenu button.quit:hover,#gearMenu button.quit:focus-visible,#side button.quit:hover{background:var(--btn);filter:brightness(1.18)}
#gearMenu hr,#side hr{width:100%;border:0;border-top:1px solid #ffffff1f;margin:4px 0}
main>section#set.page{flex-direction:row;align-items:flex-start;gap:16px}
#side{flex:none;width:180px;position:sticky;top:0;display:flex;flex-direction:column;gap:2px}
#panels{flex:1;min-width:0;display:flex;flex-direction:column;gap:12px}
.area{display:none;flex-direction:column;gap:12px}
.area.on{display:flex}
.field{display:flex;flex-direction:column;align-items:flex-start;gap:4px;padding:8px 0;border-bottom:1px solid #ffffff14}
.field:last-child{border-bottom:0}
.field>b,.check b{font-weight:600}
.field small,.check small,.hint{color:var(--dim);font-size:12px}
.field input[type=text],.field input[type=password],.field textarea,.field select{width:100%;max-width:520px}
.field input[type=range]{width:100%}
.stack{display:flex;flex-direction:column;gap:10px;align-items:flex-start}
.stack textarea,.stack .field,.stack .field input{width:100%}
.stack textarea{min-height:118px}
#keyResult code{display:block;margin-bottom:10px}
#keyResult code{overflow-wrap:anywhere}
#restartBar{position:fixed;left:50%;bottom:18px;transform:translateX(-50%);z-index:20;display:flex;align-items:center;gap:14px;padding:10px 12px 10px 16px;border-radius:12px;background:#1a1130;border:1px solid var(--line);box-shadow:0 10px 30px #000a;max-width:calc(100% - 32px)}
#restartBar[hidden]{display:none}
#restartBar span{display:flex;flex-direction:column;gap:2px}
#restartBar small{color:var(--dim);font-size:12px}
#restartBar .textlink{margin-left:0}
.cost{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:9px;font-size:11px;font-weight:600;vertical-align:1px;border:1px solid}
.cost[hidden]{display:none}
.cost[data-cost=light]{color:#7fe0a0;border-color:#7fe0a066;background:#7fe0a01a}
.cost[data-cost=medium]{color:#f0c060;border-color:#f0c06066;background:#f0c0601a}
.cost[data-cost=heavy]{color:#ff8080;border-color:#ff808066;background:#ff80801a}
.cost[data-cost=light]::after{content:"Light"}
.cost[data-cost=medium]::after{content:"Medium"}
.cost[data-cost=heavy]::after{content:"Heavy"}
.latency{display:inline-flex;align-items:center;gap:4px;margin-left:6px;padding:1px 7px;border-radius:4px;font-size:11px;font-weight:600;vertical-align:1px;color:#0b1a2b;background:#8fc7ff}
.textlink{margin-left:auto;background:none;border:0;padding:0;color:var(--dim);font:inherit;text-decoration:underline;cursor:pointer}
.textlink:disabled{opacity:.45;cursor:default}
textarea{min-height:70px;resize:vertical;padding:7px 10px;border-radius:7px;border:1px solid #ffffff2e;background:#00000059;color:var(--ink);font:inherit}
input[type=range]{accent-color:#7b2ff0}
.check{display:flex;gap:9px;align-items:flex-start;padding:8px 0;border-bottom:1px solid #ffffff14}
.check:last-child{border-bottom:0}
.check>span{display:flex;flex-direction:column;gap:2px}
.meter{position:relative;width:100%;height:18px;border-radius:6px;background:#00000066;border:1px solid var(--line);overflow:hidden}
.meter.small{height:10px}
.meter>div:first-child{position:absolute;left:0;top:0;bottom:0;width:0;background:#6c5a96}
.meter>div:first-child.sp{background:#4ade80}
.meter>div:first-child.on{background:#f2a043}
.meter>div:last-child{position:absolute;top:0;bottom:0;width:2px;background:var(--red)}
.chans{display:flex;flex-wrap:wrap;gap:6px}
.chans button{min-width:34px;height:28px;border-radius:6px;border:1px solid #ffffff24;background:#ffffff17;color:var(--ink);font:inherit;cursor:pointer}
.chans button.on{background:var(--btn);border-color:transparent}
.logobox{width:150px;height:66px;display:flex;align-items:center;justify-content:center;border:1px dashed var(--line);border-radius:8px}
.logobox img{max-width:140px;max-height:58px;display:none}
details summary{cursor:pointer;font-weight:600;padding:6px 0}
details.group{background:var(--panel);border:1px solid var(--line);border-radius:10px}
details.group>summary{list-style:none;display:flex;align-items:center;gap:10px;padding:12px 14px;font-weight:400}
details.group>summary::-webkit-details-marker{display:none}
details.group>summary::before{content:"";flex:none;width:7px;height:7px;border-right:2px solid var(--dim);border-bottom:2px solid var(--dim);transform:rotate(-45deg);transition:transform .15s}
details.group[open]>summary::before{transform:rotate(45deg)}
details.group>summary span{display:flex;flex-direction:column;gap:2px}
details.group>summary b{font-weight:600;font-size:15px}
details.group>summary small{color:var(--dim);font-size:12px}
details.group>summary:hover{background:#ffffff0d;border-radius:10px}
.groupBody{display:flex;flex-direction:column;gap:12px;padding:0 12px 12px}
#dropped{max-height:220px;overflow:auto}
#dropped div{padding:5px 0;border-bottom:1px solid #ffffff14}
#dropped small{display:block;color:var(--dim)}
/* Compare settings: this Mac beside a version, with what differs highlighted */
.cmp{width:100%;table-layout:fixed;border-collapse:separate;border-spacing:0;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:clip;flex:none}
.cmp th,.cmp td{width:28%;padding:7px 10px;text-align:left;vertical-align:top;font-weight:400;color:#e6def4;border-bottom:1px solid #ffffff17;overflow-wrap:anywhere}
.cmp th:first-child{width:44%}
.cmp thead th{font-size:12px;font-weight:600;color:var(--dim);border-bottom-color:#fff3}
.cmp thead th:first-child{font-size:14px;color:var(--ink)}
.cmp tbody tr:last-child>*{border-bottom:0}
.cmp label{display:flex;gap:10px;align-items:flex-start}
.cmp label span{color:var(--ink)}
.cmp input,.cmp .gap{flex:none;width:18px;height:18px;margin:0}
.cmp tr.differs>*{background:#f2c14e21}
.cmp tr.differs label{cursor:pointer}
.cmp tr.differs .mine{color:#f7cf6b;font-weight:600}
.cmp small{display:block;font-size:12px;font-weight:400;color:#e6def4}
#cmpPick{flex:1 1 260px;min-width:0;max-width:520px}
#cmpBar{position:sticky;bottom:-16px;display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:0 -2px;padding:12px;border-radius:10px 10px 0 0;background:#1a1130;border:1px solid var(--line)}
#cmpBar[hidden],#cmpBar [hidden]{display:none}
#cmpBar .said{flex:1 1 120px}
#cmpAbout{overflow-wrap:anywhere}
#cmpAbout:empty,#cmpSaid:empty{display:none}
#cmpBar .pill:disabled{opacity:.45;cursor:default}
#cmpNote{width:100%}
#setError{color:var(--red);font-weight:600}
#setWarn{color:#f2c14e}
"""


def _field(label, note, control):
    return f'<label class="field"><b>{label}</b><small>{note}</small>{control}</label>'


def _cost_for(key):
    """A Light / Medium / Heavy tag that follows the choice in the dropdown for key (see COST in the script)."""
    return f' <span class="cost" data-cost-for="{key}" hidden></span>'


def _cost(level):
    """A fixed Light / Medium / Heavy tag."""
    return f' <span class="cost" data-cost="{level}"></span>'


STOPWATCH = ('<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
             '<circle cx="12" cy="14" r="8"/><path d="M12 14V9.5M12 6V2.5M9 2.5h6M18.5 7.5 20 6"/></svg>')


def latency(spanish=False):
    """Marks a setting that strongly changes how soon captions appear. Not the same as how hard it works the Mac."""
    which = "Español " if spanish else ""
    return (f' <span class="latency" title="Big effect on how soon {which}captions appear">{STOPWATCH}'
            f'{which + "latency" if spanish else "Latency"}</span>')


def _check(key, label, note):
    return f'<label class="check"><input type="checkbox" data-k="{key}"><span><b>{label}</b><small>{note}</small></span></label>'


def _text(key, extra=""):
    return f'<input type="text" data-k="{key}" {extra}>'


def _number(key, low, high, step):
    return f'<input type="number" data-k="{key}" min="{low}" max="{high}" step="{step}">'


def _range(key, low, high, step):
    return f'<input type="range" data-k="{key}" min="{low}" max="{high}" step="{step}">'


def _picture(kind, name, note):
    """A logo or submark: a preview, and choosing or removing it."""
    cap = kind.capitalize()
    return (f'<div class="field"><b>{name}</b><small>{note} PNG, JPEG, WebP, GIF or SVG, under 2 MB.</small>'
            f'<div class="row"><div class="logobox"><img id="{kind}Prev" alt="{name}"><span id="no{cap}" class="hint">No {kind}</span></div>'
            f'<input type="file" id="{kind}File" aria-label="Choose a {kind}" accept="image/png,image/jpeg,image/webp,image/gif,image/svg+xml">'
            f'<button type="button" class="btn" id="b{cap}Pick" style="display:none">Choose {kind}</button>'
            f'<button type="button" class="btn" id="b{cap}Del">Remove {kind}</button></div></div>')


def _toggle(key, label, note, options, extra=""):
    """A setting with two choices, as a pair of buttons. options: (value, button id, text)."""
    buttons = "".join(f'<button type="button" id="{ident}" data-set="{key}" data-val="{value}">{text}</button>'
                      for value, ident, text in options)
    return (f'<div class="item" style="flex-wrap:nowrap"><span class="k">{label}</span><span class="v" style="min-width:0">{note}</span>'
            f'<span style="display:flex;gap:8px;align-items:center;flex:none">{extra}'
            f'<span class="seg" role="group" aria-label="{label}" style="display:flex;gap:2px;padding:2px;border-radius:7px;background:#0006">'
            f'{buttons}</span></span></div>')


def _area(key, *parts):
    title = dict(AREAS)[key]
    return f'<div class="area" data-area="{key}"><h1>{title}</h1>{"".join(parts)}</div>'


def _group(key, title, desc, *boxes):
    """A collapsible panel of related boxes. Closed at first; the app remembers which are open."""
    return (f'<details class="group" data-group="{key}"><summary><span><b>{title}</b><small>{desc}</small></span></summary>'
            f'<div class="groupBody">{"".join(boxes)}</div></details>')


def _box(title, *parts, ident=""):
    ident = f' id="{ident}"' if ident else ""
    return f'<div class="box"{ident}><h2>{title}</h2>{"".join(parts)}</div>'


APPEARANCE = _area(
    "appearance",
    _box("Views",
         '<div class="item"><span class="k">Live view</span><span class="v">Full shows the ring; Slim is one row</span>'
         '<span class="seg" role="group" aria-label="Live view" style="display:flex;gap:2px;padding:2px;border-radius:7px;background:#0006">'
         '<button id="vFull">Full</button><button id="vSlim">Slim</button></span></div>',
         _toggle("phone_header", "Phone view logo/title", "Full logo, or the submark with the title and EN/ES",
                 (("logo", "vLogo", "Full logo"), ("submark", "vSubmark", "Submark"))),
         _field("Church name", "Shown at the top of this window.", _text("church_name", 'id="churchName" maxlength="60"')),
         _field("Campus name", "Shown under the church name.", _text("campus_name", 'id="campusName" maxlength="40"'))),
    _box("Phone page",
         _field("Title", "Shown beside the submark, and on the phone's browser tab.", _text("title")),
         _field("Announcement banner", "A message shown above the captions on phones. Blank = none.",
                _text("banner", 'placeholder="Welcome! Service starts at 10:00"')),
         _field("Message while captions are off", "What phones show while Live captions is switched off. Blank = nothing.", _text("pause_label")),
         _field('English row length: about <output data-out="row_words"></output> words',
                "Changes only how the text looks: about how many words go in each row on phones. Fewer = shorter rows that are easier to follow while listening. The model hears the same audio, so accuracy stays the same. 8 is the usual. Español rows change only when Español line breaks is Match English rows.",
                _range("row_words", 3, 10, 1)),
         _check("early_rows", "Show English rows sooner" + latency(),
                "A full row appears after one live preview instead of two that agree. The last two words heard are held back, "
                "and a row is corrected in place if the finished line differs, so white words can change after they appear. "
                "Finished lines and Español are the same either way. Shorter rows fill up sooner."),
         _check("show_guess", "Show guessed words on English phones",
                "Off: only confirmed text. On: unconfirmed words also appear in purple, and may change."),
         _check("show_guess_es", "Show “…” on Español phones",
                "A purple “…” while someone is speaking and the Español is not ready yet."),
         _field("Español line breaks",
                "Natural: Español is broken its own way. Match English chunks: one Español chunk for each English one. "
                "Match English rows: also the same number of rows. Matching translates each chunk on its own, which can "
                "read less smoothly.",
                '<select data-k="spanish_breaks"><option value="natural">Natural</option>'
                '<option value="chunks">Match English chunks</option><option value="rows">Match English rows</option></select>')),
    _box("Branding on the phone page",
         _picture("logo", "Logo", "The full logo."),
         _picture("submark", "Submark", "A small mark, shown beside the title."),
         _field('Logo height <output data-out="logo_size"></output> px', "How tall the logo or submark is on phones.", _range("logo_size", 20, 80, 2)),
         _check("logo_plate", "White background behind the logo", "Helps a dark logo or submark show up on the dark page."),
         _toggle("accent_style", "Accent", "Lines, banner and buttons",
                 (("gradient", "vAccentGradient", "Gradient"), ("custom", "vAccentCustom", "Custom color")),
                 '<input type="color" id="accentPick" data-k="accent" aria-label="Accent color">'),
         _toggle("background", "Background", "Behind the captions",
                 (("gradient", "vBackGradient", "Gradient"), ("plain", "vBackPlain", "Plain")))))

LINK = _area(
    "link",
    _box("Public link",
         '<div class="item"><span class="k">Link for phones</span><span class="v" id="linkText"></span>'
         '<button class="btn" data-copy="public">Copy link</button></div>'
         '<div class="item"><span class="k">Relay</span><span class="v" id="relayText"></span></div>',
         _check("publish", "Publish to viewers",
                "Sends captions to phones. Untick to rehearse without them seeing anything.")),
    _box("DigitalOcean",
         '<div class="item"><span class="k">Dashboard</span><span class="v">Billing, droplet and alerts</span>'
         '<a class="btn" href="https://cloud.digitalocean.com/" target="_blank" rel="noopener noreferrer">Open dashboard ↗</a></div>'
         '<div class="item"><span class="k">Uptime check link</span><span class="v" id="healthText"></span>'
         '<button class="btn" data-copy="health">Copy link</button></div>'
         '<div class="hint">Give this address to a DigitalOcean Uptime check. It fails when this Mac stops reaching the relay, '
         'so DigitalOcean can email you.</div>'))

CAMPUSES = _area(
    "campuses",
    '<div class="hint" id="campusNote">Campuses are set up and removed in the SundayBridge app.</div>'
    '<div id="campusState" role="status"></div>',
    _box("On the server", '<div id="campusList" role="status"></div>', ident="campusListBox"),
    _box("Add a campus",
         '<div class="hint">Adding or removing a campus also updates and restarts every campus, so do it outside service '
         'times.</div>'
         '<div class="item"><span class="v">Connects this Mac to the server.</span>'
         '<button class="pill" id="bCampus">Set up this campus</button></div>'
         '<div class="item"><span class="v">Sets up a campus from here, as a file to take to its Mac.</span>'
         '<button class="btn" id="bCampusOther">Make a file for another Mac</button></div>'
         '<div class="item"><span class="v">Loads the file made on another Mac.</span>'
         '<button class="btn" id="bCampusFile">Use a campus file on this Mac</button></div>', ident="campusBox"),
    _box("Website for every campus",
         '<div class="hint">The dashboard, schedule and past services of every campus, from anywhere. It only looks: nothing can '
         'be changed from it. People sign in with Planning Center, and only those you add get in.</div>'
         '<div class="item"><span class="v">Puts this app’s version of the website on the server. Captions are not interrupted.</span>'
         '<button class="btn" id="bSiteUpdate">Update the website</button></div>'
         '<div class="item"><span class="v">Only the first time, or to change its address or sign-in. Restarts captions at every campus, '
         'so do it outside service times.</span><button class="btn" id="bSite">Set up the website</button></div>', ident="siteBox"),
    _box("Copy settings between Macs",
         '<div class="hint">Shares the general vocabulary, word lists, translation, the phone page\'s look and the sentence and '
         'filter settings. Audio input, speech threshold, campus name, banner, schedule, lyrics and the relay link stay as '
         'they are.</div>'
         '<div class="item" id="shareRow" style="display:none"><span class="v">Sends this Mac\'s shared settings to every '
         'campus.</span><button class="pill" id="bShare">Send to all campuses</button></div>'
         '<div class="hint" id="shareState" role="status"></div>'
         '<div class="item"><span class="v">Saves this Mac\'s shared settings as a file.</span>'
         '<button class="btn" id="bExport">Export settings</button></div>'
         '<div class="item"><span class="v">Loads a file made on another Mac. Shows what changes first.</span>'
         '<button class="btn" id="bImport">Import settings</button></div>'
         '<div class="item"><span class="v">Puts back what the last import, or settings sent here, replaced.</span>'
         '<button class="btn" id="bImportUndo">Undo last import</button></div>'
         '<div class="hint" id="transferState" role="status"></div>', ident="transferBox"),
    _box("Server access",
         '<div class="item" id="keyRow"><span class="k">SSH key</span><span class="v">How this Mac signs in to the server</span>'
         '<button class="btn" id="bKey">SSH key</button></div>'
         '<div class="item"><span class="k">Setup guide</span><span class="v">Setting up the server, step by step</span>'
         '<a class="btn" id="guideLink" href="relay-guide" target="_blank">Open guide ↗</a></div>'))

COMPARE = _area(
    "compare",
    '<div class="hint">A version is a numbered save of the settings on the server. Saving one changes no other Mac: each Mac keeps '
    'its settings until you use a version there.</div>'
    '<div class="row"><select id="cmpPick" aria-label="Version to compare with"></select>'
    '<button class="btn" id="bCmpRefresh">Refresh</button>'
    '<span class="seg" role="group" aria-label="Which settings to list" style="display:flex;gap:2px;padding:2px;border-radius:7px;background:#0006;margin-left:auto">'
    '<button type="button" id="bCmpDiff" aria-pressed="true">Differences</button>'
    '<button type="button" id="bCmpAll" aria-pressed="false">All settings</button></span></div>'
    '<div id="cmpAbout"></div><div id="cmpSaid" role="status"></div><div id="cmpList" style="display:flex;flex-direction:column;gap:12px"></div>'
    '<div class="hint">Not compared, because they belong to each room or campus: audio input, speech threshold, campus name, '
    'banner, schedule, Planning Center plans, lyrics and the server link. Pictures and saved profiles are not in versions either.</div>'
    '<div id="cmpBar" hidden><span class="said" id="cmpState" role="status"></span>'
    '<button type="button" class="textlink" id="bCmpUndo" style="margin:0" hidden></button>'
    '<button class="btn" id="bCmpTick">Tick all</button><button class="pill plain" id="bCmpUse"></button>'
    '<button class="pill" id="bCmpSave"></button></div>')

AUDIO = _area(
    "audio",
    _box("Sound input",
         _field("Source", "Use <em>Live audio device</em> for services. Replaying a recording is only for testing.",
                '<select data-k="source"><option value="device">Live audio device</option>'
                '<option value="file">Replay a recording (testing)</option></select>'),
         '<div id="devBox">',
         _field("Audio device", "Where the sound comes from. <em>Auto</em> picks Dante if it is there.",
                '<select id="dev" data-k="device"></select>'),
         '<div class="field"><b>Channels</b><small>Which channel of that device to listen to, usually the speaking mic or a '
         'speech mix. Pick several to mix them.</small><div id="chans" class="chans"></div><small id="devErr"></small></div></div>',
         '<div id="fileBox">',
         _field("Recording path", "Full path of a .wav file on this computer.", _text("file", 'placeholder="/Users/you/service.wav"')),
         _field("Start at (seconds)", "Skips this far into the recording.", _number("file_start", 0, 86400, 1)),
         _field("Speed", "1 plays it as it was recorded.", _number("file_speed", 0.5, 8, 0.5)),
         '</div><div class="hint">Changing the input needs a restart; a button appears when captions are running.</div>'),
    _box("Level",
         '<div class="meter"><div id="fill"></div><div id="mark"></div></div>'
         '<div class="row between"><span id="db" class="hint">— dBFS</span><span class="hint">Red line = speech threshold. '
         'The bar turns green when speech is detected.</span></div>',
         _field('Speech threshold <output data-out="threshold_db"></output> dBFS',
                "How loud the sound must be to count as someone speaking. Set it just above the room's background noise: "
                "too low and hum or breathing starts lines, too high and quiet speech is missed.",
                _range("threshold_db", -80, -10, 1)),
         '<div class="row"><button type="button" class="btn" id="bMon">Monitor input only</button>'
         '<span class="hint">Shows the meters without making captions.</span></div>'),
    )

LYRICS = _area(
    "lyrics",
    '<div class="hint">While a lyric line is up, phones show it instead of captions.</div>',
    _box("AbleSet",
         '<label class="field"><b>AbleSet computer\'s address</b><small id="lyricsNote"></small>'
         + _text("lyrics_host", 'id="lyricsHost" maxlength="80" placeholder="Blank = no lyrics"') + '</label>'),
    _box("Lyrics tracks",
         '<label class="field"><b>English track</b><small id="lyricsEnNote"></small><select id="lyricsTrack"></select></label>',
         '<label class="field"><b>Español track</b><small id="lyricsEsNote"></small><select id="lyricsEs"></select></label>'))

PLANNING = _area(
    "planning",
    _box("Profile",
         '<div class="item"><span id="pcoFace"></span><span class="v" id="pcoText"></span>'
         '<a class="btn" id="pcoConnect" href="/pco/login">Connect</a><button class="btn" id="pcoOff">Disconnect</button></div>'
         '<div class="hint">Captions only read from Planning Center; nothing there is ever changed.</div>'),
    _box("Client ID",
         _field("Client ID", "From your church's app registration in Planning Center (no secret needed). Its redirect "
                "address must be <code id=\"pcoRedirect\"></code>", _text("pco_client_id", 'autocomplete="off"'))),
    _box("Linked service types",
         '<div class="hint">These set the schedule. A service type or folder includes its future plans; a one-off plan adds just that one.</div>'
         '<div id="pcoLinks"></div><div class="row"><button class="btn" id="pcoAdd">Add service type or folder</button>'
         '<button class="btn" id="pcoOne">Add a one-off plan</button></div>', ident="pcoBox"),
    _box("Names in captions",
         '<div class="hint">Up to 5 scheduled people per service are added to the general vocabulary, so their names are '
         'more often spelled right. Pick them on the Schedule tab.</div><div id="nameList"></div>'
         '<div class="row"><button class="btn" id="bToSchedule">Choose names on Schedule</button></div>'))

SCHEDULE = _area(
    "schedule",
    _box("Planning Center times",
         _field("Start early", "Minutes before each service time that captions start.", _number("pco_before", 0, 180, 5)),
         _field("Stop late", "Minutes captions keep running after a service time ends, in case it runs over.",
                _number("pco_after", 0, 180, 5))),
    _box("Weekly times",
         '<div class="hint">For services that are not in Planning Center. Uses this Mac\'s clock, so start a few minutes early.</div>'
         '<div id="weekRows"></div><div class="row"><button class="btn" id="bWeekAdd">Add a time</button>'
         '<button class="btn" id="bWeekSave" disabled>Save times</button><span class="dim" id="weekNote" role="status"></span></div>',
         ident="weeklyBox"),
    '<div class="hint">Times are used while <em>Start and stop automatically</em> is ticked on the Schedule tab.</div>')

ADVANCED = _area(
    "advanced",
    '<div class="hint">Most changes save by themselves and apply right away. Tags like <span class="cost" data-cost="light"></span>'
    '<span class="cost" data-cost="medium"></span><span class="cost" data-cost="heavy"></span> are rough estimates of how hard a '
    'choice works this Mac: speed, memory and heat.' + latency() + ' is separate: it marks the few settings that most '
    'change how soon captions appear.</div>',
    _box("Settings profile",
         '<div class="hint">A saved set of the sound detection, line length, music and filter settings. <em>Apply</em> switches '
         'to the chosen set; <em>Recommended</em> is the tested starting point. Input, models, word lists, translation and '
         'branding are not included. Save your current settings before experimenting so you can come back to them.</div>'
         '<div class="hint" id="profState"></div>'
         '<div class="row"><select id="profSel" aria-label="Profile"></select><button class="btn" id="bProfApply">Apply</button>'
         '<button class="btn" id="bProfDel">Delete</button></div>'
         '<div class="row"><input type="text" id="profName" maxlength="40" placeholder="Name, e.g. Slow speaker" aria-label="New profile name">'
         '<button class="btn" id="bProfSave">Save current settings</button></div>'),
    _group("sound", "Music, voice and timing", "When music or a voice is heard, and how long lines can get.",
    _box("Music detection",
         '<div class="hint">Music never goes quiet, so the program watches the last 3 seconds. When the quietest moments are '
         'almost as loud as the rest, a band is playing. Then lines are cut shorter and low-confidence text is dropped. '
         '<span id="musState"></span></div>'
         '<div class="meter small"><div id="mfill"></div><div id="mmark"></div></div>'
         '<div class="row between"><span id="mv" class="hint">steadiness: waiting for audio</span>'
         '<span class="hint">Red line = music threshold. Bar past the line = music.</span></div>',
         _check("band_auto", "Auto detection",
                "Built-in settings that were tuned on real services. Moving the slider turns it off."),
         '<label class="field"><b>Music sensitivity <output id="msv"></output></b><small>Slide right to treat more of the sound '
         'as music (more lines shortened and filtered), left to treat less. Watch the bar during a song and during the sermon, '
         'and put the red line between them.</small><input type="range" id="musSens" data-for="band_gap_db" min="1" max="29" step="1"></label>'),
    _box("Voice detection",
         _field("Speech detector" + _cost_for("vad_mode"), "Optional second opinion on whether a sound is a human voice, not just loud. Needs a "
                "one-time <code>pip install silero-vad-lite</code>.",
                '<select data-k="vad_mode"><option value="energy">Loudness only</option>'
                '<option value="neural">Loudness + voice detection (Silero)</option></select>'),
         '<div class="meter small"><div id="pfill"></div><div id="pmark"></div></div>'
         '<div class="row between"><span id="pv" class="hint">voice probability: off</span><span class="hint">Red line = voice threshold</span></div>',
         _field('Voice threshold <output data-out="vad_threshold"></output>', "How sure the detector must be that it hears a "
                "voice. It helps ignore instruments; sung vocals can still look like speech to it.",
                _range("vad_threshold", 0.05, 0.95, 0.05))),
    _box("Sentence length: when speech is cut",
         _field("Longest sentence before a forced cut (s)" + latency(), "Changes the audio the model hears. Speech with no pause is cut and transcribed after about this long. Shorter: finished English and Español arrive sooner, in smaller pieces, but the model hears less at a time, so accuracy can drop. To change only how the text looks, use English row length (Appearance).", _number("max_utt", 3, 30, 1)),
         _field("Longest line while music plays under the speaker (s)" + latency(), "Changes the audio the model hears. The same limit, used only while music is detected, because a band gives no pauses to cut on. 0 = use the limit above.", _number("band_max_utt", 0, 30, 0.5)),
         "<details><summary>More: pauses and timing</summary>",
         _field("Pause that ends a sentence (s)" + latency(), "Changes the audio the model hears. How long it must be quiet before a sentence counts as finished. A pause even slightly shorter than this is missed, and the line runs on to the next long enough pause or the forced cut. So a change of 0.1 can bring finished captions a second or more sooner or later. Shorter: captions arrive sooner, but a breath can split a sentence, which can lower accuracy.", _number("hangover", 0.2, 3, 0.1)),
         _field("Lead-in kept before speech (s)", "Audio saved from just before the speech began, so the first word is not "
                "clipped.", _number("preroll", 0, 1.5, 0.1)),
         _field("Minimum speech to trigger (s)", "Sounds shorter than this (a cough, a door) do not start a line.",
                _number("min_speech", 0.1, 1, 0.05)),
         _field("Live preview refresh (s)" + latency(), "Does not change how sentences are cut or transcribed. How often the app takes an early look at a sentence still being spoken. Shorter: English words appear sooner and fewer at a time, for more computer work. Longer: more words land at once. While an LLM Español translation is running, at most every 3 seconds.",
                _number("partial_every", 0.5, 10, 0.5)),
         _field("Forced cut looks back for a pause (s)", "Changes where the audio is cut. When a sentence reaches the limit, the app looks this far back for the quietest spot and cuts there, so words are not split.", _number("cut_search", 0, 8, 0.5)),
         _field("Wait past the limit for a real pause (s)", "Changes the audio the model hears. A sentence may run this much past the limit while the app waits for a real pause. Longer: cleaner cuts, but a longer wait. 0 = cut right at the limit. Over music this wait is capped at 1 s.", _number("cut_grace", 0, 6, 0.5)),
         "</details>")),
    _group("vocab", "Vocabulary", "Words the model should expect, corrections, and terms to translate your way.",
    _box("Vocabulary",
         _field("General vocabulary", "Words the model should expect: names, places, books of the Bible. Helps it spell them right, "
                "without guaranteeing it. Scheduled people's names are added automatically.", '<textarea data-k="prompt"></textarea>'),
         _field("Always correct", "Fixes words it keeps getting wrong, one per line: wrong =&gt; right. Whole words only, capitals ignored. "
                "Corrected lines also guide the speech model on the next line, so use this for names and real mistakes.",
                '<textarea data-k="corrections" placeholder="pastor john =&gt; Pastor Jon"></textarea>'),
         _field("Lines of context", "How many finished lines the speech model reads from just before this one, so it knows how a sentence began. 1 = only the line before, 0 = off. More can help when a pause splits a sentence, but a misheard word can carry further. Lines over 30 seconds old are left out, and so is anything beyond about 60 words. Español has its own setting, under Models.",
                _number("context_lines", 0, 4, 1)),
         _field("Español glossary", "Terms to translate your way, one per line: English =&gt; Español. Repeat a name on both sides to keep it untranslated.",
                '<textarea data-k="translate_glossary" placeholder="Romans =&gt; Romanos"></textarea>'),
         '<div class="hint">Changes apply from the next sentence.</div>')),
    _group("models", "Models", "Speech-to-text and Español translation. Most changes need a restart.",
    _box("Transcription",
         _field("Model" + _cost_for("model") + latency(), "The speech-to-text model (Whisper). large-v3-turbo is the default and most accurate of these; small "
                "and base are lighter but make more mistakes. A new one is downloaded the first time.",
                '<select data-k="model"><option value="mlx-community/whisper-large-v3-turbo">Large v3 Turbo: most accurate (default)</option>'
                '<option value="mlx-community/whisper-small-mlx">Small: lighter, more mistakes</option>'
                '<option value="mlx-community/whisper-base-mlx">Base: lightest, most mistakes</option></select>'),
         _field("Spoken language", "The language being spoken. Español translation expects English.",
                '<select data-k="language"><option value="en">English</option><option value="es">Español</option></select>'),
         '<div class="hint">Model and language need a restart.</div>'),
    _box("Español translation",
         _field("Translator" + _cost_for("translate") + latency(spanish=True), "Turns the captions into Español on this computer. Marian is quick and literal. LLM reads more "
                "naturally but is slower and needs much more memory. A change needs a restart. With a translator on, phones get "
                "an English / Español switch.",
                '<select data-k="translate"><option value="off">Off (English only)</option>'
                '<option value="marian">Marian: small and fast</option><option value="llm">LLM (MLX): more natural</option></select>'),
         _field("Translation model" + _cost_for("translate_model") + latency(spanish=True), "Which LLM to use when Translator is LLM. Qwen 3B uses about half the memory of 7B and "
                "is faster, with slightly less polished Español. A new one is downloaded the first time. A change needs a restart.",
                '<select data-k="translate_model">'
                '<option value="">Usual for the translator (Marian, or Qwen 7B for LLM)</option><option value="mlx-community/Qwen2.5-7B-Instruct-4bit">Qwen 7B: most natural, about 4.5 GB of memory</option><option value="mlx-community/Qwen2.5-3B-Instruct-4bit">Qwen 3B: lighter and faster, about 2 GB</option><option value="mlx-community/Qwen3-4B-4bit">Qwen3 4B: newer, about as light as 3B (to test)</option><option value="mlx-community/gemma-3-4b-it-4bit">Gemma 3 4B: Google, often idiomatic Español, about 3 GB (to test)</option><option value="mlx-community/Qwen3-1.7B-4bit">Qwen3 1.7B: fastest LLM, about 1 GB (to test)</option></select>'),
         _field("Español style", "LLM only. Conversational asks for spoken Español the way an interpreter would say it, "
                "rephrased freely. A change needs a restart.",
                '<select data-k="translate_style"><option value="standard">Standard</option>'
                '<option value="conversational">Conversational</option></select>'),
         _field("Lines of context for Español", "LLM only; Marian uses no context. How many earlier sentences, with their Español, the model reads before translating the next one. Fewer is a little faster. More helps it keep names, wording and who is being spoken to the same. 3 is the usual, 0 = none.",
                _number("translate_context", 0, 3, 1)),
         _check("translate_group", "Retranslate the whole sentence when a line continues" + _cost("medium"),
                "When a sentence spills onto a second line, its Español is redone as one sentence, so earlier Español may change. "
                "Only used when Español line breaks (under Appearance) is Natural."),
         _check("english_first", "English first",
                "Español pauses while English is being heard, so it never slows the English captions. When Español falls "
                "behind, it skips older lines (phones show those in English) instead of getting further behind. "
                "Turn off to translate every line, even if English slows down."))),
    _group("filters", "Filters and cleanup", "Text cleanup, hallucination filters, and what was filtered out.",
    _box("Caption text",
         _field("Text cleanup", "Changes how captions read, one per line: heard =&gt; shown. Whole words only, capitals "
                "ignored. For style, not mistakes: Español is translated from the cleaned text, but the speech model never sees it.",
                '<textarea data-k="screen_rules" placeholder="jesus\'s =&gt; jesus\'"></textarea>'),
         _field("Ignore these phrases", "One per line. A line is thrown away only when the whole of it is one of these. Common "
                "false phrases are already ignored.", '<textarea data-k="blocklist" placeholder="thanks for watching"></textarea>')),
    _box("Hallucination filters",
         _check("silent_text", "Drop short text that has no sound under it",
                "Whisper sometimes invents “Thank you.” over a quiet ending. This removes short text with almost no sound behind it."),
         _check("added_words", "Remove words added over silence" + _cost("medium"),
                "A second check removes ending words the model is very unsure of that have no sound under them. It never adds "
                "words. Transcribes most lines twice, so captions take longer."),
         _check("band_filter", "Over music, keep only text the model is sure of",
                "Drops guessed lyrics. Detection can also react to fast speech, so the <em>Recommended</em> profile leaves this off."),
         _check("mute_censored", "Mute censored words", "Leaves out a word the model writes with stars, like f***, and "
                "strong swear words. The rest of the line still shows."),
         _check("drop_annotations", "Hide sound descriptions like [Music] and ♪", "Whisper labels non-speech sounds. Viewers do not need them."),
         "<details><summary>More: filter thresholds</summary>",
         _field("Music needs the line to be louder than (dB)", "A quiet room can look steady too. Below this level nothing counts "
                "as music. Changing it turns Auto detection off.", _number("band_min_level_db", -60, 0, 1)),
         _field("Over music, drop text with confidence below", "The model's average log-probability (closer to 0 = surer). Raise "
                "toward 0 to drop more over music.", _number("band_min_logprob", -3, 0, 0.05)),
         _field('Not speech: drop if no-speech probability above <output data-out="max_no_speech"></output>',
                "The model's own guess that a segment is not speech. Lower = stricter.", _range("max_no_speech", 0.1, 1, 0.05)),
         _field('Low confidence: drop if average log-probability below <output data-out="min_logprob"></output>',
                "Applies everywhere, not only over music. Raise toward 0 = stricter.", _range("min_logprob", -3, 0, 0.1)),
         _field('Repetitive text: drop if compression ratio above <output data-out="max_compression"></output>',
                "Catches loops such as the same phrase repeated. Lower = stricter.", _range("max_compression", 1, 5, 0.1)),
         _field("Ignore results shorter than (words)", "Drops one-word scraps. 1 keeps everything.", _number("min_words", 0, 20, 1)),
         "</details>"),
    _box("Filtered out (viewers never see these)",
         '<div class="hint">Text the filters removed, with the reason. If real speech shows up here, loosen the filter named.</div>'
         '<div id="dropped"></div><div class="row"><button class="btn" id="bDropClear">Clear list</button></div>')))

ABOUT = _area(
    "about",
    _box("Version",
         '<div class="item"><span class="k">Installed</span><span class="v" id="versions"></span></div>'
         '<div class="item"><span class="k">Updates</span><span class="v" id="updateText" role="status">Not checked yet.</span>'
         '<button class="btn" id="bUpdate">Check for updates</button>'
         '<button class="btn" id="bInstall" style="display:none">Update</button></div>'),
    _box("This Mac",
         '<label class="check" id="loginRow"><input type="checkbox" id="loginOn"><span><b>Start at login</b>'
         '<small>Opens SundayBridge when this Mac user signs in, so scheduled captions can start.</small></span></label>'))

HTML = ('<section class="page" id="set"><nav id="side" aria-label="Settings areas">' + _menu("") + '</nav><div id="panels">'
        '<div id="setError" role="alert"></div><div id="setWarn"></div>'
        + APPEARANCE + AUDIO + LYRICS + PLANNING + SCHEDULE + LINK + CAMPUSES + COMPARE + ADVANCED + ABOUT + "</div></section>"
        '<div id="restartBar" role="status" hidden><span><b>Restart captions to apply your changes.</b>'
        '<small>Captions pause for a few seconds while they restart.</small></span>'
        '<button class="pill" id="bRestart">Restart now</button><button type="button" class="textlink" id="bRestartLater">Later</button></div>')

JS = r"""
  // ---- Advanced settings panels: remember which are open --------------------
  document.querySelectorAll('details.group').forEach(function(d){
    var k='sbGroup.'+d.dataset.group;
    try{if(localStorage.getItem(k)==='1')d.open=true;}catch(e){}
    d.addEventListener('toggle',function(){try{localStorage.setItem(k,d.open?'1':'0');}catch(e){}});
  });

  // ---- performance tags: rough load on this Mac for each choice ----------------
  // A choice missing here shows no tag. Estimates, not measurements.
  var COST={
    vad_mode:{energy:'light',neural:'medium'},
    model:{'mlx-community/whisper-large-v3-turbo':'heavy','mlx-community/whisper-small-mlx':'medium','mlx-community/whisper-base-mlx':'light'},
    translate:{marian:'light',llm:'heavy'},
    translate_model:{'mlx-community/Qwen2.5-7B-Instruct-4bit':'heavy','mlx-community/Qwen2.5-3B-Instruct-4bit':'medium',
      'mlx-community/Qwen3-4B-4bit':'medium','mlx-community/gemma-3-4b-it-4bit':'medium',
      'mlx-community/Qwen3-1.7B-4bit':'light','mlx-community/gemma-3-1b-it-4bit':'light'}
  };
  function costs(){
    document.querySelectorAll('[data-cost-for]').forEach(function(t){
      var k=t.getAttribute('data-cost-for'),el=document.querySelector('select[data-k="'+k+'"]');
      var v=el?el.value:'',lvl=(COST[k]||{})[v];
      if(k==='translate_model'){
        var tr=document.querySelector('select[data-k="translate"]');
        if(!tr||tr.value!=='llm')lvl='';else if(v==='')lvl='heavy';  // usual LLM is Qwen 7B
      }
      if(lvl)t.setAttribute('data-cost',lvl);
      t.hidden=!lvl;
    });
  }
  document.addEventListener('change',function(ev){if(ev.target.matches&&ev.target.matches('select[data-k]'))costs()});

  // ---- the gear menu and the side panel -----------------------------------
  var area='appearance';
  function each(sel,fn){Array.prototype.forEach.call(document.querySelectorAll(sel),fn)}
  function tabTo(name){
    each('[data-tab]',function(x){x.setAttribute('aria-pressed',x.getAttribute('data-tab')===name)});
    each('main>section.page',function(x){x.className='page'+(x.id===name?' on':'')});
    $('gear').style.background=name==='set'?'#ffffff2e':'';
  }
  function go(key){
    area=key;tabTo('set');menu(false);
    each('.area',function(x){x.className='area'+(x.getAttribute('data-area')===key?' on':'')});
    each('#side [data-go]',function(x){
      if(x.getAttribute('data-go')===key)x.setAttribute('aria-current','page');else x.removeAttribute('aria-current');
    });
    document.querySelector('main').scrollTop=0;
    campusAsked=false;
    if(key==='campuses'){shareSent='';share().catch(function(){})}
    if(key==='compare')compare({action:'refresh'},'Reading the versions…').catch(function(){});
    if(key==='campuses'&&S)loadCampuses();     // the list is read from the server each time the page opens
  }
  function menu(open){$('gearMenu').hidden=!open;$('gear').setAttribute('aria-expanded',open)}
  $('gear').onclick=function(){menu($('gearMenu').hidden)};
  document.addEventListener('click',function(e){if(!e.target.closest('.gearBox'))menu(false)});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')menu(false)});
  each('[data-go]',function(b){b.onclick=function(){go(b.getAttribute('data-go'))}});
  each('[data-quit]',function(b){b.onclick=function(){
    menu(false);
    if(!S||!S.can_quit){note('Quit works in the SundayBridge app. A server started by hand stops in Terminal.');return}
    askQuit();
  }});
  // also run when Quit is chosen from the Mac's menus while captions are live
  function askQuit(){
    var live=S&&S.engine.state==='running';
    sure('Quit SundayBridge?',live?'Captions are live. Quitting stops them on every phone.':'Scheduled captions will not start while it is closed.','Quit',
      function(){api('/api/quit',{}).catch(fail)});
  }

  // ---- every control with data-k is one setting ----------------------------
  var timers={},pending={};
  function save(k,v,delay){
    clearTimeout(timers[k]);pending[k]=true;
    timers[k]=setTimeout(function(){
      var o={};o[k]=v;
      api('/api/settings',o).then(function(s){delete pending[k];S=s;$('setError').textContent='';render()})
        .catch(function(e){delete pending[k];fail(e)});
    },delay||0);
  }
  var WHOLE=['lyrics_host','pco_client_id','model','language','file'];  // half-typed values do harm
  function typed(el){
    return el.tagName!=='SELECT'&&el.type!=='checkbox'&&el.type!=='number'&&WHOLE.indexOf(el.getAttribute('data-k'))<0;
  }
  each('[data-k]',function(el){
    var k=el.getAttribute('data-k');
    el.addEventListener(typed(el)?'input':'change',function(){
      var v=el.type==='checkbox'?el.checked:(el.type==='number'||el.type==='range')?parseFloat(el.value):el.value;
      if(typeof v==='number'&&isNaN(v))return;
      each('[data-out="'+k+'"]',function(o){o.textContent=v});
      marks(k,v);
      save(k,v,typed(el)?600:0);
    });
  });
  function place(id,share){$(id).style.left=Math.max(0,Math.min(100,share*100))+'%'}
  var MAXG=30;
  function marks(k,v){
    if(k==='threshold_db')place('mark',(v+80)/80);
    if(k==='vad_threshold')place('pmark',v);
    if(k==='band_gap_db'){
      place('mmark',(MAXG-v)/MAXG);$('msv').textContent=Math.round(MAXG-v);
      if(document.activeElement!==$('musSens'))$('musSens').value=Math.round(MAXG-v);
    }
  }
  $('musSens').addEventListener('input',function(){var v=MAXG-parseFloat(this.value);marks('band_gap_db',v);save('band_gap_db',v,400)});

  var profKey='',devKey='';
  function renderSettings(){
    var set=S.settings,e=S.engine;
    each('[data-k]',function(el){
      var k=el.getAttribute('data-k');
      if(document.activeElement===el||pending[k]||!(k in set)||k==='device')return;
      if(el.tagName==='SELECT'&&!el.querySelector('option[value="'+String(set[k]).replace(/"/g,'')+'"]')){var o=document.createElement('option');o.value=o.textContent=set[k];el.appendChild(o)}
      if(el.type==='checkbox')el.checked=!!set[k];else if(el.value!==String(set[k]))el.value=set[k];
    });
    each('[data-out]',function(o){o.textContent=set[o.getAttribute('data-out')]});
    costs();
    ['threshold_db','vad_threshold','band_gap_db'].forEach(function(k){if(!pending[k])marks(k,set[k])});
    $('setError').textContent=e.error||'';$('setWarn').textContent=e.warning||'';
    var needRestart=!!(e.pending_restart&&e.state!=='stopped');
    if(!needRestart)restartLater=false;
    $('restartBar').hidden=!needRestart||restartLater;
    var idle=e.state==='stopped',mon=e.state==='monitoring';
    $('bMon').disabled=!(idle||mon);$('bMon').textContent=mon?'Stop monitoring':'Monitor input only';
    if(idle){$('fill').style.width='0';$('db').textContent='— dBFS'}
    renderDevices();renderProfiles();renderAbout();renderLogo();
    ['campusListBox','campusBox','siteBox','transferBox','keyRow'].forEach(function(id){$(id).style.display=S.can_quit?'':'none'});
    $('campusNote').style.display=S.can_quit?'none':'';
    if(area==='campuses'&&!campusAsked)loadCampuses();
    $('linkText').textContent=link()+(S.public_url?'':' · this network only; no public link set up');
    $('relayText').textContent=S.public_url?S.relay_status+' · '+(e.viewers||0)+' watching':'Not set up';
    $('healthText').textContent=health()||'Appears once the public link is set up';
    document.querySelector('[data-copy=health]').disabled=!health();
  }
  function renderDevices(){
    var set=S.settings,isFile=set.source==='file',list=S.devices||[],sel=$('dev');
    $('devBox').style.display=isFile?'none':'';$('fileBox').style.display=isFile?'':'none';
    $('devErr').textContent=S.device_error||'';
    var key=JSON.stringify([list,set.device,set.channels]);
    if(key===devKey||document.activeElement===sel||pending.device)return;
    devKey=key;sel.textContent='';
    sel.appendChild(h('option',{value:'',text:'Auto (Dante if present)'}));
    list.forEach(function(d){sel.appendChild(h('option',{value:d.name,text:d.name+' ('+d.channels+' ch, '+d.rate+' Hz)'}))});
    // a chosen device that is unplugged stays listed, so it is not silently changed
    if(set.device&&!list.some(function(d){return d.name===set.device}))sel.appendChild(h('option',{value:set.device,text:set.device+' (not found)'}));
    sel.value=set.device||'';
    var d=list.filter(function(x){return x.name===set.device})[0]||list.filter(function(x){return /dante/i.test(x.name)})[0]||list[0];
    var n=Math.min(d?d.channels:2,64),box=$('chans'),chosen=set.channels||[0];box.textContent='';
    for(var i=0;i<n;i++)(function(i){
      box.appendChild(h('button',{type:'button',text:i+1,class:chosen.indexOf(i)>=0?'on':'','aria-pressed':chosen.indexOf(i)>=0,on:function(){
        var c=chosen.slice(),j=c.indexOf(i);
        if(j>=0){if(c.length>1)c.splice(j,1)}else c.push(i);
        save('channels',c.sort(function(a,b){return a-b}));
      }}));
    })(i);
  }
  function renderProfiles(){
    var names=S.profiles||[],active=S.profile,sel=$('profSel'),key=JSON.stringify([names,active]);
    $('profState').textContent=active?'In use now: '+active:'In use now: unsaved changes';
    if(key!==profKey&&document.activeElement!==sel){
      profKey=key;var keep=sel.value;sel.textContent='';
      names.forEach(function(n){sel.appendChild(h('option',{value:n,text:n}))});
      sel.value=names.indexOf(keep)>=0?keep:(active||names[0]);
    }
    $('bProfDel').disabled=sel.value==='Recommended';
  }
  $('profSel').onchange=function(){$('bProfDel').disabled=this.value==='Recommended'};
  function profile(action,name){
    Object.keys(timers).forEach(function(k){clearTimeout(timers[k]);delete pending[k]});  // a pending edit must not land on top
    api('/api/profile',{action:action,name:name}).then(function(s){S=s;render()}).catch(fail);
  }
  $('bProfApply').onclick=function(){profile('apply',$('profSel').value)};
  $('bProfDel').onclick=function(){var n=$('profSel').value;sure('Delete the profile "'+n+'"?','This cannot be undone.','Delete',function(){profile('delete',n)})};
  $('bProfSave').onclick=function(){
    var n=$('profName').value.trim();
    if(!n){fail(new Error('Type a name for the profile first.'));return}
    var save=function(){profile('save',n);$('profName').value=''};
    if((S.profiles||[]).indexOf(n)>=0)sure('Replace the profile "'+n+'"?','The current settings are saved over it.','Replace',save);else save();
  };
  $('bMon').onclick=function(){act(S.engine.state==='monitoring'?'/api/stop':'/api/monitor')};
  var restartLater=false;
  $('bRestart').onclick=function(){$('restartBar').hidden=true;act('/api/restart')};
  $('bRestartLater').onclick=function(){restartLater=true;$('restartBar').hidden=true};
  $('bDropClear').onclick=function(){$('dropped').textContent=''};

  var KINDS=[['logo','Logo'],['submark','Submark']];
  function renderLogo(){
    KINDS.forEach(function(k){
      var kind=k[0],cap=k[1],has=!!S.settings[kind+'_type'],img=$(kind+'Prev'),u=kind+'?v='+S.settings[kind+'_ver'];
      if(has){if(img.getAttribute('src')!==u)img.src=u}else img.removeAttribute('src');
      img.style.display=has?'block':'none';
      // in the Mac app the picture is chosen the same way; a browser keeps its own file box
      $(kind+'File').style.display=S.can_quit?'none':'';$('b'+cap+'Pick').style.display=S.can_quit?'':'none';
      $('no'+cap).style.display=has?'none':'';$('b'+cap+'Del').disabled=!has;
    });
    each('[data-set]',function(b){b.setAttribute('aria-pressed',b.getAttribute('data-val')===S.settings[b.getAttribute('data-set')])});
    $('accentPick').style.display=S.settings.accent_style==='custom'?'':'none';
  }
  each('[data-set]',function(b){b.onclick=function(){
    var o={};o[b.getAttribute('data-set')]=b.getAttribute('data-val');
    api('/api/settings',o).then(function(s){S=s;render()}).catch(fail);
  }});
  KINDS.forEach(function(k){
    var kind=k[0],cap=k[1];
    $(kind+'File').onchange=function(){
      var f=this.files[0];this.value='';
      if(!f)return;
      if(f.size>2*1024*1024){fail(new Error('The picture must be under 2 MB.'));return}
      fetch('/api/'+kind,{method:'POST',headers:{'X-Requested-With':'operator','Content-Type':'application/octet-stream'},body:f})
        .then(function(r){return r.json().then(function(j){if(!r.ok)throw new Error(j.error||('HTTP '+r.status));return j})})
        .then(function(s){S=s;render()}).catch(fail);
    };
    $('b'+cap+'Pick').onclick=function(){
      var b=this;b.disabled=true;
      api('/api/'+kind+'/pick',{}).then(function(s){b.disabled=false;S=s;render()}).catch(function(e){b.disabled=false;fail(e)});
    };
    $('b'+cap+'Del').onclick=function(){act('/api/'+kind+'/delete')};
  });

  // the meters and the filtered-out list, fed by the live events
  function meter(ev){
    if(area!=='audio'&&area!=='advanced')return;
    $('fill').style.width=Math.max(0,Math.min(100,(ev.db+80)/80*100))+'%';$('fill').className=ev.speaking?'sp':'';
    $('db').textContent=ev.db.toFixed(1)+' dBFS';
    if(ev.gap==null){$('mfill').style.width='0';$('mv').textContent='steadiness: waiting for audio';$('musState').textContent=''}
    else{
      $('mfill').style.width=Math.max(0,Math.min(100,(MAXG-ev.gap)/MAXG*100))+'%';$('mfill').className=ev.music?'on':'';
      $('mv').textContent='steadiness: '+(MAXG-ev.gap).toFixed(0);$('musState').textContent=ev.music?'Now: music.':'Now: no music.';
    }
    $('pfill').style.width=ev.prob==null?'0':(ev.prob*100)+'%';
    $('pv').textContent=ev.prob==null?'voice probability: off (loudness only)':'voice probability: '+ev.prob.toFixed(2);
  }
  function dropped(ev){
    var box=$('dropped');box.appendChild(h('div',{},ev.text,h('small',{text:ev.reason})));
    while(box.children.length>80)box.removeChild(box.firstChild);
    box.scrollTop=box.scrollHeight;
  }

  // ---- campuses ------------------------------------------------------------
  var campusTimer=null,campusAsked=false,campusAsk=0,campusBusy=false;
  $('bCampus').onclick=function(){setUp(false)};
  $('bCampusOther').onclick=function(){setUp(true)};
  $('bCampusFile').onclick=function(){useFile()};
  function server(){
    var url=null;try{url=S.public_url?new URL(S.public_url):null}catch(e){}
    var ip=url&&url.hostname.match(/^(\d+\.\d+\.\d+\.\d+)\.sslip\.io$/);
    return S.settings.droplet||(url?'root@'+(ip?ip[1]:url.hostname):'');
  }
  // what is on the server now; with no address yet, or no answer, the address can be typed
  function loadCampuses(typed){
    if(!S||!S.can_quit)return;
    campusAsked=true;
    var box=$('campusList'),mine=++campusAsk,host=typed||server();
    function askFor(why){
      box.textContent='';
      if(why)box.appendChild(h('div',{style:'color:var(--red)',text:why}));
      var i=h('input',{type:'text',id:'listHost',autocomplete:'off',autocapitalize:'off',spellcheck:'false'});i.value=host;
      box.appendChild(h('label',{class:'field'},h('b',{text:'Relay server'}),h('small',{text:'The droplet, as root@ and its address.'}),i));
      box.appendChild(h('button',{class:'btn',id:'bCampusList',text:'Show campuses',on:function(){if(i.value.trim())loadCampuses(i.value.trim())}}));
    }
    if(!host){askFor('');return}
    box.textContent='Looking at the server…';
    api('/api/campus',{action:'list',host:host}).then(function(r){
      if(mine!==campusAsk)return;
      box.textContent='';
      if(!r.campuses.length)box.appendChild(h('div',{class:'dim',text:'No campuses yet.'}));
      r.campuses.forEach(function(c){
        var b=h('button',{class:'btn campusRemove',text:'Remove','aria-label':'Remove '+c.name,on:function(){removeCampus(r,c)}});
        b.disabled=campusBusy;
        box.appendChild(h('div',{class:'item'},h('span',{class:'k',text:c.name}),h('span',{class:'v',text:c.mine?'This Mac':''}),b));
      });
    }).catch(function(e){if(mine===campusAsk)askFor(e.message)});
  }
  function removeCampus(list,c){
    var d=open('Remove '+c.name),body=h('div',{class:'stack'});d.appendChild(body);
    [list.domain?'Its public link, https://'+list.domain+'/'+c.name+'/, stops working.':'Its public link stops working.',
     c.mine?'This Mac publishes there now. It will stop sending captions to the public link.'
           :'The Mac using it will show the public link as offline. Captions still work on its own network.',
     'Every other campus is updated and restarted, so do this outside service times.',
     'If DigitalOcean has an Uptime check for it, delete that there, or it will keep alerting.'
    ].forEach(function(t){body.appendChild(h('div',{text:t}))});
    var typed=h('input',{type:'text',id:'removeTyped',autocomplete:'off',autocapitalize:'off',spellcheck:'false'});
    body.appendChild(h('label',{class:'field'},h('b',{text:'To go ahead, type '+c.name}),typed));
    var said=h('div',{style:'color:var(--red)'});
    var go=h('button',{class:'pill',id:'bRemoveGo',text:'Remove '+c.name,on:function(){
      go.disabled=true;said.textContent='';
      api('/api/campus',{action:'remove',host:list.host,name:c.name,typed:typed.value})
        .then(function(){close();campusBusy=true;watchCampus()}).catch(function(e){go.disabled=false;said.textContent=e.message});
    }});
    go.disabled=true;
    typed.oninput=function(){go.disabled=typed.value.trim()!==c.name};
    d.appendChild(said);d.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},go));
    typed.focus();
  }
  function setUp(otherMac){
    var url=null;try{url=S.public_url?new URL(S.public_url):null}catch(e){}
    var domain=url?url.hostname:'',ip=domain.match(/^(\d+\.\d+\.\d+\.\d+)\.sslip\.io$/);
    var d=open(otherMac?'Make a file for another Mac':'Set up this campus');
    function field(label,help,value,id){
      var i=h('input',{type:'text',id:id,autocomplete:'off',autocapitalize:'off',spellcheck:'false'});i.value=value||'';
      d.appendChild(h('label',{class:'field'},h('b',{text:label}),h('small',{text:help}),i));return i;
    }
    var name=field('Campus','The last part of its link: lower-case letters, numbers and hyphens, like north.','','campusNew');
    var host=field('Relay server','The droplet, as root@ and its address.',S.settings.droplet||(ip?'root@'+ip[1]:''),'campusHost');
    var dom=field('Domain of the link','Keep the one your other campuses use.',domain,'campusDomain');
    var out=h('div',{id:'campusCheck',role:'status'});
    var next=h('button',{class:'pill',id:'bCampusCheck',text:'Check the server'});
    d.appendChild(out);d.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},next));
    function reset(){out.textContent='';next.style.display=''}
    [name,host,dom].forEach(function(i){i.oninput=reset;i.onchange=reset});
    next.onclick=function(){
      var body={action:'check',name:name.value.trim().toLowerCase(),host:host.value,domain:dom.value,other_mac:otherMac};
      next.disabled=true;out.textContent='Looking at the server…';
      api('/api/campus',body).then(function(c){
        next.disabled=false;next.style.display='none';out.textContent='';
        out.appendChild(h('div',{class:'dim',text:'On the server now: '+(c.campuses.join(', ')||'no campuses yet')+'.'}));
        c.warnings.forEach(function(w){out.appendChild(h('p',{style:'color:var(--red);font-weight:600',text:'Warning: '+w}))});
        var typed=null;
        if(c.warnings.length){
          typed=h('input',{type:'text',id:'campusTyped',autocomplete:'off','aria-label':'Type the campus name to go ahead'});
          out.appendChild(h('label',{class:'field'},h('b',{text:'To go ahead, type '+c.name}),typed));
        }
        var go=h('button',{class:'pill',id:'bCampusGo',text:'Set up '+c.name,on:function(){
          go.disabled=true;
          var send={action:'deploy',name:c.name,host:c.host,domain:c.domain,other_mac:body.other_mac,typed:typed?typed.value:''};
          api('/api/campus',send).then(function(){close();campusBusy=true;watchCampus()})
            .catch(function(e){go.disabled=false;note.textContent=e.message});
        }}),note=h('div',{style:'color:var(--red)'});
        out.appendChild(note);out.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},go));
      }).catch(function(e){next.disabled=false;out.textContent=e.message});
    };
    name.focus();
  }
  $('bSiteUpdate').onclick=function(){
    var box=$('campusState');box.textContent='';$('bSiteUpdate').disabled=true;
    box.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
    api('/api/campus',{action:'site_update',host:server()}).then(function(){campusBusy=true;watchCampus()})
      .catch(function(e){$('bSiteUpdate').disabled=false;box.appendChild(h('div',{style:'color:var(--red)',text:e.message}))});
  };
  // the website for every campus: its registration in Planning Center, and its own address
  $('bSite').onclick=function(){
    var url=null;try{url=S.public_url?new URL(S.public_url):null}catch(e){}
    var d=open('Set up the website'),said=h('div',{style:'color:var(--red)',role:'alert'}),back=h('code');
    function field(label,help,value,id,type){
      var i=h('input',{type:type||'text',id:id,autocomplete:'off',autocapitalize:'off',spellcheck:'false'});i.value=value||'';
      d.appendChild(h('label',{class:'field'},h('b',{text:label}),h('small',{},help),i));return i;
    }
    var at=field('Website address','Its own address, not the one phones use. With your own domain, first add an A record for it that points at the server.',url?'monitor.'+url.hostname:'','siteAddress');
    function address(){return at.value.trim().replace(/^https?:\/\//,'').replace(/\/.*$/,'').toLowerCase()}
    function show(){back.textContent='https://'+(address()||'…')+'/callback'}
    at.oninput=show;show();
    d.appendChild(h('div',{class:'field'},h('b',{text:'Register it in Planning Center'}),h('small',{},'An Organization Administrator opens ',
      h('a',{href:'https://api.planningcenteronline.com/oauth/applications',target:'_blank',rel:'noopener noreferrer',style:'color:inherit',text:'the developer page ↗'}),
      ', adds a new OAuth application, and gives it this callback address:'),back));
    var id=field('Client ID','From that new application, not the one this Mac uses. Set up already? Leave this and the Secret blank to keep the saved ones.','','siteId');
    var secret=field('Secret','Goes only to your server. It is not kept on this Mac.','','siteSecret','password');
    var host=field('Relay server','The droplet, as root@ and its address.',server(),'siteHost');
    var go=h('button',{class:'pill',id:'bSiteGo',text:'Set up the website',on:function(){
      go.disabled=true;said.textContent='';
      api('/api/campus',{action:'site',host:host.value,address:address(),client_id:id.value,client_secret:secret.value})
        .then(function(){close();campusBusy=true;watchCampus()}).catch(function(e){go.disabled=false;said.textContent=e.message});
    }});
    d.appendChild(said);d.appendChild(h('div',{class:'row',style:'justify-content:flex-end'},go));
  };
  // this Mac's key for the relay server
  $('bKey').onclick=function(){
    var d=open('SSH key for the relay server'),body=h('div',{class:'stack'});d.appendChild(body);
    var url=null;try{url=S.public_url?new URL(S.public_url):null}catch(e){}
    var ip=url&&url.hostname.match(/^(\d+\.\d+\.\d+\.\d+)\.sslip\.io$/);
    function show(k){
      body.textContent='';
      if(!k.key){
        body.appendChild(h('div',{text:'This Mac has no SSH key yet. The key is how it signs in to your server without a password.'}));
        var make=h('button',{class:'pill',id:'bKeyMake',text:'Create a key',on:function(){
          make.disabled=true;api('/api/campus',{action:'make_key'}).then(show).catch(function(e){make.disabled=false;said.textContent=e.message});
        }}),said=h('div',{style:'color:var(--red)'});
        body.appendChild(make);body.appendChild(said);return;
      }
      body.appendChild(h('div',{text:'This Mac has a key. If the server does not know it yet, open your droplet on DigitalOcean, go to Access, launch the Droplet Console, then paste this and press Return:'}));
      var cmd=h('textarea',{id:'keyCommand',readonly:'','aria-label':'Command for the server console'});cmd.value=k.command;body.appendChild(cmd);
      var copy=h('button',{class:'btn',text:'Copy command',on:function(){
        cmd.select();var ok=function(){copy.textContent='Copied'};
        if(navigator.clipboard)navigator.clipboard.writeText(cmd.value).then(ok,function(){if(document.execCommand('copy'))ok()});
        else if(document.execCommand('copy'))ok();
      }});
      var only=h('button',{class:'btn',id:'bKeyOnly',text:'Copy key only',on:function(){
        var t=h('textarea',{readonly:''});t.value=k.key;body.appendChild(t);t.select();
        var done=function(){only.textContent='Key copied';t.remove()};
        if(navigator.clipboard)navigator.clipboard.writeText(k.key).then(done,function(){if(document.execCommand('copy'))done()});
        else if(document.execCommand('copy'))done();
      }});
      body.appendChild(h('div',{class:'row'},copy,only));
      body.appendChild(h('div',{class:'dim',text:'It ends by showing the server’s fingerprint (starts SHA256:). Keep the console open until the test below passes.'}));
      var host=h('input',{type:'text',id:'keyHost',autocomplete:'off',autocapitalize:'off',spellcheck:'false'});
      host.value=S.settings.droplet||(ip?'root@'+ip[1]:'');
      body.appendChild(h('label',{class:'field'},h('b',{text:'Relay server'}),host));
      var out=h('div',{id:'keyResult',role:'status'});
      var test=h('button',{class:'pill',id:'bKeyTest',text:'Test the connection',on:function(){
        test.disabled=true;out.textContent='Connecting…';
        api('/api/campus',{action:'test',host:host.value}).then(function(){
          test.disabled=false;out.textContent='Connected. This Mac can set up campuses.';
        }).catch(function(e){
          test.disabled=false;out.textContent=e.message;
          if(/recognise the server/.test(e.message))ask(out,host.value);
        });
      }});
      body.appendChild(test);body.appendChild(out);
    }
    // a server this Mac has never seen: the person compares fingerprints before it is trusted
    function ask(out,host){
      out.textContent='This Mac has not connected to that server before.';
      api('/api/campus',{action:'fingerprint',host:host}).then(function(r){
        out.appendChild(h('p',{text:'It shows this fingerprint. Does it match the one in the droplet console?'}));
        out.appendChild(h('code',{text:r.fingerprint}));
        out.appendChild(h('div',{class:'row'},h('button',{class:'btn',id:'bTrust',text:'It matches: trust this server',on:function(){
          api('/api/campus',{action:'trust',host:host,fingerprint:r.fingerprint}).then(function(){$('bKeyTest').click()})
            .catch(function(e){out.textContent=e.message});
        }})));
      }).catch(function(e){out.textContent=e.message});
    }
    api('/api/campus',{action:'key'}).then(show).catch(function(e){body.textContent=e.message});
  };
  function watchCampus(){
    clearTimeout(campusTimer);
    api('/api/campus').then(showCampus).catch(function(){campusTimer=setTimeout(watchCampus,3000)});
  }
  function showCampus(job){
    var box=$('campusState');box.textContent='';
    var ended=campusBusy&&!job.running;campusBusy=job.running;
    $('bCampus').disabled=$('bCampusOther').disabled=$('bCampusFile').disabled=$('bSite').disabled=$('bSiteUpdate').disabled=job.running;
    each('.campusRemove',function(b){b.disabled=job.running});
    if(job.running){box.appendChild(h('div',{text:'Working on the server. This can take a few minutes; leave the app open.'}));campusTimer=setTimeout(watchCampus,2000);return}
    if(ended){load();if(area==='campuses')loadCampuses()}
    if(job.error){box.appendChild(h('div',{style:'color:var(--red)',text:'That didn’t work: '+job.error}));return}
    var r=job.done;if(!r)return;
    if(r.removed){
      box.appendChild(h('div',{},h('strong',{text:r.removed+' was removed.'})));
      if(r.mine)box.appendChild(h('div',{text:'This Mac no longer sends captions to the public link.'}));
      box.appendChild(h('div',{text:'If it had an Uptime check in DigitalOcean, delete it there.'}));
      return;
    }
    if(r.site_updated||(r.site&&!r.claim)){
      box.appendChild(h('div',{},h('strong',{text:'The website is updated.'})));
      box.appendChild(h('div',{text:'Refresh it in your browser to see the new version.'}));
      return;
    }
    if(r.site){
      box.appendChild(h('div',{},h('strong',{text:'The website is set up.'})));
      box.appendChild(h('div',{text:'Its address: '+r.site}));
      box.appendChild(h('div',{text:'Open it with this button first and sign in: that makes you the owner. It works once, for a day, so don’t share it. Then add everyone else under Settings, Sign-ins.'}));
      box.appendChild(h('a',{class:'btn',id:'siteClaim',href:r.claim,target:'_blank',rel:'noopener noreferrer',text:'Open and sign in ↗'}));
      return;
    }
    box.appendChild(h('div',{},h('strong',{text:r.name+' is set up.'})));
    box.appendChild(h('div',{text:'Link for phones: '+r.link}));
    box.appendChild(h('div',{text:'Uptime check link (add it in DigitalOcean): '+r.health}));
    if(r.file==='relay.json')box.appendChild(h('div',{text:'This Mac now sends its captions there.'}));
    else{
      box.appendChild(h('div',{text:'Take the file '+r.file+' to that Mac (AirDrop or a USB stick), then there open Settings, Campuses and choose “Use a campus file on this Mac”. It holds the campus key, so delete other copies afterwards.'}));
      box.appendChild(h('button',{class:'btn',text:'Show the file in Finder',on:function(){api('/api/campus',{action:'reveal',name:r.name}).catch(fail)}}));
    }
  }
  // the Mac opens the file window itself, outside the app
  function useFile(){
    var b=$('bCampusFile');
    var pick=function(){
      b.disabled=true;
      api('/api/campus',{action:'pick'}).then(function(r){
        b.disabled=false;if(r.link){$('campusState').textContent='This Mac now sends its captions to '+r.link;load()}
      }).catch(function(e){b.disabled=false;fail(e)});
    };
    if(S.public_url)sure('Replace this Mac’s link?','It publishes to '+S.public_url+' now. The link in the campus file takes its place.','Choose file',pick);
    else pick();
  }
  watchCampus();

  // ---- settings as a file --------------------------------------------------
  function transfer(action){
    var said=$('transferState'),buttons=[$('bExport'),$('bImport'),$('bImportUndo')];
    function busy(on){buttons.forEach(function(b){b.disabled=on})}
    function failed(e){busy(false);said.textContent=e.message}
    function send(a,then){busy(true);api('/api/transfer',{action:a}).then(function(r){busy(false);then(r)}).catch(failed)}
    said.textContent='';
    send(action,function(r){
      if(r.saved){said.textContent='Saved to '+r.saved;return}
      if(!r.changes)return;                                   // the file window was cancelled
      if(!r.changes.length){said.textContent='This Mac already matches that file.';return}
      var undo=action==='undo',source=(r.from?'From '+r.from+'. ':'')+(r.made?'Saved '+r.made.replace('T',' at ')+'. ':'');
      sure(undo?'Undo the last import?':'Import these settings?',(undo?'':source)+'This changes: '+r.changes.join(', ')+'.',
        undo?'Undo':'Import',function(){
          send('apply',function(){said.textContent=undo?'The last import was undone.':'Settings imported.';load()});
        });
    });
  }
  var shareSent='';
  function share(action){
    return api('/api/share',{action:action||'get'}).then(function(r){
      $('shareRow').style.display=r.can_send?'':'none';
      $('shareState').textContent=shareSent||r.message;
      return r;
    });
  }
  $('bShare').onclick=function(){
    shareSent='';
    share().then(function(r){
      sure('Send settings to all campuses?','Sends: '+r.sends.join(', ')+'. Each campus replaces its own with these when its captions are off. '+
        'Not sent: weekend words, audio input, speech threshold, campus name, banner, schedule, names, lyrics and the server link.','Send',function(){
          $('bShare').disabled=true;$('shareState').textContent='Sending…';
          share('send').then(function(){
            shareSent='Sent. Campuses pick it up within 5 minutes.';$('shareState').textContent=shareSent;$('bShare').disabled=false;
          }).catch(function(e){$('bShare').disabled=false;$('shareState').textContent=e.message});
        });
    }).catch(fail);
  };
  $('bExport').onclick=function(){transfer('export')};
  $('bImport').onclick=function(){transfer('pick')};
  $('bImportUndo').onclick=function(){transfer('undo')};

  // ---- compare settings ------------------------------------------------------
  var C=null,ticked={},cmpAll=false,cmpBusy=false;
  function stamp(iso){
    var d=new Date(iso),o={month:'short',day:'numeric',hour:'numeric',minute:'2-digit'};
    if(isNaN(d))return '';
    if(d.getFullYear()!==new Date().getFullYear())o.year='numeric';
    return d.toLocaleString([],o);
  }
  function differing(){
    var out=[];(C?C.groups:[]).forEach(function(g){g.rows.forEach(function(r){if(r.differs)out.push(r)})});return out;
  }
  function compare(body,doing){
    cmpBusy=true;$('cmpSaid').textContent=doing||'';drawCompare();
    return api('/api/versions',body).then(function(r){
      cmpBusy=false;C=r;$('cmpSaid').textContent='';
      // a row that no longer differs must not stay ticked out of sight
      var now={};differing().forEach(function(x){if(ticked[x.key])now[x.key]=true});ticked=now;
      drawCompare();return r;
    }).catch(function(e){cmpBusy=false;$('cmpSaid').textContent=e.message;drawCompare();throw e});
  }
  function drawCompare(){
    var list=$('cmpList'),sel=$('cmpPick'),diff=differing(),newest=C&&C.versions.length?C.versions[0].n:0,about='';
    list.textContent='';sel.textContent='';
    if(C&&!newest&&!cmpBusy)$('cmpSaid').textContent='No versions yet. The first one holds every setting listed here.';
    (C?C.versions:[]).forEach(function(v){
      sel.appendChild(h('option',{value:v.n,text:'Version '+v.n+' · '+stamp(v.made)+(v.note?' · '+v.note:'')}));
      if(v.n===C.n)about=(v.note?'“'+v.note+'” ':'')+'Saved '+stamp(v.made)+(v.from?' from '+v.from:'')+'.';
    });
    $('cmpAbout').textContent=about;
    sel.hidden=!newest;sel.disabled=cmpBusy;$('bCmpRefresh').disabled=cmpBusy;if(newest)sel.value=C.n;
    $('bCmpDiff').textContent='Differences'+(newest?' ('+diff.length+')':'');
    $('bCmpDiff').setAttribute('aria-pressed',!cmpAll);$('bCmpAll').setAttribute('aria-pressed',cmpAll);
    $('cmpBar').hidden=!C||(newest>0&&!diff.length&&!C.undo);
    if(!C)return;
    if(C.unknown)list.appendChild(h('div',{style:'color:#f2c14e',text:'Version '+C.n+' has '+(C.unknown===1?'1 setting':C.unknown+' settings')+' this app doesn’t know. Update SundayBridge on this Mac to see '+(C.unknown===1?'it.':'them.')}));
    if(newest&&!diff.length&&!cmpAll)list.appendChild(h('div',{class:'box',style:'padding:28px 16px;text-align:center'},h('b',{style:'font-size:15px',text:'This Mac matches version '+C.n}),h('span',{class:'dim',text:'Change any setting and it shows up here.'})));
    C.groups.forEach(function(g){
      var rows=g.rows.filter(function(r){return cmpAll||!newest||r.differs});
      if(!rows.length)return;
      var body=h('tbody');
      rows.forEach(function(r){
        var box=null;
        if(r.differs){
          box=h('input',{type:'checkbox','data-cmp':r.key});box.checked=!!ticked[r.key];
          box.onchange=function(){if(box.checked)ticked[r.key]=true;else delete ticked[r.key];cmpButtons()};
        }
        body.appendChild(h('tr',r.differs?{class:'differs'}:{},
          h('th',{scope:'row'},h('label',{},box||(newest?h('span',{class:'gap'}):null),h('span',{text:r.name}))),
          h('td',{class:'mine'},r.mine,r.mine_note?h('small',{text:r.mine_note}):null),
          newest?h('td',{},r.theirs,r.theirs_note?h('small',{text:r.theirs_note}):null):null));
      });
      list.appendChild(h('table',{class:'cmp'},h('thead',{},h('tr',{},h('th',{scope:'col',text:g.name}),h('th',{scope:'col',text:'This Mac'}),
        newest?h('th',{scope:'col',text:'Version '+C.n}):null)),body));
    });
    cmpButtons();
  }
  function cmpButtons(){
    var diff=differing(),newest=C.versions.length?C.versions[0].n:0,on=diff.filter(function(r){return ticked[r.key]}),old=C.n!==newest;
    $('cmpState').textContent=!newest?'':on.length?on.length+' of '+diff.length+' ticked':!diff.length?'':old?'Tick what to take from version '+C.n:'Tick what to save or replace';
    $('bCmpTick').hidden=!diff.length||!newest;$('bCmpTick').textContent=on.length===diff.length?'Untick all':'Tick all';
    $('bCmpUse').hidden=!diff.length;$('bCmpUse').textContent='Use version '+C.n+' here';
    $('bCmpUse').disabled=cmpBusy||!on.some(function(r){return r.usable});
    $('bCmpSave').hidden=!C.can_save||old||(newest>0&&!diff.length);$('bCmpSave').textContent='Save as version '+(newest+1);
    $('bCmpSave').disabled=cmpBusy||(newest>0&&!on.length);
    $('bCmpUndo').hidden=!C.undo||cmpBusy;
    if(C.undo)$('bCmpUndo').textContent='Undo using version '+C.undo.n;
  }
  $('cmpPick').onchange=function(){ticked={};compare({action:'get',n:+this.value}).catch(function(){})};
  $('bCmpRefresh').onclick=function(){compare({action:'refresh'},'Reading the versions…').catch(function(){})};
  $('bCmpDiff').onclick=function(){cmpAll=false;drawCompare()};
  $('bCmpAll').onclick=function(){cmpAll=true;drawCompare()};
  $('bCmpTick').onclick=function(){
    var diff=differing(),all=diff.every(function(r){return ticked[r.key]});ticked={};
    if(!all)diff.forEach(function(r){ticked[r.key]=true});
    drawCompare();
  };
  function names(rows){
    var some=rows.slice(0,6).map(function(r){return r.name}).join(', ');
    return some+(rows.length>6?' and '+(rows.length-6)+' more':'');
  }
  $('bCmpUse').onclick=function(){
    var on=differing().filter(function(r){return ticked[r.key]}),take=on.filter(function(r){return r.usable}),left=on.length-take.length,n=C.n;
    sure('Use version '+n+' on this Mac?','Changes '+names(take)+'.'+(left?' '+left+' ticked can’t be taken with this app’s version.':'')+' You can undo it.','Use it',function(){
      compare({action:'use',n:n,keys:take.map(function(r){return r.key})},'Changing this Mac…').then(function(){
        $('cmpSaid').textContent='This Mac now uses '+(take.length===1?'that setting':'those '+take.length+' settings')+' from version '+n+'.';load();
      }).catch(function(){});
    });
  };
  $('bCmpUndo').onclick=function(){
    var n=C.undo.n,at=C.n;
    sure('Undo using version '+n+'?','Puts back what this Mac had before for those settings.','Undo',function(){
      compare({action:'undo',n:at},'Putting them back…').then(function(){$('cmpSaid').textContent='Undone.';load()}).catch(function(){});
    });
  };
  $('bCmpSave').onclick=function(){
    var base=C.versions.length?C.n:0,on=differing().filter(function(r){return ticked[r.key]}),every=[];
    C.groups.forEach(function(g){g.rows.forEach(function(r){every.push(r.key)})});
    var note=h('input',{type:'text',id:'cmpNote',maxlength:200,'aria-label':'Comment',placeholder:'What it improves, or why (optional)'});
    sure('Save as version '+(base+1)+'?',base?'Version '+base+' with these from this Mac: '+names(on)+'.':'The first version holds all '+every.length+' settings from this Mac.','Save',function(){
      compare({action:'save',n:base,keys:base?on.map(function(r){return r.key}):every,note:note.value},'Saving…').then(function(r){
        $('cmpSaid').textContent='Saved as version '+r.n+'.';
      }).catch(function(){});
    });
    $('dialog').insertBefore(note,$('dialog').lastChild);note.focus();
    note.onkeydown=function(e){if(e.key==='Enter')$('sureYes').click()};
  };

  // ---- about this copy -----------------------------------------------------
  function renderAbout(){
    $('versions').textContent='server '+S.versions.server+' · live '+S.versions.live;
    $('loginRow').style.display=S.login===null||S.login===undefined?'none':'';
    $('loginOn').checked=!!S.login;
    if(S.packaged)renderUpdate();
  }
  var asked='';  // the version the person has already been asked about
  function renderUpdate(){
    var u=S.update||{},free=S.can_quit&&u.available&&!u.stage;
    $('updateText').textContent=u.stage?u.stage+(u.stage==='Downloading'?' '+u.percent+'%':'…'):
      u.error?u.error:u.available?'Version '+u.available+' is available.':u.checked?'You have the latest version.':'Not checked yet.';
    $('bUpdate').disabled=!!u.stage;
    $('bInstall').style.display=free?'':'none';
    $('bInstall').textContent='Update to '+u.available;
    // asked once for each new version, never over another question or while captions are live
    if(free&&asked!==u.available&&S.engine.state!=='running'&&S.engine.state!=='loading'&&$('veil').style.display!=='flex'){
      asked=u.available;askUpdate();$('sureNo').textContent='Later';
    }
  }
  function askUpdate(){
    sure('Update to '+S.update.available+'?','SundayBridge closes and opens again. This takes a few minutes. macOS may ask you '+
      'to allow it again afterward, so stay at this Mac until it is back.','Update',
      function(){api('/api/update-install',{}).then(function(s){S=s;render()}).catch(fail)});
  }
  $('bInstall').onclick=askUpdate;
  $('loginOn').onchange=function(){api('/api/login',{on:this.checked}).then(function(s){S=s;render()}).catch(fail)};
  $('bUpdate').onclick=function(){
    var b=this;b.disabled=true;$('updateText').textContent='Checking…';
    api('/api/update-check',{}).then(function(u){
      b.disabled=false;
      if(S.packaged){S.update=u;renderUpdate();return}
      $('updateText').textContent=u.error?'Could not check: '+u.error:
        u.behind?'Version '+u.latest+' is available. Outside a service: quit, run git pull in the project folder, and open the app again.':
        'You have the latest version.';
    }).catch(function(e){b.disabled=false;$('updateText').textContent='Could not check: '+e.message});
  };
"""
