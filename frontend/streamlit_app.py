"""Agora Mind: prepare a negotiation, practise it, see how it went.

The UI contract (labels, keys, messages) is in CLAUDE.md. Every backend call
goes through api.py; the backend owns every rule and every computed fact
(verdicts, limits, best values, readiness steps, above_floor). This page turns
them into words and draws the numbers it was given.
"""

import string

import streamlit as st

import api

# --- words (CLAUDE.md, UI contract) ---

BRAND_NAME = "Agora Mind"

NO_SCENARIOS = "No negotiations yet. Start with New negotiation."
NO_TRIES = "No tries yet. Start practising to make your first one."
NO_ARGUMENTS = (
    "No arguments yet. Write the two or three things you most want them to hear."
)
SCRIPTED_REPLY = "The AI counterpart is offline, so this reply is scripted."
ANALYTICS_NOTE = "Anonymous usage analytics: counts only, never what you type."
PRACTICE_NOTE = (
    "Sent messages stay in this chat. To redo a round, choose "
    "**Try a different answer here** below your message."
)
NOT_A_NUMBER = (
    "'{typed}' isn't a number. Type the amount as digits, like 18,000 or 18k."
)
NUMBERS_CAPTION = "Use Edit to change your numbers or make a copy."

KIND_LABELS = {
    "JOB_TERMS": "Job terms",
    "PURCHASE": "Purchase",
    "FREELANCE": "Freelance",
}
KIND_NAMES = {**KIND_LABELS, "OTHER": "Other"}  # in Edit; OTHER shows its label
DIFFICULTY_LABELS = {"EASY": "Easy", "MEDIUM": "Medium", "HARD": "Hard"}
ROUNDS_BY_DIFFICULTY = {"EASY": 3, "MEDIUM": 5, "HARD": 10}
UNIT_LABELS = {
    "CURRENCY": "Money",
    "DAYS": "Days",
    "HOURS": "Hours",
    "PERCENT": "Percent",
    "COUNT": "Count",
}
UNIT_NAMES = {**UNIT_LABELS, "CUSTOM": "Other"}  # in Edit; CUSTOM shows its label
DIRECTION_LABELS = {"MORE": "More", "LESS": "Less"}

TACTICS = {
    "Ask for their range": "Before we go further, what range do you have in mind?",
    "Propose a trade": "If you can move on this, I can be flexible on something "
    "that matters to you.",
    "Ask what would make it possible": "What would need to happen for you to say "
    "yes to my number?",
}

VERDICT_ICONS = {
    "REACHED_TARGET": ":material/flag:",
    "MAXED_OUT": ":material/check_circle:",
    "LEFT_ON_TABLE": ":material/trending_up:",
    "NO_DEAL": ":material/block:",
}

# Colors used inside the bars' HTML (fixed values, never user text).
ACCENT, GREEN, INK, MUTED = "#AD3B0D", "#12605A", "#211C17", "#645244"
TRACK, FILL, ROOM = "#ECDFCF", "#DFB18E", "#CFE3D5"

DARK_COLORS = {
    "#EEEAE2": "#252139",
    "#191815": "#F5EFFC",
    "#F8F5EF": "#252139",
    "#F4EEE1": "#252139",  # round 3 cream page
    "#FFFCF6": "#302941",
    "#FCE9CF": "#302941",
    "#211C17": "#F5EFFC",
    "#DDCAB4": "#40374F",
    "#645244": "#CBC0D9",
    "#F7DFC7": "#423454",
    "#FAF0E1": "#30263E",
    "#F6E3D6": "#573831",
    "#FAF2E8": "#2A2439",
    "#943D1B": "#FFB889",
    "#AD3B0D": "#BFACFF",
    "#D9EBDD": "#244535",
    "#234C37": "#DAF4E2",
    "#E4D4C1": "#423752",
    "#7A4A21": "#C89D70",  # walnut table edge -> dark tan
}

DARK_WIDGETS = """
<style>
.stApp, [data-testid="stHeader"], [data-testid="stBottom"] > div {
  color-scheme: dark; background-color: #252139; color: #F5EFFC;
}
.stApp {
  --brand-ink: #F5EFFC;
  background-image: none;
}
[data-testid="stHeader"] { background-color: transparent; }
.st-key-tour-copy [class*="st-key-guide_"] button[kind=primary] {
  background: #064756; color: #F5EFFC; border-color: #86CECC;
}
.st-key-overview-header::before { opacity:.8; }
[data-testid="stSidebar"] {
  background: #302941;
}
[data-testid="stPopoverBody"],
[data-testid="stDialog"] [role="dialog"] {
  background: #302941; color: #F5EFFC; color-scheme: dark;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(h1, h2, h3, p, strong, label, input, textarea, select, button) {
  color: #F5EFFC;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"]) a {
  color: #BFACFF;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is([data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div,
      [data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"],
      [data-testid="stNumberInputContainer"], [role="combobox"],
      [data-testid="stChatInput"], [data-testid="stFileUploaderDropzone"]),
[data-testid="stChatInput"] > div:first-child {
  background-color: #2A2439; border-color: #655477; color: #F5EFFC;
}
:is([role="listbox"], [role="option"], [data-baseweb="menu"]) {
  background-color: #30263E; color: #F5EFFC;
}
[role="option"]:hover, [role="option"][aria-selected="true"] {
  background-color: #453658;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(input, textarea) { background-color: transparent; }
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(input, textarea)::placeholder { color: #B5A9C5; }
[data-testid="stDialog"] :is(input, textarea):disabled {
  color: #CBC0D9; -webkit-text-fill-color: #CBC0D9; opacity: 1;
}
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(button[kind="secondary"], button[kind="secondaryFormSubmit"],
      [role="radio"], [role="tab"]) {
  background-color: #30263E; border-color: #655477; color: #F5EFFC;
}
:is(.stApp, [data-testid="stPopoverBody"])
  [role="radio"][aria-checked="true"] { border-color: #BFACFF; }
:is(.stApp, [data-testid="stDialog"], [data-testid="stPopoverBody"])
  :is(button[kind="primary"], button[kind="primaryFormSubmit"]) {
  background: #6946AB;
}
[data-testid="stAlertContainer"] {
  background-color: #423454; color: #F5EFFC; border: 1px solid #756086;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {
  background-color: #244535; border-color: #5D9770;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {
  background-color: #573831; border-color: #B07B59;
}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {
  background-color: #532E42; border-color: #B5758D;
}
[data-testid="stAlertContainer"] :is(p, strong, li, a) { color: #F5EFFC; }
/* The "Connection error" dialog Streamlit opens when its websocket drops
   (showError "Connection error"): it is a [data-testid="stDialog"] dialog,
   so it gets the same dark background and light text as every dialog. The
   message's code block keeps Streamlit's own light styling (dark text on a
   light block), so code/pre are deliberately NOT recoloured here. */
[data-testid="stDialog"] [role="dialog"] { background-color: #302941; color: #F5EFFC; }
[data-testid="stDialog"] [role="dialog"] :is(h1, h2, h3, p, strong, span) {
  color: #F5EFFC;
}
/* Tour progress badges: --clay becomes light lavender in dark mode, so
   white text on it would be unreadable; pin both badges to dark fills. */
.tour-progress .active b { background: #AD3B0D; color: #FFFFFF; }
.tour-progress .done b { background: #064756; color: #FFFFFF; }
/* "On the table" number: the gold-dark used on cream is unreadable on the
   dark track card, so it goes light gold in dark mode. */
.stApp .st-key-track [class*="st-key-offer-term-"] strong { color: #E8C18B; }
[data-testid="stDialog"] [data-testid="stExpander"] details > summary {
  background: #302941; color: #F5EFFC;
}
[data-testid="stDialog"] [data-testid="stExpander"] details > summary:hover {
  background: #423454;
}
[data-testid="stDialog"] [role="tab"][aria-selected="true"] {
  border-bottom: 3px solid #BFACFF; color: #F5EFFC;
}

[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlockBorderWrapper"] {
  border-color: #40374F;
}
.stApp [data-testid="stExpandSidebarButton"] span,
.stApp [data-testid="stSidebarCollapseButton"] span { color: #F5EFFC; }
.stApp .bar-tick { border-left-color: #C89D70 !important; }
.stApp .bar-dot { background: #C9B8FF !important; }
.stApp .bar-rail { background: #413750 !important; }
.stApp [class*="st-key-profile_pick_"] button { background: transparent; }
.stApp { --paper: #302941; --rule: #655477; --clay: #C9B8FF; }
[class*="st-key-practice-"]:not(.st-key-practice-workspace):not(.st-key-practice-pass) {
  background-image: none; background-color: #302941; border-color: #756086;
}
.stApp [class*="st-key-practice-"]:not(.st-key-practice-workspace)
  [data-testid="stCaptionContainer"] { color: #CBC0D9; }
.stApp :is(.st-key-track, .st-key-draft-card, [class*="st-key-box-"],
  [class*="st-key-feedback-"], [class*="st-key-them-"]) { background-color: #302941; }
.stApp .st-key-dialogue [class*="st-key-you-"] { background: #141210; color: #FFFFFF; }
.stApp .st-key-dialogue [class*="st-key-you-"]
  :is(p, [data-testid="stCaptionContainer"]) {
  color: #FFFFFF;
}
.stApp .st-key-counterpart-panel [data-testid="stMarkdownContainer"] p {
  color: #FBF7EF;
}
.stApp [class*="st-key-numt-"] p { color: #E8C18B; }
.stApp .st-key-overview_practise button[kind="primary"] {
  background: #CDA963; color: #141210;
}
.stApp .st-key-overview_practise button[kind="primary"] p { color: #141210; }
.stApp .st-key-draft-card,
.stApp .st-key-setup-page [class*="st-key-setup_example_"] button {
  background-image: none; background-color: #302941; color: #F5EFFC;
}
.stApp :is(.st-key-conversation-room,.st-key-reply-lane) { background: #302941; }
.st-key-dialogue > [data-testid="stLayoutWrapper"]:has(> .st-key-dialogue-heading) {
  background: #302941;
}
.stApp :is(.st-key-offer-panel,.st-key-decision,.st-key-offer-statue,
  .st-key-mobile-table) { background: #3B3347; }
.stApp .st-key-dialogue [class*="st-key-them-"] { background: #51475A; }
.stApp .st-key-mobile-table :is(p,[data-testid="stCaptionContainer"]) {
  color: #F5EFFC;
}
</style>
"""

MARKDOWN_ESCAPES = str.maketrans({c: "\\" + c for c in string.punctuation})


def plain(text: str) -> str:
    """Escape Markdown so user and backend text shows exactly as written."""
    return text.translate(MARKDOWN_ESCAPES)


# --- numbers, dates and words ---


def fmt_number(value: float) -> str:
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def unit_of(source) -> str:
    """The unit spec fmt_value takes: the unit, or "CUSTOM:<label>"."""
    if source["unit"] == "CUSTOM":
        return f"CUSTOM:{source.get('unit_label', '')}"
    return source["unit"]


def kind_name(source) -> str:
    """The kind in words: the built-in word, or the scenario's own label."""
    if source["kind"] == "OTHER":
        return source.get("kind_label") or "Other"
    return KIND_LABELS[source["kind"]]


def fmt_value(value: float, unit: str) -> str:
    """`unit` is a unit, or "CUSTOM:<label>" (see unit_of): 3 -> "3 sessions"."""
    number = fmt_number(value)
    if unit.startswith("CUSTOM"):
        return f"{number} {unit.partition(':')[2]}".strip()
    if unit == "DAYS":
        return f"{number} day" if value == 1 else f"{number} days"
    if unit == "HOURS":
        return f"{number} hour" if value == 1 else f"{number} hours"
    if unit == "PERCENT":
        return f"{number}%"
    return number


def fmt_change(change: float, unit: str) -> str:
    """The difference between two offers the backend sent, with its sign."""
    sign = "+" if change > 0 else "−"
    return f"{sign}{fmt_value(abs(change), unit)}"


def fmt_day(iso: str | None) -> str:
    if not iso:
        return "no date"
    when = api.local_time(iso, TZ)
    return f"{when:%a} {when.day} {when:%b}"


def fmt_meeting(iso: str | None) -> str:
    if not iso:
        return "no date"
    when = api.local_time(iso, TZ)
    return f"{when:%a} {when.day} {when:%b}, {when:%H:%M}"


def parse_number(text: str, direction: str | None = None) -> float | None:
    """Read an amount, including a bound in the item's preferred direction."""
    if direction in {"MORE", "LESS"}:
        prefix, suffix = (
            ("at least", "or more") if direction == "MORE" else ("at most", "or less")
        )
        text = " ".join(text.lower().split())
        text = text.removeprefix(prefix + " ").removesuffix(" " + suffix)
    cleaned = text.strip().lower().replace(",", "").replace(" ", "")
    factor = 1.0
    if cleaned.endswith("k"):
        cleaned, factor = cleaned[:-1], 1000.0
    if not cleaned or cleaned == "." or cleaned.count(".") > 1:
        return None
    if any(c not in string.digits + "." for c in cleaned):
        return None
    return float(cleaned) * factor


def plural(n: int, one: str, many: str) -> str:
    return one if n == 1 else many


def walk_away_name(direction: str | None) -> str:
    """The walk-away value's name: a floor when more is better, a ceiling
    when less is better (a buyer walks away above it, not below it)."""
    return "ceiling" if direction == "LESS" else "floor"


def floor_words(above: bool | None, direction: str | None = None) -> str:
    name = walk_away_name(direction)
    if direction == "LESS":
        return f":green[under your {name}]" if above else f":orange[over your {name}]"
    return f":green[above your {name}]" if above else f":orange[below your {name}]"


def verdict_words(row: api.OutcomeRow) -> str:
    verdict = row["verdict"]
    if verdict == "REACHED_TARGET":
        words = "Reached your target"
    elif verdict == "MAXED_OUT":
        words = "Got all they could give"
    elif verdict == "LEFT_ON_TABLE":
        words = f"Left {fmt_value(row['gap_to_limit'] or 0, unit_of(row))} on the table"
    else:
        words = "No deal"
    return f"{VERDICT_ICONS[verdict]} {plain(words)}"


def try_numbers(attempts: list[api.Attempt]) -> dict[int, int]:
    """Try numbers follow creation order (ids) within the scenario."""
    ordered = sorted(attempts, key=lambda a: a["id"])
    return {a["id"]: n for n, a in enumerate(ordered, 1)}


def on_round(attempt: api.Attempt) -> int:
    return min(attempt["rounds_used"] + 1, attempt["max_rounds"])


def first_upper(text: str) -> str:
    return text[:1].upper() + text[1:]


# --- the bars and the ring: HTML from numbers and fixed words only ---


def _pos(value: float, start: float, end: float) -> float:
    """Where `value` sits between start (0%) and end (100%), either direction."""
    if end == start:
        return 0.0
    return max(0.0, min(100.0, (value - start) / (end - start) * 100))


def _marker(left: float, html: str) -> str:
    return (
        f'<span style="position:absolute;left:{left:.2f}%;top:50%;'
        f'transform:translate(-50%,-50%);">{html}</span>'
    )


DOT_SIZE = 10  # the one dot a bar may have: no ring, no shadow, no border


def _dot() -> str:
    return (
        f'<span class="bar-dot" style="display:block;width:{DOT_SIZE}px;'
        f'height:{DOT_SIZE}px;border-radius:50%;background:{ACCENT};"></span>'
    )


def _tick(color: str, dashed: bool = False, height: int = 22) -> str:
    style = "dashed" if dashed else "solid"
    return (
        f'<span class="bar-tick" style="display:block;width:0;height:{height}px;'
        f'border-left:2px {style} {color};"></span>'
    )


EXTRA_COLOR = "#7A7486"  # a fork's parent: a muted dashed tick


def bar_html(
    *,
    aria: str,
    start: float,
    end: float,
    floor: float,
    fill_to: float | None = None,
    fill: bool = True,  # False in the practice strip: a fill reads as a slider
    past: list[float] | tuple = (),
    current: float | None = None,
    room: tuple[float, float] | None = None,
    line: float | None = None,
    parent: float | None = None,
    target: float | None = None,
    gradient: bool = False,
    height: int = 32,
) -> str:
    """One horizontal bar, display-only, with no text on it (CLAUDE.md: no
    floating labels; its words are a legend row drawn by legend()). Every
    value is a number; ticks mark the values and only `current` is a dot."""
    target = end if target is None else target

    def span(cls: str, left: float, width: float, color: str) -> str:
        return (
            f'<span class="{cls}" style="position:absolute;left:{left:.2f}%;'
            f"width:{width:.2f}%;top:50%;height:6px;transform:translateY(-50%);"
            f'border-radius:3px;background:{color};"></span>'
        )

    tick = max(12, height - 10)
    rail = "linear-gradient(90deg,#F6E3D6,#F7DFC7)" if gradient else TRACK
    parts = [span("bar-rail", 0, 100, rail)]
    if room is not None:
        a, b = sorted((_pos(room[0], start, end), _pos(room[1], start, end)))
        parts.append(span("bar-room", a, b - a, ROOM))
    if fill and fill_to is not None:
        parts.append(span("bar-fill", 0, _pos(fill_to, start, end), FILL))
    parts.append(_marker(_pos(start, start, end), _tick(MUTED, height=tick)))
    parts.append(_marker(_pos(target, start, end), _tick(MUTED, height=tick)))
    parts.append(_marker(_pos(floor, start, end), _tick(INK, True, tick)))
    if line is not None:
        parts.append(_marker(_pos(line, start, end), _tick(GREEN, height=height)))
    for value in past:
        parts.append(_marker(_pos(value, start, end), _tick("#8E80C4", height=12)))
    if parent is not None:
        parts.append(_marker(_pos(parent, start, end), _tick(EXTRA_COLOR, True)))
    if current is not None:
        parts.append(_marker(_pos(current, start, end), _dot()))
    return (
        f'<div role="img" aria-label="{aria}" style="margin:0.2rem 0 0.2rem;">'
        f'<div style="position:relative;height:{height}px;">{"".join(parts)}</div>'
        "</div>"
    )


def aria_value(value: float, unit: str) -> str:
    """A value inside an aria-label. A custom unit's label is user text, and
    user text never goes into HTML, so there it is the number alone."""
    if unit.startswith("CUSTOM"):
        return fmt_number(value)
    return fmt_value(value, unit)


def legend(
    unit: str,
    *,
    start: float,
    floor: float,
    target: float,
    direction: str | None = None,
    line: float | None = None,
    parent: tuple[int, float] | None = None,
    dot: tuple[str, float] | None = None,
) -> None:
    """The words of a bar, as a legend row under it (normal Streamlit text):
    one entry per mark the bar has, in a fixed order."""

    def value(v: float) -> str:
        return plain(fmt_value(v, unit))

    parts = [
        f"▏Now {value(start)}",
        f"┆ Your {walk_away_name(direction)} {value(floor)}",
        f"▏Target {value(target)}",
    ]
    if line is not None:
        parts.append(f":green[▎Their line {value(line)}]")
    if parent is not None:
        parts.append(f"┆ Try {parent[0]} {value(parent[1])}")
    if dot is not None:
        parts.append(f":violet[●] {dot[0]} {value(dot[1])}")
    st.caption(" · ".join(parts))


def numbers_aria(item: api.Item) -> str:
    unit = unit_of(item)
    return (
        f"Now {aria_value(item['start_value'], unit)}, your "
        f"{walk_away_name(item.get('direction'))} "
        f"{aria_value(item['walk_away_value'], unit)}, target "
        f"{aria_value(item['target_value'], unit)}"
    )


# --- navigation, notices and errors ---


def scroll_after_navigation() -> None:
    if st.session_state.pop("scroll_to_top", False):
        # Reset the main scroller only after an in-app navigation has rendered.
        st.html(
            "<script>requestAnimationFrame(() => "
            'document.getElementById("stMain")?.scrollTo('
            '{top: 0, behavior: "instant"}));'
            "</script>",
            unsafe_allow_javascript=True,
        )


# --- character limits (round 6): WhatsApp-style, count only near the limit ---

MESSAGE_LIMIT = 500  # a round message: chat input, fork, resend
ARGUMENT_LIMIT = 300  # a saved argument (the backend already caps it here)
NOTES_LIMIT = 1000  # scenario notes (context)
MESSAGE_LIMIT_TEXT = "That's the limit for one message — keep it short and strong."
ARGUMENT_LIMIT_TEXT = "That's the limit for one argument — keep it short and strong."
NOTES_LIMIT_TEXT = "That's the limit for your notes — keep them short."


def counter_state(length: int, limit: int) -> str:
    """'hidden' | 'near' | 'warn' | 'limit': the counter stays invisible
    for a normal message and appears only as the user approaches the
    limit — the last 50 characters (30 for the 300 limit), turning into a
    warning in the last 20. Pure, so the tests can check it directly."""
    remaining = limit - length
    if remaining <= 0:
        return "limit"
    show_at = 30 if limit <= 300 else 50
    if remaining > show_at:
        return "hidden"
    return "warn" if remaining <= 20 else "near"


def fit_to_limit(text: str, limit: int) -> str:
    """What goes into an input from a pill or a draft: never more than the
    limit, so a filled-in suggestion can't break the cap. A paste longer
    than the limit is kept up to the limit and the counter says so."""
    return text[:limit]


_COUNTER_SCRIPT = """
<script>
(function () {
  var registry = window.__agoraCharCounters || (window.__agoraCharCounters = {});
  registry["__KEY__"] = {limit: __LIMIT__, showAt: __SHOW_AT__, message: __MESSAGE__};
  function findArea(key) {
    var root = document.querySelector(".st-key-" + key);
    return root ? root.querySelector("textarea") : null;
  }
  function onPaste(area, cfg, key, event) {
    // Streamlit rejects a change that would pass the limit wholesale —
    // a paste of 600 characters into an empty 500-character input would
    // insert nothing at all. Roni's rule is the opposite: keep the first
    // N characters and say so. So a paste that would overflow is cut to
    // fit here, then handed to Streamlit as a normal input it accepts.
    var data = event.clipboardData || window.clipboardData;
    var text = data ? data.getData("text") : "";
    if (!text) return;
    var start = area.selectionStart || 0;
    var end = area.selectionEnd || 0;
    var next = area.value.slice(0, start) + text + area.value.slice(end);
    if (next.length <= cfg.limit) return; // fits: let the browser paste it
    event.preventDefault();
    var keep = cfg.limit - (area.value.length - (end - start));
    if (keep < 0) keep = 0;
    var fitted = area.value.slice(0, start)
      + text.slice(0, keep) + area.value.slice(end);
    // Set the value through the native setter (so React notices the
    // change) and fire an input event, as if the user had typed it.
    var setter = Object.getOwnPropertyDescriptor(
      window.HTMLTextAreaElement.prototype, "value").set;
    setter.call(area, fitted);
    area.dispatchEvent(new Event("input", {bubbles: true}));
    var caret = start + keep;
    area.setSelectionRange(caret, caret);
    update(key, cfg);
  }
  function ensureCounter(key) {
    var root = document.querySelector(".st-key-" + key);
    if (!root) return null;
    var el = root.querySelector(".char-counter[data-for=\\"" + key + "\\"]");
    if (!el) {
      el = document.createElement("div");
      el.className = "char-counter";
      el.setAttribute("data-for", key);
      el.setAttribute("aria-live", "polite");
      root.appendChild(el);
    }
    return el;
  }
  function update(key, cfg) {
    var area = findArea(key);
    if (!area) return;
    if (!area.__agoraPasteBound) {
      area.__agoraPasteBound = true;
      area.addEventListener("paste", function (event) {
        onPaste(area, cfg, key, event);
      });
    }
    var el = ensureCounter(key);
    if (!el) return;
    var remaining = cfg.limit - area.value.length;
    // Every write below is guarded: assigning textContent replaces the
    // text node even for an identical string, and this observer watches
    // the whole subtree — an unguarded write would re-trigger scan()
    // forever and freeze the page at 100% CPU.
    function setText(text) { if (el.textContent !== text) el.textContent = text; }
    function setClass(cls) { if (el.className !== cls) el.className = cls; }
    function setDisplay(disp) {
      if (el.style.display !== disp) el.style.display = disp;
    }
    if (remaining > cfg.showAt) { setDisplay("none"); return; }
    setDisplay("block");
    if (remaining <= 0) {
      setText(cfg.message);
      setClass("char-counter char-counter-limit");
    } else {
      setText(remaining + " left");
      setClass("char-counter" + (remaining <= 20 ? " char-counter-warn" : ""));
    }
  }
  function scan() {
    Object.keys(registry).forEach(function (key) { update(key, registry[key]); });
  }
  if (!window.__agoraCharCounterObserver) {
    window.__agoraCharCounterObserver = new MutationObserver(scan);
    window.__agoraCharCounterObserver.observe(
      document.body, {childList: true, subtree: true});
    document.addEventListener("input", scan, true);
  }
  scan();
})();
</script>
"""


def char_counter(limit: int, key: str, message: str) -> None:
    """The live counter for the widget with this session-state key. The
    widget's own max_chars stops extra typing (a paste is kept up to the
    limit); this script only shows the count — invisible until the user is
    near the limit, a warning in the last 20, the friendly message at the
    limit. Idempotent: every rerun re-registers the same key."""
    show_at = 30 if limit <= 300 else 50
    # The messages are plain text with no double quotes; escape anyway so
    # the script stays valid whatever the wording becomes.
    quoted = '"' + message.replace("\\", "\\\\").replace('"', '\\"') + '"'
    script = (
        _COUNTER_SCRIPT.replace("__KEY__", key)
        .replace("__LIMIT__", str(limit))
        .replace("__SHOW_AT__", str(show_at))
        .replace("__MESSAGE__", quoted)
    )
    st.html(script, unsafe_allow_javascript=True)


def set_screen_params(notice: str | None = None, **params: object) -> None:
    """Update navigation before rendering, including from widget callbacks."""
    if not api.DEMO_MODE and "theme" in st.query_params:
        params["theme"] = st.query_params["theme"]
    st.session_state.pop("practice_entered", None)
    st.session_state["scroll_to_top"] = True
    st.query_params.from_dict(params)
    if notice:
        st.session_state["notice"] = notice


def open_screen(notice: str | None = None, **params: object) -> None:
    """Show another screen from the page body; callbacks already trigger a run."""
    set_screen_params(notice, **params)
    st.rerun()


def backend_down(error: api.BackendError) -> None:
    st.error(plain(str(error)))
    st.stop()  # nothing else works without the backend


def ai_available() -> bool:
    """Live practice is possible. True until the health check says otherwise,
    so a screen that hasn't run the check yet never disables anything."""
    return st.session_state.get("ai_available", True)


def load(spinner: str, call, *args):
    """A read the screen needs. Any failure is shown with its next step."""
    try:
        with st.spinner(spinner):
            return call(*args)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.NotFound as error:
        st.query_params.clear()
        st.error(plain(str(error)))
        st.stop()
    except api.BackendError as error:
        st.error(plain(str(error)))
        st.stop()


def write(call, *args, hint: str = ""):
    """A write that returns a record. None after showing the error in words."""
    try:
        with st.spinner("Saving…"):
            return call(*args)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        st.error(plain(f"{api.describe_422(error.detail)} {hint}".strip()))
    except api.BackendError as error:
        st.error(plain(str(error)))
    return None


def delete(call, *args) -> bool:
    """A delete (204, no body). True when it worked."""
    try:
        with st.spinner("Saving…"):
            call(*args)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        st.error(plain(str(error)))
        return False
    return True


def clear_negotiation_deletion() -> None:
    st.session_state.pop("negotiation_to_delete", None)


@st.dialog("Delete negotiation?", on_dismiss=clear_negotiation_deletion)
def confirm_negotiation_deletion(sid: int, title: str) -> None:
    st.markdown(f"**{plain(title)}**")
    st.write("This permanently deletes the negotiation and all its practice attempts.")
    keep, remove = st.columns(2)
    if keep.button("Cancel", width="stretch"):
        clear_negotiation_deletion()
        st.rerun()
    if remove.button(
        "Delete permanently",
        key="confirm_delete_scenario",
        type="primary",
        width="stretch",
    ):
        if delete(api.delete_scenario, sid, True):
            clear_negotiation_deletion()
            open_screen(f"Deleted “{title}”.")


def delete_negotiation_button(scenario: api.Scenario, key: str) -> None:
    if st.button(
        "Delete negotiation",
        icon=":material/delete:",
        key=key,
        type="tertiary",
    ):
        st.session_state["negotiation_to_delete"] = (scenario["id"], scenario["title"])


def open_new() -> None:
    """New negotiation: the session's copy of a set-up is dropped, so a draft
    on the backend is offered with "Continue your draft or start over?"."""
    st.session_state.pop("setup", None)
    open_screen(new=1)


def continue_draft(draft: dict) -> None:
    """The sidebar's draft entry: go on with it without asking."""
    st.session_state["setup"] = restore_setup(draft)
    open_screen(new=1)


# --- top bar: logo, tabs, theme, profile (no sidebar any more) ---


def brand_logo() -> None:
    """The logo: the wordmark in serif capitals, as in the sketches. It is
    plain text, not a button — the logo does not go anywhere."""
    st.html(
        '<div class="brand-lockup"><span class="brand-wordmark" '
        'aria-label="AGORA MIND">Agora Mind</span></div>'
    )


PROFILE_AVATARS = {
    "preset-1": ("Avatar 1", "/app/static/avatars/avatar-man.webp"),
    "preset-2": ("Avatar 2", "/app/static/avatars/avatar-woman.webp"),
}


def selected_avatar(profile: api.Profile) -> str:
    avatar = profile["avatar"]
    return avatar if avatar in PROFILE_AVATARS else "preset-1"


def draft_title(draft: dict) -> str:
    """The draft's title for the Overview, or "New negotiation" before it has
    one (the draft is the page's own data, kept on the backend)."""
    answers = draft.get("answers")
    title = answers.get("title") if isinstance(answers, dict) else None
    return title if isinstance(title, str) and title else "New negotiation"


def appearance_theme() -> str:
    # The hosted classroom experience uses a single visual theme.
    if api.DEMO_MODE:
        return "light"
    return "dark" if st.query_params.get("theme") == "dark" else "light"


def close_mobile_navigation() -> None:
    st.session_state["mobile_menu_version"] = (
        st.session_state.get("mobile_menu_version", 0) + 1
    )


def navigate_mobile(params: dict) -> None:
    close_mobile_navigation()
    leave_or_go(params, rerun=False)


def top_nav(screen: str, profile=None) -> None:
    """Sketch 1's top navigation on every screen: the wordmark (plain text,
    never a button) and Home / My negotiations / How it works. The tab
    of the screen you are already on is disabled — clicking it would be
    weird. Home is the home screen. There is no theme toggle and no
    profile menu any more. Leaving mid-creation asks first, on every tab
    (see confirm_leave_home): the draft is deleted only on Yes."""
    with st.container(key="top-nav"):
        with st.container(horizontal=True, vertical_alignment="center"):
            brand_logo()
            with st.container(horizontal=True, key="top-nav-links"):
                st.button(
                    "Home",
                    key="nav_home",
                    type=(
                        "primary"
                        if screen in ("overview", "room", "attempt")
                        else "tertiary"
                    ),
                    disabled=screen == "overview",
                    on_click=leave_or_go,
                    args=({},),
                    kwargs={"rerun": False},
                )
                st.button(
                    "My negotiations",
                    key="nav_negotiations",
                    type="primary" if screen == "negotiations" else "tertiary",
                    disabled=screen == "negotiations",
                    on_click=leave_or_go,
                    args=({"negotiations": 1},),
                    kwargs={"rerun": False},
                )
                st.button(
                    "How it works",
                    key="nav_how",
                    type="primary" if screen == "how" else "tertiary",
                    disabled=screen == "how",
                    on_click=leave_or_go,
                    args=({"how": 1},),
                    kwargs={"rerun": False},
                )
            with st.container(key="mobile_navigation", width="content"):
                with st.popover(
                    "Navigation",
                    key=f"mobile_menu_{st.session_state.get('mobile_menu_version', 0)}",
                ):
                    for label, destination, current in (
                        ("Home", {}, "overview"),
                        ("My negotiations", {"negotiations": 1}, "negotiations"),
                        ("How it works", {"how": 1}, "how"),
                    ):
                        st.button(
                            label,
                            key=f"mobile_nav_{current}",
                            disabled=screen == current,
                            width="stretch",
                            on_click=navigate_mobile,
                            args=(destination,),
                        )


# --- 1) Overview ---


def practice_choice(example: api.Scenario) -> None:
    """One marble practice card (Sketch 1): the example's words, its short
    description, and "Practise this" — which pre-fills the set-up with it
    and opens the review card. Nothing is created until Create there. The
    whole card is clickable: the button's hit area covers the card (CSS)."""
    words, desc = example_words(example)
    with st.container(border=True, key=f"practice-{example['id']}"):
        st.markdown(f"**{plain(words.upper())}**")
        st.caption(plain(desc))
        if st.button(
            "Practise this",
            key=f"practice_{example['id']}",
            type="tertiary",
        ):
            try:
                arguments = api.list_arguments(example["id"])
            except api.BackendError as error:
                st.error(plain(str(error)))
            else:
                state = new_setup()
                prefill_from_example(state, example, arguments)
                st.session_state["setup"] = state
                open_screen(new=1)


def overview(scenarios: list[api.Scenario], summaries: dict, draft) -> None:
    """Sketch 1's home: the black Athena hero, then "What do you want to
    practise?" — the first example cards plus a "+" that reveals all ten
    built-in examples, then a "Create your own" card. No progress card, no
    "next conversation" card, no "Your negotiations" block: the hero and
    the practice choice are the screen, as in the reference."""
    examples = sorted(
        (s for s in scenarios if s.get("is_example")),
        key=lambda s: (
            EXAMPLE_KIND_ORDER.index(s["kind"])
            if s["kind"] in EXAMPLE_KIND_ORDER
            else len(EXAMPLE_KIND_ORDER),
            # Round 3: seed order inside a kind, so the first cards are the
            # ones in Roni's reference — Ask for a raise, Buy for a better
            # price, Quote a client — not the newest example of the kind.
            s["id"],
        ),
    )
    featured = [
        next((example for example in examples if example["kind"] == kind), None)
        for kind in EXAMPLE_KIND_ORDER
    ]
    featured = [example for example in featured if example is not None][:3]
    examples = featured + [example for example in examples if example not in featured]

    with st.container(key="overview-header"):
        with st.container(key="home-copy"):
            st.html(
                '<h1 class="hero-title" '
                'aria-label="WHAT WOULD YOU TRADE FOR MORE?">'
                "<span>What would</span> <span>you trade</span> "
                "<span>for more?</span></h1>"
            )
            st.write(
                "Rehearse the hard conversation here, before you have it for real."
            )
            with st.container(horizontal=True, key="home-actions"):
                if st.button(
                    "Start practising",
                    key="overview_practise",
                    type="primary",
                ):
                    open_screen(new=1)
                if st.button(
                    "See how it works",
                    key="home_demo",
                    type="tertiary",
                ):
                    open_screen(how=1)
        st.html(
            '<img class="hero-athena" alt="Pallas Athena, Vienna Parliament" '
            f'src="{api.asset_url("/app/static/images/athena-black.webp")}">'
        )

    if draft and st.button(
        f"Continue setup · {plain(draft_title(draft))}",
        key="overview_draft",
    ):
        continue_draft(draft)

    st.header("What do you want to practise?")
    if not scenarios:
        st.info(NO_SCENARIOS)
    show_all = st.session_state.get("show_all_examples", False)
    if show_all or len(examples) <= 3:
        # Every built-in example, then the "Create your own" card (None).
        slots: list = list(examples) + [None]
    else:
        # The first three examples, then the "+" card ("more").
        slots = list(examples[:3]) + ["more"]
    for start in range(0, len(slots), 3):
        columns = st.columns(3)
        for column, slot in zip(columns, slots[start : start + 4], strict=False):
            with column:
                if slot is None:
                    with st.container(border=True, key="practice-custom"):
                        st.markdown("**+**")
                        st.caption("Something else")
                        if st.button(
                            "Create your own scenario",
                            key="practice_custom",
                            type="tertiary",
                        ):
                            open_new()
                elif slot == "more":
                    with st.container(key="more-examples"):
                        if st.button(
                            "Show all examples",
                            key="practice_more",
                            type="tertiary",
                        ):
                            st.session_state["show_all_examples"] = True
                            st.rerun()
                else:
                    practice_choice(slot)

    # No "Your negotiations" block here: the home screen is the hero and
    # the practice choice, as in the reference. Negotiations live under
    # My negotiations.


def example_pill(scenario: api.Scenario) -> None:
    """The examples added on first start say so (from the backend's flag)."""
    if scenario.get("is_example"):
        st.badge("Example", icon=":material/school:", color="gray")


def fmt_long_day(iso: str | None) -> str:
    """A date as the list shows it: "3 January"."""
    if not iso:
        return "No date yet"
    when = api.local_time(iso, TZ)
    return f"{when.day} {when:%B}"


def negotiations_screen(scenarios: list[api.Scenario], summaries: dict) -> None:
    """My negotiations: every scenario in one list, with tabs and counts.

    No search box and no microphone: the list is the whole screen (Sketch 1
    shows a search box; the scope correction removed search, so it is not
    here). Data comes from the overview payload plus each scenario's tries;
    no new backend endpoint."""
    with st.container(
        horizontal=True, vertical_alignment="center", key="negotiations-head"
    ):
        with st.container(width="stretch"):
            st.title("My negotiations")
        if st.button("New negotiation", key="negotiations_new", type="primary"):
            open_new()
    # One paged read for the whole list, instead of one request per scenario.
    # Group only for display; the backend still owns statuses and offers.
    attempts_by_scenario = {}
    for attempt in load("Loading your negotiations…", api.list_attempts):
        attempts_by_scenario.setdefault(attempt["scenario_id"], []).append(attempt)
    rows = []
    for scenario in scenarios:  # the backend's order: newest first
        sid = scenario["id"]
        attempts = attempts_by_scenario.get(sid, [])
        active = [a for a in attempts if a["status"] == "ACTIVE"]
        closed = [a for a in attempts if a["status"] != "ACTIVE"]
        if active:
            latest = max(active, key=lambda a: a["id"])
            first = scenario["items"][0]
            offer = None
            if latest["rounds"]:
                for row in latest["rounds"][-1]["counterpart_offer"]:
                    if row["item_id"] == first["id"]:
                        offer = row["value"]
            status = f"Round {on_round(latest)} of {latest['max_rounds']}" + (
                f" · Offer {fmt_value(offer, unit_of(first))}, "
                f"goal {fmt_value(first['target_value'], unit_of(first))}"
                if offer is not None
                else ""
            )
            rows.append(
                (
                    scenario,
                    "progress",
                    status,
                    "",
                    "Continue",
                    ("attempt", latest["id"]),
                )
            )
        elif closed:
            latest = max(closed, key=lambda a: a["id"])
            outcome = "deal" if latest["status"] == "DEAL" else "no deal"
            verb = "Agreed on" if latest["status"] == "DEAL" else "Closed on"
            status = f"Finished: {outcome} · {verb} {fmt_long_day(latest['closed_at'])}"
            rows.append(
                (
                    scenario,
                    "finished",
                    status,
                    "",
                    "See review",
                    ("attempt", latest["id"]),
                )
            )
        else:
            # Not started: the second line is the meeting, if one was
            # ever set. There is no date in the app any more, so with no
            # meeting there is no second line at all — "No date yet"
            # only suggested a date feature that does not exist.
            second = (
                f"Meeting on {fmt_long_day(scenario['meeting_at'])}"
                if scenario["meeting_at"]
                else ""
            )
            rows.append(
                (
                    scenario,
                    "not_started",
                    "Not started",
                    second,
                    "Start",
                    ("scenario", sid),
                )
            )
    counts = {
        "all": len(rows),
        "progress": sum(1 for _, tab, *_ in rows if tab == "progress"),
        "not_started": sum(1 for _, tab, *_ in rows if tab == "not_started"),
        "finished": sum(1 for _, tab, *_ in rows if tab == "finished"),
    }
    labels = {
        "all": f"All {counts['all']}",
        "progress": f"In progress {counts['progress']}",
        "not_started": f"Not started {counts['not_started']}",
        "finished": f"Finished {counts['finished']}",
    }
    tab = st.pills(
        "Show",
        list(labels),
        default="all",
        format_func=lambda code: labels[code],
        key="negotiations_tab",
    )
    shown_rows = [row for row in rows if tab == "all" or row[1] == tab]
    if not shown_rows:
        st.info("No negotiations in this list yet.")
        return
    for scenario, _tab, status, second, action, (kind, target) in shown_rows:
        sid = scenario["id"]
        with st.container(key=f"neg-row-{sid}"):
            with st.container(key=f"neg-title-{sid}"):
                st.markdown(f"**{plain(scenario['title'])}**")
                example_pill(scenario)
            with st.container(key=f"neg-person-{sid}"):
                counterpart = scenario["counterpart"]
                if scenario["counterpart_role"]:
                    counterpart += f", {scenario['counterpart_role']}"
                st.caption(plain(first_upper(counterpart)))
            with st.container(key=f"neg-status-{sid}"):
                st.markdown(plain(status))
                if second:
                    st.caption(plain(second))
            with st.container(key=f"neg-action-{sid}"):
                if st.button(
                    action,
                    key=f"neg_action_{sid}",
                    width="stretch",
                    type="primary" if action == "Continue" else "secondary",
                ):
                    if kind == "attempt":
                        open_screen(attempt=target)
                    else:
                        open_screen(scenario=target)
            with st.container(key=f"neg-menu-{sid}"):
                with st.popover("…", key=f"neg_menu_{sid}"):
                    delete_negotiation_button(scenario, key=f"delete_neg_{sid}")


# --- How it works: a video of the real app ---

HOW_STEPS = (
    (
        "how-pick.png",
        "Pick what to practise",
        "Choose one of the ten examples — a raise, a better price, a "
        "client quote — or start your own. The set-up is pre-filled; change "
        "anything, then create it.",
    ),
    (
        "how-chat.png",
        "Practise the conversation",
        "Send your opening message. The other side answers, and their offer "
        "moves when your argument moves them. Easy lasts 3 rounds, Medium 5, "
        "Hard 10.",
    ),
    (
        "how-review.png",
        "See how it went",
        "Close with a deal or walk away, then read the coach's feedback: "
        "what worked and what to try next time.",
    ),
)


def _read_how_it_works_video() -> bytes | None:
    """The how-it-works video's bytes, or None when the file is missing or
    unreadable — the slideshow fallback takes over then."""
    try:
        return api.HOW_IT_WORKS_VIDEO.read_bytes()
    except OSError:
        return None


def how_it_works_screen() -> None:
    """How it works, from every screen: a short video of the real app being
    used. The video is read as bytes first, so a file the server cannot
    read falls back to the screenshot slideshow instead of a traceback —
    a broken video must never fill the screen with an error."""
    st.title("How it works")
    video = _read_how_it_works_video()
    if video is not None:
        try:
            st.video(video)
        except Exception:
            video = None
    if video is None:
        shots = [
            (name, title, text)
            for name, title, text in HOW_STEPS
            if (api.HOW_IT_WORKS_SHOTS / name).exists()
        ]
        if shots:
            slides = "".join(
                f'<img src="/app/static/how-it-works/{name}" alt="{plain(title)}">'
                for name, title, _ in shots
            )
            st.html(
                f'<div class="how-slideshow" aria-label="How it works, in '
                f'{len(shots)} steps">{slides}</div>'
            )
        st.caption(
            "A video of the real app is coming soon — these are real "
            "screenshots of it in use."
        )
    for _, title, text in HOW_STEPS:
        st.subheader(title)
        st.write(text)
    if st.button("Start practising", key="how_start", type="primary"):
        open_screen(new=1)


# --- 2) New negotiation: the set-up chat ---

# The next question after each one (item loops and labels are handled in answer).
NEXT_STEP = {
    "title": "counterpart",
    "counterpart": "kind",
    "kind": "item_name",
    "kind_label": "item_name",
    "item_name": "unit",
    "unit": "direction",
    "unit_label": "direction",
    "direction": "start",
    "start": "target",
    "target": "floor",
    "more": "draft",
}
QUESTIONS = {
    "title": "Let's set this up together. What are you negotiating? Give it a "
    "short name, like 'Raise talk' or 'Tutoring price'.",
    "counterpart": "Who are you negotiating with? Give their name, and what "
    "their role is — for example, your manager Tom, or Dana the seller.",
    "kind": "What kind of negotiation is it?",
    "kind_label": "What would you call it?",
    "unit": "What kind of number is it?",
    "unit_label": "What do you measure it in?",
    "direction": "Is a higher number better for you?",
    "start": "What is it now?",
    "target": "And the number you're aiming for?",
    "more": "Anything else on the table?",
    "draft": "Here's what you'll walk in with. Change anything in place, then "
    "create it.",
}
# The walk-away question, by the item's direction: for a buyer the walk-away
# value is the highest price still worth paying, not a minimum.
FLOOR_QUESTIONS = {
    "MORE": "One more, and it's the one most people skip: what's the lowest "
    "you'd still accept? Below it, you'd rather walk away.",
    "LESS": "One more, and it's the one most people skip: what's the highest "
    "you'd still pay? Above it, you'd rather walk away.",
}
FLOOR_CAPTIONS = {
    "MORE": "Your floor stays private. You'll see it on the track while you talk.",
    "LESS": "Your ceiling stays private. You'll see it on the track while you talk.",
}
LONG_NAME = "That's a bit long for a name. Keep it, or shorten it?"
LONG_NAME_AT = 40  # characters; the backend allows 120
KEEP_IT, SHORTEN_IT = "Keep it", "Shorten it"
CHANGE_ANSWER = "Change this answer"
OTHER_PILL = "Other…"
LABEL_PILL = "label:"  # pill code prefix for a label from GET /labels
SETUP_UNIT_WORDS = {
    "CURRENCY": "Money (a price, a salary)",
    "DAYS": "Days",
    "HOURS": "Hours",
    "PERCENT": "Percent",
    "COUNT": "A count",
}
SETUP_DIRECTION_WORDS = {
    "MORE": "Higher is better (like a salary)",
    "LESS": "Lower is better (like a price you pay)",
}
STATIC_CHOICES = {
    "direction": SETUP_DIRECTION_WORDS,
    "more": {"ADD": "Add another", "DONE": "That's it"},
}
# kind and unit: (the "Other…" code, pill words, GET /labels list, POST /labels
# kind, the built-in words a typed label is compared with)
LABELLED = {
    "kind": ("OTHER", KIND_LABELS, "kind_labels", "kind", KIND_LABELS),
    "unit": ("CUSTOM", SETUP_UNIT_WORDS, "unit_labels", "unit", UNIT_LABELS),
}
LABEL_STEPS = {"kind_label": "kind", "unit_label": "unit"}
ITEM_STEPS = ["item_name", "unit", "direction", "start", "target", "floor"]
ITEM_FIELDS = {
    "item_name": "name",
    "direction": "direction",
    "start": "start_value",
    "target": "target_value",
    "floor": "walk_away_value",
}
NUMBER_STEPS = {"start", "target", "floor"}
CHECKED_STEPS = {"target", "floor"}  # POST /items/check before moving on
TEXT_STEPS = {"title", "counterpart", "item_name", "kind_label", "unit_label"}
FIELD_STEPS = {
    "title": "title",
    "counterpart": "counterpart",
    "kind": "kind",
    "kind_label": "kind",
    "name": "item_name",
    "unit": "unit",
    "unit_label": "unit",
    "direction": "direction",
    "start_value": "start",
    "target_value": "target",
    "walk_away_value": "floor",
}
MAX_SETUP_ITEMS = 3
FIRST_ITEM = (
    "What exactly are you trying to agree on? For example a price, a salary, "
    "an hourly rate, days off."
)
NEXT_ITEM = "What's the next thing you want to agree on?"
# Suggestions under the item question, by kind (OTHER has none).
ITEM_SUGGESTIONS = {
    "JOB_TERMS": ["Salary", "Days off", "Remote days", "Bonus"],
    "PURCHASE": ["Price", "Delivery days"],
    "FREELANCE": ["Hourly rate", "Project price", "Deadline days"],
}
OTHER_SHOWN = "Other"  # your message after choosing "Other…"
RESUME = "Continue your draft or start over?"
TOO_LONG_FOR_DRAFT = (
    "This set-up is too long to keep as a draft. It stays here until you leave "
    "the page."
)
EDIT_KEYS = (
    "setup_edit_text",
    "setup_edit_choice",
    "setup_edit_label",
)
DRAFT_KEYS = (
    "draft_title",
    "draft_counterpart",
    "draft_kind",
    "draft_kind_label",
    "draft_items",
)


def new_setup() -> dict:
    return {
        "step": "title",
        "item": 0,
        "answers": {
            "items": [{}],
            "kind_label": "",
        },
        "log": [],
        "asked": None,
        "confirm": None,  # a pending "Did you mean …?" or long-name question
        "resume": None,  # where to go back to after re-asking a fixed answer
        "editing": None,  # the ref of the answer open in the pencil editor
        "draft_errors": {},  # item index -> the backend's sentence
        "history": [],  # snapshots before each step, for Undo
    }


def question(state: dict) -> str:
    if state["step"] == "item_name":
        return FIRST_ITEM if state["item"] == 0 else NEXT_ITEM
    if state["step"] == "floor":
        direction = state["answers"]["items"][state["item"]].get("direction")
        return FLOOR_QUESTIONS.get(direction, FLOOR_QUESTIONS["MORE"])
    return QUESTIONS[state["step"]]


def item_suggestions(state: dict) -> list[str]:
    """The names offered for this kind, without names earlier items have."""
    used = {
        str(item.get("name", "")).casefold()
        for n, item in enumerate(state["answers"]["items"])
        if n != state["item"]
    }
    names = ITEM_SUGGESTIONS.get(state["answers"].get("kind", ""), [])
    return [name for name in names if name.casefold() not in used]


def ask(state: dict) -> None:
    """Add the current question to the chat once. The marker is a list, so it
    reads the same after the draft's JSON round trip."""
    marker = [state["step"], state["item"]]
    if state["asked"] is not None and list(state["asked"]) == marker:
        return
    caption = None
    if state["step"] == "floor":
        direction = state["answers"]["items"][state["item"]].get("direction")
        caption = FLOOR_CAPTIONS.get(direction, FLOOR_CAPTIONS["MORE"])
    state["log"].append(
        {"role": "coach", "text": question(state), "caption": caption, "ref": None}
    )
    state["asked"] = marker


def say(state: dict, role: str, text: str, ref: str | None = None) -> None:
    state["log"].append({"role": role, "text": text, "caption": None, "ref": ref})


def ref_of(step: str, item: int) -> str | None:
    """Which answer a step fills: "title", "kind", or "<step>:<item>".
    "more" is not an answer that can be changed."""
    step = LABEL_STEPS.get(step, step)
    if step == "more":
        return None
    return f"{step}:{item}" if step in ITEM_STEPS else step


def parse_ref(ref: str) -> tuple[str, int]:
    step, _, item = ref.partition(":")
    return step, int(item) if item else 0


def set_answer_text(state: dict, ref: str, text: str) -> None:
    """The chat shows an answer as it is now, after a change in place."""
    for entry in state["log"]:
        if entry.get("ref") == ref:
            entry["text"] = text


def reset_draft_widgets() -> None:
    """Draft inputs start again from the answers (after Undo or a pencil edit)."""
    for key in DRAFT_KEYS:
        st.session_state.pop(key, None)


# What Undo restores: everything a step can change.
SNAPSHOT = ("step", "item", "answers", "log", "asked", "confirm", "resume")


def clone(value):
    """A deep copy of the set-up's plain data (dicts, lists, tuples, scalars)."""
    if isinstance(value, dict):
        return {k: clone(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(clone(v) for v in value)
    return value


def remember(state: dict) -> None:
    """Keep the set-up as it is before a step, so Undo can go back to it."""
    state.setdefault("history", []).append({k: clone(state[k]) for k in SNAPSHOT})


def undo(state: dict) -> None:
    """Back exactly one step: that question is open again with its input, and
    the answer (or the change) and everything after it are gone."""
    state.update(state["history"].pop())
    state["editing"] = None
    state["draft_errors"] = {}
    reset_draft_widgets()


def reask(state: dict, typed: str, sentence: str) -> None:
    """Show what was typed and why it can't be used, then ask again."""
    remember(state)
    say(state, "you", typed)
    say(state, "coach", sentence)
    state["asked"] = None
    st.rerun()


def choice_options(step: str, labels: api.Labels, current=None) -> dict[str, str]:
    """Pill codes and their words; kind and unit add earlier labels and Other…
    `current` is an answer (code, label) whose label must be offered too."""
    if step in STATIC_CHOICES:
        return STATIC_CHOICES[step]
    other, words, listed, _, _ = LABELLED[step]
    names = list(labels[listed])
    if current and current[1] and current[1] not in names:
        names.append(current[1])
    earlier = {f"{LABEL_PILL}{label}": label for label in names}
    return {**words, **earlier, other: OTHER_PILL}


def choice_value(step: str, code: str):
    """kind and unit answers are (code, label); "Other…" has no label yet."""
    if step not in LABELLED:
        return code
    other = LABELLED[step][0]
    if code.startswith(LABEL_PILL):
        return (other, code.removeprefix(LABEL_PILL))
    return (code, "")


def choice_code(step: str, value) -> str:
    """The pill for an answer: the reverse of choice_value."""
    if step not in LABELLED:
        return value
    code, label = value
    return f"{LABEL_PILL}{label}" if label else code


def shown_answer(step: str, value) -> str:
    """An answer in the user's words, as the chat shows it."""
    step = LABEL_STEPS.get(step, step)
    if step in LABELLED:
        code, label = value
        return label or LABELLED[step][1].get(code, OTHER_PILL)
    if step in STATIC_CHOICES:
        return STATIC_CHOICES[step][value]
    if step in NUMBER_STEPS:
        return fmt_number(value)
    return str(value)


def answer_value(state: dict, step: str, item: int):
    """The current answer for a step (the reverse of store())."""
    answers = state["answers"]
    current = answers["items"][item]
    if step == "kind":
        return (answers["kind"], answers.get("kind_label", ""))
    if step == "unit":
        return (current["unit"], current.get("unit_label", ""))
    if step in ITEM_FIELDS:
        return current[ITEM_FIELDS[step]]
    return answers[step]


def store(answers: dict, step: str, item: int, value) -> None:
    step = LABEL_STEPS.get(step, step)
    current = answers["items"][item]
    if step == "kind":
        answers["kind"], answers["kind_label"] = value
    elif step == "unit":
        current["unit"], label = value
        if label:
            current["unit_label"] = label
        else:
            current.pop("unit_label", None)
    elif step in ITEM_FIELDS:
        current[ITEM_FIELDS[step]] = value
    elif step != "more":
        answers[step] = value


def answer(state: dict, value, shown: str, ref_entry: int | None = None) -> None:
    """Keep an answer and move on. Its message gets the pencil, unless
    `ref_entry` names an earlier message that shows the answer itself."""
    remember(state)
    state["confirm"] = None
    step, item = state["step"], state["item"]
    store(state["answers"], step, item, value)
    ref = ref_of(step, item)
    for entry in state["log"]:  # only the newest answer to a question is changed
        if ref is not None and entry.get("ref") == ref:
            entry["ref"] = None
    if ref_entry is not None:
        state["log"][ref_entry]["ref"] = ref
        say(state, "you", shown)
    else:
        say(state, "you", shown, ref=ref)

    if step == "floor" and not state["resume"]:
        full = len(state["answers"]["items"]) >= MAX_SETUP_ITEMS
        state["step"] = "draft" if full else "more"
    elif state["resume"]:
        continue_after_fix(state, step, item)
    elif step == "more" and value == "ADD":
        state["answers"]["items"].append({})
        state["item"] += 1
        state["step"] = "item_name"
    else:
        state["step"] = NEXT_STEP[step]
    reset_draft_widgets()


def setup_item(item: dict) -> api.ItemIn:
    """An item as the backend takes it: unit_label only for CUSTOM."""
    fields = ["name", "unit", "direction", "start_value", "target_value"]
    out = {k: item[k] for k in fields if k in item}
    if item.get("unit") == "CUSTOM":
        out["unit_label"] = item.get("unit_label", "")
    if "walk_away_value" in item:
        out["walk_away_value"] = item["walk_away_value"]
    return out


def culprit(error: dict, item: dict) -> str:
    """The question whose answer an /items/check error is about."""
    loc = [part for part in error.get("loc", []) if part != "body"]
    if loc:
        return FIELD_STEPS.get(str(loc[-1]), "target")
    kind = error.get("type")
    if kind == "floor_out_of_range":
        return "floor"
    if kind == "percent_over_100" and item.get("start_value", 0) > 100:
        return "start"
    return "target"


def item_problem(item: dict) -> tuple[str, str] | None:
    """POST /items/check on a whole item: None, or (question, sentence). Not
    sent before the start and the target are known; a missing floor counts as
    the start."""
    if "start_value" not in item or "target_value" not in item:
        return None
    probe = dict(item)
    probe.setdefault("walk_away_value", item["start_value"])
    try:
        with st.spinner("Checking…"):
            api.check_item(setup_item(probe))
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        return culprit(first, probe), api.check_sentence(first)
    except api.BackendError as error:
        return "", str(error)
    return None


def reopen(state: dict, step: str, item: int, sentence: str) -> None:
    """Ask an earlier question again (with why), then come back here."""
    if not state["resume"]:
        state["resume"] = {"step": state["step"], "item": state["item"]}
    state["step"], state["item"] = step, item
    if sentence:
        say(state, "coach", sentence)
    state["asked"] = None


def continue_after_fix(state: dict, step: str, item: int) -> None:
    """After a re-asked answer: check its item once more, then go back."""
    if LABEL_STEPS.get(step, step) in ITEM_STEPS:
        problem = item_problem(state["answers"]["items"][item])
        if problem is not None and problem[0]:
            reopen(state, problem[0], item, problem[1])
            return
    resume, state["resume"] = state["resume"], None
    state["step"], state["item"] = resume["step"], resume["item"]
    state["asked"] = None


def check_number(state: dict, number: float, typed: str) -> None:
    """After the target and after the floor: POST /items/check. A 422 is said
    in the backend's words and the same question is asked again."""
    step = state["step"]
    item = dict(state["answers"]["items"][state["item"]])
    item[ITEM_FIELDS[step]] = number
    if step == "target":  # the floor comes next; the start is always a valid one
        item["walk_away_value"] = item.get("start_value", number)
    try:
        with st.spinner("Checking…"):
            api.check_item(setup_item(item))
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        reask(state, typed, api.check_sentence(first))
    except api.BackendError as error:
        reask(state, typed, str(error))


def save_label(step: str, text: str) -> str | None:
    """POST /labels for a confirmed kind or unit name. None, or a sentence."""
    kind = LABELLED[LABEL_STEPS.get(step, step)][3]
    try:
        with st.spinner("Saving…"):
            api.save_label(kind, text)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        return api.check_sentence({"msg": first.get("msg", "is not valid")})
    except api.BackendError as error:
        return str(error)
    return None


def label_value(step: str, typed: str, labels: api.Labels):
    """A typed kind or unit name, and the existing word it may have meant."""
    other, _, listed, _, near_words = LABELLED[LABEL_STEPS[step]]
    by_word = {word: (code, "") for code, word in near_words.items()}
    by_word.update({label: (other, label) for label in labels[listed]})
    match = api.closest_label(typed, list(by_word))
    meant = None if match is None else (match, by_word[match])
    return (other, typed), meant


def confirm_pills(state: dict, n: int):
    """The pending question's pills. Returns (value, shown) once answered."""
    confirm = state["confirm"]
    if confirm["type"] == "long":
        options = [KEEP_IT, SHORTEN_IT]
    else:
        options = [f"Yes, {confirm['match']}", f"No, keep {confirm['typed']}"]
    picked = st.pills(
        "Choose one",
        options,
        format_func=plain,
        label_visibility="collapsed",
        key=f"setup_confirm_{state['step']}_{n}",
    )
    if picked is None:
        return None
    # answer() clears the pending question after Undo's snapshot keeps it.
    if confirm["type"] == "long":
        return (confirm["typed"], picked)
    if picked == options[0]:
        return (tuple(confirm["meant"]), picked)
    return ((LABELLED[LABEL_STEPS[state["step"]]][0], confirm["typed"]), picked)


def back_to_field(state: dict, error: dict) -> None:
    """After a 422 at Create, go back to the question that owns the field;
    once answered, the draft card is back."""
    loc = [part for part in error.get("loc", []) if part != "body"]
    item = next((part for part in loc if isinstance(part, int)), 0)
    field = loc[-1] if loc else "title"
    if isinstance(field, int):  # an error on a whole item
        floor = error.get("type") == "floor_out_of_range"
        field = "walk_away_value" if floor else "target_value"
    if field == "items":
        field = "name"
    step = FIELD_STEPS.get(str(field), "title")
    state["resume"] = {"step": "draft", "item": 0}
    state["step"] = step
    state["item"] = item if step in ITEM_STEPS else 0
    state["asked"] = None


def create_from_setup(state: dict) -> None:
    answers = state["answers"]
    try:
        with st.spinner("Saving…"):
            created = api.create_scenario(
                title=answers["title"],
                counterpart=answers["counterpart"],
                kind=answers["kind"],
                kind_label=answers.get("kind_label", ""),
                items=[setup_item(item) for item in answers["items"]],
                context=state.get("example_context", ""),
                # An example's difficulty, role and traits (see
                # prefill_from_example); a set-up typed from scratch
                # sends none of these, so the backend's defaults apply.
                difficulty=answers.get("difficulty"),
                counterpart_role=answers.get("counterpart_role", ""),
                counterpart_traits=answers.get("counterpart_traits"),
            )
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        first = error.detail[0] if error.detail else {}
        say(state, "coach", f"{api.describe_422([first])} Let's fix that.")
        back_to_field(state, first)
        st.rerun()
    except api.BackendError as error:
        say(state, "coach", str(error))
        st.rerun()
    else:
        # An example's talking points come with it, as saved arguments.
        for argument in state.get("example_arguments", []):
            try:
                api.create_argument(
                    created["id"], argument["text"], argument["priority"]
                )
            except api.BackendError:
                pass  # the negotiation exists; a missing point can be added later
        drop_setup()
        try:
            with st.spinner("Saving…"):
                api.delete_draft()  # a 404 is fine: there is nothing to delete
        except api.BackendUnavailable as error:
            backend_down(error)
        except api.BackendError:
            pass  # the negotiation exists; a leftover draft can be discarded
        start_first_try(created)


def start_first_try(created: api.Scenario) -> None:
    """After Create: open "Before you start" for the new negotiation, so the
    difficulty is chosen there and the try is created from it. While live
    practice is paused no try is started: the room says why."""
    if not ai_available():
        st.session_state["alert"] = (
            "Live practice is paused, so no try was started. Your negotiation "
            "was created — you can practise once the model is running."
        )
        open_screen(scenario=created["id"])
        return
    open_intro(created["id"])


# --- the pencil: change one answer in place ---


def read_editor(state: dict, step: str, item: int, labels: api.Labels):
    """Draw the editor for one answer, prefilled. Returns (value, shown,
    typed label) on Save, "cancel" on Cancel, a sentence when the input can't
    be used, or None."""
    current = answer_value(state, step, item)
    value, shown, problem, typed_label = None, None, None, False
    if step in LABELLED or step in STATIC_CHOICES:
        options = choice_options(step, labels, current if step in LABELLED else None)
        picked = st.pills(
            CHANGE_ANSWER,
            list(options),
            default=choice_code(step, current),
            required=True,
            format_func=lambda code: plain(options[code]),
            key="setup_edit_choice",
        )
        value = choice_value(step, picked)
        if step in LABELLED and value == (LABELLED[step][0], ""):
            typed = st.text_input(
                QUESTIONS[f"{step}_label"], key="setup_edit_label"
            ).strip()
            value, shown, typed_label = (value[0], typed), typed, True
            if not typed:
                problem = "Type a name for it, or pick another option."
        shown = shown or shown_answer(step, value)
    else:
        prefill = fmt_number(current) if step in NUMBER_STEPS else str(current)
        typed = st.text_input(CHANGE_ANSWER, value=prefill, key="setup_edit_text")
        typed = typed.strip()
        if step in NUMBER_STEPS:
            direction = state["answers"]["items"][item].get("direction")
            value = parse_number(typed, direction if step != "start" else None)
            shown = None if value is None else fmt_number(value)
            if value is None:
                problem = NOT_A_NUMBER.format(typed=typed)
        else:
            value, shown = typed, typed
            if not typed:
                problem = "Type an answer, or press Cancel."
    with st.container(horizontal=True):
        save = st.button("Save", key="setup_edit_save", type="primary")
        cancel = st.button("Cancel", key="setup_edit_cancel")
    if cancel:
        return "cancel"
    if not save:
        return None
    if problem:
        return problem
    return value, shown, typed_label


def apply_edit(
    state: dict, step: str, item: int, value, shown: str, typed_label: bool
) -> str | None:
    """Save a changed answer. Returns a sentence when it can't be saved (shown
    under the editor); a later answer it makes invalid is asked again."""
    reopen_at = None
    if step in ITEM_STEPS:
        candidate = clone(state["answers"])
        store(candidate, step, item, value)
        problem = item_problem(candidate["items"][item])
        if problem is not None:
            where, sentence = problem
            if not where or ITEM_STEPS.index(where) <= ITEM_STEPS.index(step):
                return sentence  # this answer itself: nothing is saved
            reopen_at = (where, sentence)
    if step in LABELLED and value[0] == LABELLED[step][0] and typed_label:
        problem = save_label(step, value[1])
        if problem:
            return problem
    remember(state)
    store(state["answers"], step, item, value)
    set_answer_text(state, ref_of(step, item), shown)
    state["editing"] = None
    state["draft_errors"] = {}
    reset_draft_widgets()
    if reopen_at is not None:
        reopen(state, reopen_at[0], item, reopen_at[1])
    return None


def answer_editor(state: dict, ref: str, labels: api.Labels) -> None:
    step, item = parse_ref(ref)
    with st.container(key="setup-editor"):
        result = read_editor(state, step, item, labels)
        if result == "cancel":
            state["editing"] = None
            st.rerun()
        elif isinstance(result, str):
            st.error(plain(result))
        elif result is not None:
            problem = apply_edit(state, step, item, *result)
            if problem:
                st.error(plain(problem))
            else:
                st.rerun()


# --- the draft card: every value editable in place ---


def draft_rows(answers: dict) -> list[dict]:
    """The items table. The walk-away column is "Walk-away" — one table can
    hold items of both directions, and a floor for one is a ceiling for the
    other."""
    return [
        {
            "Item": item["name"],
            "Unit": item.get("unit_label") or UNIT_LABELS.get(item["unit"], ""),
            "Now": item["start_value"],
            "Walk-away": item["walk_away_value"],
            "Your target": item["target_value"],
        }
        for item in answers["items"]
    ]


DRAFT_COLUMNS = {
    "Item": "name",
    "Now": "start_value",
    "Walk-away": "walk_away_value",
    "Your target": "target_value",
}
DRAFT_STEPS = {
    "name": "item_name",
    "start_value": "start",
    "walk_away_value": "floor",
    "target_value": "target",
}


def remove_draft_item(state: dict, index: int) -> None:
    """Remove an unsaved term and keep references and Undo consistent."""
    items = state["answers"]["items"]
    if len(items) <= 1 or not 0 <= index < len(items):
        return
    remember(state)
    items.pop(index)
    removed = set()
    for n, entry in enumerate(state["log"]):
        ref = entry.get("ref")
        if not ref:
            continue
        step, item = parse_ref(ref)
        if step not in ITEM_STEPS:
            continue
        if item == index:
            removed.add(n)
            if n and state["log"][n - 1]["role"] == "coach":
                removed.add(n - 1)
        elif item > index:
            entry["ref"] = ref_of(step, item - 1)
    state["log"] = [e for n, e in enumerate(state["log"]) if n not in removed]
    state["item"] = min(state["item"], len(items) - 1)
    state["asked"] = ["draft", state["item"]]
    state["editing"] = None
    state["draft_errors"] = {}
    reset_draft_widgets()


def draft_items(state: dict) -> None:
    """The items table. A changed row is kept, checked with /items/check once,
    and the backend's sentence is shown under the table on a 422."""
    answers = state["answers"]
    edited = st.data_editor(
        draft_rows(answers),
        key="draft_items",
        num_rows="fixed",
        hide_index=True,
        width="stretch",
        disabled=["Unit"],
        column_config={
            "Item": st.column_config.TextColumn("Item", required=True),
            "Unit": st.column_config.TextColumn("Unit"),
            "Now": st.column_config.NumberColumn(
                "Now", min_value=0, format="localized"
            ),
            "Walk-away": st.column_config.NumberColumn(
                "Walk-away", min_value=0, format="localized"
            ),
            "Your target": st.column_config.NumberColumn(
                "Your target", min_value=0, format="localized"
            ),
        },
    )
    rows = edited.to_dict("records") if hasattr(edited, "to_dict") else edited
    for index, (row, item) in enumerate(zip(rows, answers["items"], strict=False)):
        changes = {}
        for column, field in DRAFT_COLUMNS.items():
            new = row.get(column)
            if field != "name" and new is not None and new == new:  # not NaN
                new = float(new)
            elif field == "name":
                new = (new or "").strip()
            if new != item[field]:
                changes[field] = new
        if not changes:
            continue
        empty = [  # a cleared cell: None, "" or NaN (NaN != NaN)
            column
            for column, field in DRAFT_COLUMNS.items()
            if field in changes
            and changes[field] in (None, "")
            or field in changes
            and changes[field] != changes[field]
        ]
        if empty:
            state["draft_errors"][index] = f"Item {index + 1}: {empty[0]} is empty."
            continue
        remember(state)
        item.update(changes)
        for field in changes:
            step = DRAFT_STEPS[field]
            set_answer_text(state, ref_of(step, index), shown_answer(step, item[field]))
        problem = item_problem(item)
        if problem is None:
            state["draft_errors"].pop(index, None)
        else:
            state["draft_errors"][index] = f"Item {index + 1}: {problem[1]}"
        st.rerun()  # the chat above shows the new numbers; errors are kept
    for sentence in state["draft_errors"].values():
        st.error(plain(sentence))
    with st.expander("Remove a term", icon=":material/remove_circle_outline:"):
        st.caption("Keep at least one term. Undo restores a removed term.")
        for index, item in enumerate(answers["items"]):
            st.button(
                f"Remove {plain(item['name'])}",
                icon=":material/delete:",
                key=f"draft_remove_{index}",
                disabled=len(answers["items"]) <= 1,
                on_click=remove_draft_item,
                args=(state, index),
            )


def request_setup_creation(state: dict) -> None:
    """Keep the click while field/table changes trigger an earlier rerun."""
    state["create_requested"] = True


def draft_card(state: dict, labels: api.Labels) -> None:
    answers = state["answers"]
    with st.container(border=True, key="draft-card"):
        with st.container(key="label-goal"):
            st.markdown("Your goal")
        title_col, counterpart_col = st.columns(2)
        title = title_col.text_input(
            "Title", value=answers["title"], key="draft_title"
        ).strip()
        counterpart = counterpart_col.text_input(
            "Who are you negotiating with?",
            value=answers["counterpart"],
            key="draft_counterpart",
        ).strip()
        for step, new in (("title", title), ("counterpart", counterpart)):
            if new and new != answers[step]:
                remember(state)
                answers[step] = new
                set_answer_text(state, step, new)
                st.rerun()  # the chat above was drawn before this change
        current = (answers["kind"], answers.get("kind_label", ""))
        options = choice_options("kind", labels, current)
        picked = st.pills(
            "Kind",
            list(options),
            default=choice_code("kind", current),
            required=True,
            format_func=lambda code: plain(options[code]),
            key="draft_kind",
        )
        kind = choice_value("kind", picked or choice_code("kind", current))
        typed = False
        if kind == ("OTHER", ""):
            label = st.text_input(
                QUESTIONS["kind_label"],
                value=current[1] if current[0] == "OTHER" else "",
                key="draft_kind_label",
            ).strip()
            kind, typed = ("OTHER", label), True
        if kind != current and (kind[0] != "OTHER" or kind[1]):
            problem = save_label("kind", kind[1]) if typed and kind[1] else None
            if problem:
                st.error(plain(problem))
            else:
                remember(state)
                answers["kind"], answers["kind_label"] = kind
                set_answer_text(state, "kind", shown_answer("kind", kind))
                st.rerun()
        draft_items(state)
        st.button(
            "Create and start practising",
            key="setup_create",
            type="primary",
            on_click=request_setup_creation,
            args=(state,),
        )
        if state.pop("create_requested", False):
            create_from_setup(state)


# The example choice at the start of the set-up: (button words, what it is).
EXAMPLE_CHOICES = {
    "JOB_TERMS": ("Ask for a raise", "A salary talk with your manager"),
    "PURCHASE": ("Buy for a better price", "A car, a flat, a second-hand sofa"),
    "FREELANCE": ("Quote a client", "Name your price and hold it"),
}
# The words on each built-in example's card, by title: two examples of one
# kind must not show the same words.
EXAMPLE_WORDS = {
    "Annual salary review": ("Ask for a raise", "A salary talk with your manager"),
    "Buying a used car": (
        "Buy for a better price",
        "A car, a flat, a second-hand sofa",
    ),
    "Website redesign quote": ("Quote a client", "Name your price and hold it"),
    "Rent renewal": ("Renew your rent", "Ask for a lower rent and better terms"),
    "Tutoring hourly rate": (
        "Lower a lesson price",
        "Agree on an hourly rate that works for both sides",
    ),
    "Buying a phone plan": (
        "Get a better phone plan",
        "More data and minutes for less money",
    ),
    "Selling my old laptop": (
        "Sell your laptop",
        "Ask for a fair price for something you own",
    ),
    "Car insurance renewal": (
        "Renew your car insurance",
        "A lower premium and a smaller deductible",
    ),
    "New job offer": ("Negotiate a job offer", "Better pay, a bonus and remote days"),
    "Gym membership": ("Join the gym for less", "A lower fee and a few extra perks"),
}


def example_words(example: api.Scenario) -> tuple[str, str]:
    """The words on an example's card: its own title's words, or its kind's
    words when the title has none."""
    return EXAMPLE_WORDS.get(
        example["title"],
        EXAMPLE_CHOICES.get(example["kind"], (example["title"], "")),
    )


EXAMPLE_KIND_ORDER = ["JOB_TERMS", "PURCHASE", "FREELANCE"]


def prefill_from_example(
    state: dict, example: api.Scenario, arguments: list[api.Argument]
) -> None:
    """Choose an example, then review it: the whole set-up is pre-filled
    with the example's values and shown as the review card (step "draft").
    Nothing is created until the user presses Create there."""
    answers = state["answers"]
    answers["title"] = example["title"]
    answers["counterpart"] = example["counterpart"]
    answers["kind"] = example["kind"]
    answers["kind_label"] = example.get("kind_label", "")
    answers["items"] = [
        {
            "name": item["name"],
            "unit": item["unit"],
            "unit_label": item.get("unit_label", ""),
            "direction": item["direction"],
            "start_value": item["start_value"],
            "target_value": item["target_value"],
            "walk_away_value": item["walk_away_value"],
        }
        for item in example["items"]
    ]
    state["example_arguments"] = [
        {"text": a["text"], "priority": a["priority"]} for a in arguments
    ]
    state["example_context"] = example.get("context", "")
    # Round 5: an example's difficulty, role and traits used to be dropped
    # here, so picking the EASY car example created a MEDIUM negotiation
    # with no role or traits. They ride in the answers (which the draft
    # keeps) and are sent by create_from_setup.
    answers["difficulty"] = example["difficulty"]
    answers["counterpart_role"] = example.get("counterpart_role", "")
    answers["counterpart_traits"] = list(example.get("counterpart_traits") or [])
    words = example_words(example)[0]
    remember(state)
    say(state, "you", words)
    say(
        state,
        "coach",
        "Here's the example, ready to review. Change anything that isn't "
        "right, add what you need, then create it.",
    )
    state["step"] = "draft"
    state["item"] = 0
    state["asked"] = None


# --- the set-up screen ---


def typed_answer(state: dict, typed: str, labels: api.Labels):
    """What a typed answer means for this question: (value, shown), or a rerun
    after a re-ask, a "Did you mean", a long-name question or a saved label."""
    step = state["step"]
    if step in NUMBER_STEPS:
        direction = state["answers"]["items"][state["item"]].get("direction")
        number = parse_number(typed, direction if step != "start" else None)
        if number is None:
            reask(state, typed, NOT_A_NUMBER.format(typed=typed))
        return number, fmt_number(number)
    if step == "title" and len(typed) > LONG_NAME_AT:
        remember(state)
        say(state, "you", typed)
        say(state, "coach", LONG_NAME)
        state["confirm"] = {"type": "long", "typed": typed}
        st.rerun()
    if step in LABEL_STEPS:
        value, meant = label_value(step, typed, labels)
        if meant is not None:
            remember(state)
            state["confirm"] = {
                "type": "label",
                "typed": typed,
                "match": meant[0],
                "meant": meant[1],
            }
            say(state, "you", typed)
            say(state, "coach", f"Did you mean {meant[0]}?")
            st.rerun()
        problem = save_label(step, typed)
        if problem:
            reask(state, typed, problem)
        return value, typed
    return typed, typed


# --- the draft on the backend: kept after every change ---

# What the draft holds: everything a step can change, and the Undo history.
DRAFT_STATE = (*SNAPSHOT, "history")


def drop_setup() -> None:
    st.session_state.pop("setup", None)
    st.session_state.pop("draft_saved", None)


def draft_state(state: dict) -> dict:
    """The set-up as the draft keeps it (not the open editor or errors)."""
    return {key: clone(state[key]) for key in DRAFT_STATE if key in state}


def is_setup(saved) -> bool:
    """A draft the page can continue: it has answers and a chat log."""
    return (
        isinstance(saved, dict)
        and isinstance(saved.get("answers"), dict)
        and isinstance(saved["answers"].get("items"), list)
        and isinstance(saved.get("log"), list)
    )


def restore_setup(saved: dict) -> dict:
    """A set-up from the backend's draft, with its Undo history."""
    state = new_setup()
    state.update(clone({key: saved[key] for key in DRAFT_STATE if key in saved}))
    st.session_state["draft_saved"] = draft_state(state)
    reset_draft_widgets()
    return state


def keep_draft(state: dict) -> None:
    """PUT /draft when the set-up changed since it was last kept. Before the
    first answer nothing is kept; Undo back to none deletes the draft."""
    state["draft_note"] = None
    snapshot = draft_state(state)
    saved = st.session_state.get("draft_saved")
    if not any(entry["role"] != "coach" for entry in state["log"]):
        if saved is not None:
            delete(api.delete_draft)
            st.session_state["draft_saved"] = None
        return
    if snapshot == saved:
        return
    fitted = api.fit_draft(snapshot)  # the oldest Undo snapshots go first
    if fitted is None:
        state["draft_note"] = TOO_LONG_FOR_DRAFT
        return
    try:
        api.save_draft(fitted)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        state["draft_note"] = str(error)
        return
    st.session_state["draft_saved"] = snapshot


def prepare_setup(state: dict) -> None:
    """Fill in what an older set-up lacks, and ask the current question."""
    for key, default in new_setup().items():
        state.setdefault(key, default)
    ask(state)


def setup_in_progress() -> bool:
    """Only the active creation screen guards leaving, including its first
    question. A retained draft on another screen never opens this dialog."""
    return st.query_params.get("new") == "1" and isinstance(
        st.session_state.get("setup"), dict
    )


def leave_or_go(params: dict, *, rerun: bool = True) -> None:
    """A top-nav tab pressed: go there, unless a set-up is open — then
    ask first and remember where to go (see confirm_leave_home)."""
    if setup_in_progress():
        st.session_state["leave_home_open"] = True
        st.session_state["leave_home_target"] = params
    else:
        st.session_state.pop("setup", None)
        if rerun:
            open_screen(**params)
        else:
            set_screen_params(**params)


def close_leave_home() -> None:
    st.session_state.pop("leave_home_open", None)
    st.session_state.pop("leave_home_target", None)


@st.dialog("Leave without saving?", on_dismiss=close_leave_home)
def confirm_leave_home() -> None:
    """Any tab pressed mid-creation: No stays, Yes deletes the draft and
    goes where the tab points (home by default)."""
    st.markdown(
        "Are you sure you want to leave? Everything you created will be deleted."
    )
    with st.container(horizontal=True):
        if st.button("No, keep working", key="leave_home_no"):
            close_leave_home()
            st.rerun()
        if st.button("Yes, leave", key="leave_home_yes", type="primary"):
            target = st.session_state.get("leave_home_target") or {}
            close_leave_home()
            drop_setup()
            try:
                api.delete_draft()
            except api.BackendError:
                pass  # nothing saved yet: nothing to delete
            open_screen(**target)


def close_discard() -> None:
    st.session_state.pop("discard_open", None)


def confirm_start_over() -> None:
    if st.session_state.get("setup_resume") == "Start over":
        st.session_state.pop("setup_resume", None)
        st.session_state["discard_open"] = "restart"


@st.dialog("Discard this set-up?", on_dismiss=close_discard)
def discard_dialog(*, restart: bool = False) -> None:
    st.markdown("Your answers will be lost. This cannot be undone.")
    with st.container(horizontal=True):
        if st.button("Keep going", key="setup_discard_no"):
            close_discard()
            st.rerun()
        if st.button("Discard", key="setup_discard_yes", type="primary") and delete(
            api.delete_draft
        ):
            close_discard()
            drop_setup()
            if restart:
                st.session_state["setup"] = new_setup()
                st.session_state["notice"] = "Your draft was deleted."
                st.rerun()
            open_screen("Set-up discarded.")


def setup_header() -> None:
    with st.container(key="setup-heading"):
        st.html(
            '<img class="setup-statue" alt="" '
            f'src="{api.asset_url("/app/static/images/aristotle-bust.webp")}">'
        )
        st.html('<div class="overline">Preparation</div>')
        st.title("New negotiation")
        st.caption("A few questions, then you practise.")
        if st.button(
            "Discard", icon=":material/delete:", key="setup_discard", type="tertiary"
        ):
            st.session_state["discard_open"] = True
    if st.session_state.get("discard_open"):
        discard_dialog(restart=st.session_state["discard_open"] == "restart")


def resume_screen(draft: dict) -> None:
    """New negotiation while a draft exists: continue it, or start over."""
    setup_header()
    with st.chat_message("assistant", avatar=api.COACH_AVATAR):
        st.markdown(RESUME)
    picked = st.pills(
        RESUME,
        ["Continue", "Start over"],
        label_visibility="collapsed",
        key="setup_resume",
        on_change=confirm_start_over,
    )
    st.chat_input("Pick one of the options above", key="setup_input", disabled=True)
    if picked == "Continue":
        st.session_state["setup"] = restore_setup(draft)
        st.rerun()


def setup_screen(draft: dict | None, examples: list[api.Scenario]) -> None:
    if "setup" not in st.session_state and draft is not None:
        resume_screen(draft)
        return
    state = st.session_state.setdefault("setup", new_setup())
    prepare_setup(state)
    labels = load("Loading your negotiations…", api.get_labels)
    setup_header()
    if state.get("draft_note"):
        st.error(plain(state["draft_note"]))

    step, n = state["step"], state["item"] + 1
    if (
        step == "title"
        and not state.get("example_declined")
        and not any(entry["role"] != "coach" for entry in state["log"])
        and examples
    ):
        # The first question offers the examples as buttons, not free text:
        # three first, then "+" reveals all ten, then "Something else".
        ordered = sorted(
            examples,
            key=lambda s: (
                EXAMPLE_KIND_ORDER.index(s["kind"])
                if s["kind"] in EXAMPLE_KIND_ORDER
                else len(EXAMPLE_KIND_ORDER),
                s["id"],  # Round 3: seed order inside a kind, as on the home screen.
            ),
        )
        st.markdown("Start from an example, or choose something else.")
        show_all = st.session_state.get("setup_show_all_examples", False)
        shown = ordered if show_all or len(ordered) <= 3 else ordered[:3]
        slots = list(shown)
        if show_all or len(ordered) <= 3:
            slots.append("other")
        elif len(ordered) > 3:
            slots.append("more")
        for start in range(0, len(slots), 4):
            columns = st.columns(4)
            for column, slot in zip(columns, slots[start : start + 4], strict=False):
                with column:
                    if slot == "other":
                        if st.button("+", key="setup_example_other", width="stretch"):
                            state["example_declined"] = True
                            st.rerun()
                        st.caption("Something else")
                    elif slot == "more":
                        if st.button("+", key="setup_example_more", width="stretch"):
                            st.session_state["setup_show_all_examples"] = True
                            st.rerun()
                        st.caption(f"More examples ({len(ordered) - 3} more)")
                    else:
                        words, desc = example_words(slot)
                        if st.button(
                            words,
                            key=f"setup_example_{slot['id']}",
                            width="stretch",
                        ):
                            try:
                                arguments = api.list_arguments(slot["id"])
                            except api.BackendError as error:
                                st.error(plain(str(error)))
                            else:
                                prefill_from_example(state, slot, arguments)
                                st.rerun()
                        st.caption(desc)
    confirming = state["confirm"] is not None
    can_change = not confirming and state["editing"] is None
    yours = [i for i, entry in enumerate(state["log"]) if entry["role"] != "coach"]
    latest = yours[-1] if yours and state.get("history") else None
    for i, entry in enumerate(state["log"]):
        coach = entry["role"] == "coach"
        avatar = api.COACH_AVATAR if coach else USER_AVATAR
        ref = entry.get("ref")
        with st.chat_message("assistant" if coach else "user", avatar=avatar):
            if ref and can_change:
                ref_step, ref_item = parse_ref(ref)
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.markdown(plain(entry["text"]))
                    if st.button(
                        CHANGE_ANSWER,
                        icon=":material/edit:",
                        key=f"setup_change_{ref_step}_{ref_item + 1}",
                        type="tertiary",
                    ):
                        state["editing"] = ref
                        for key in EDIT_KEYS:
                            st.session_state.pop(key, None)
                        st.rerun()
            else:
                st.markdown(plain(entry["text"]))
            if entry["caption"]:
                st.caption(plain(entry["caption"]))
            if ref and ref == state["editing"]:
                answer_editor(state, ref, labels)
            if i == latest and st.button(
                "Undo", icon=":material/undo:", key="setup_undo", type="tertiary"
            ):
                undo(state)
                st.rerun()

    chosen, ref_entry = None, None
    if confirming:
        chosen = confirm_pills(state, n)
        if chosen and chosen[1] == SHORTEN_IT:
            remember(state)
            state["confirm"] = None
            say(state, "you", SHORTEN_IT)
            state["asked"] = None
            st.rerun()
        if chosen and chosen[1] == KEEP_IT:
            ref_entry = next(  # the long name as the user typed it
                i
                for i in reversed(range(len(state["log"])))
                if state["log"][i]["role"] != "coach"
                and state["log"][i]["text"] == state["confirm"]["typed"]
            )
        elif chosen and state["confirm"]["type"] == "label":
            value = chosen[0]
            if value[0] == LABELLED[LABEL_STEPS[step]][0]:  # a label, not a word
                problem = save_label(step, value[1])
                if problem:
                    state["confirm"] = None
                    reask(state, chosen[1], problem)
    elif step in STATIC_CHOICES or step in LABELLED:
        options = choice_options(step, labels)
        picked = st.pills(
            "Choose one",  # the question itself is in the coach's message
            list(options),
            format_func=lambda code: plain(options[code]),
            label_visibility="collapsed",
            key=f"setup_{step}_{n}",
        )
        if picked and step in LABELLED and picked == LABELLED[step][0]:
            # "Other…": your message says "Other", then the name is asked for.
            remember(state)
            say(state, "you", OTHER_SHOWN)
            state["step"] = f"{step}_label"
            state["asked"] = None
            st.rerun()
        if picked:
            chosen = (choice_value(step, picked), options[picked])
    elif step == "draft":
        with st.chat_message("assistant", avatar=api.COACH_AVATAR):
            draft_card(state, labels)
    elif step == "item_name" and (names := item_suggestions(state)):
        picked = st.pills(
            "Suggestions",
            names,
            label_visibility="collapsed",
            key=f"setup_item_name_{n}",
        )
        if picked:
            chosen = (picked, picked)
        with st.popover("Other…"):
            with st.form(f"setup_custom_item_{n}"):
                custom_name = st.text_input("What would you like to agree on?")
                if st.form_submit_button("Use this topic"):
                    if custom_name.strip():
                        chosen = (custom_name.strip(), custom_name.strip())
                    else:
                        st.error("Enter a topic name.")

    typing = (step in TEXT_STEPS or step in NUMBER_STEPS) and not confirming
    # The review is edited through its own fields. Keeping a disabled chat
    # input here also activates chat follow-scroll while clicking the form.
    typed = None
    if step != "draft":
        typed = st.chat_input(
            "Type your answer…" if typing else "Pick one of the options above",
            key="setup_input",
            disabled=not typing,
        )
    if typed and typing and chosen is None:
        chosen = typed_answer(state, typed.strip(), labels)

    if chosen is not None:
        if step in CHECKED_STEPS:
            check_number(state, chosen[0], chosen[1])
        answer(state, chosen[0], chosen[1], ref_entry=ref_entry)
        st.rerun()


# --- 3) The room ---


def close_edit_dialog() -> None:
    st.session_state.pop("new_editable_copy", None)
    for key in [k for k in st.session_state if str(k).startswith("edit_open_")]:
        st.session_state[key] = False


def item_rows(scenario: api.Scenario) -> list[dict]:
    sid = scenario["id"]
    units, directions = list(UNIT_NAMES), list(DIRECTION_LABELS)
    items = []
    terms = scenario["items"]
    if len(terms) > 1:
        st.caption("Choose a term to edit.")
        panels = st.tabs(
            [f"{n}. {plain(item['name'])}" for n, item in enumerate(terms, 1)]
        )
    else:
        panels = [st.container()]
    for n, (item, panel) in enumerate(zip(terms, panels, strict=True), 1):
        with panel, st.container(border=True, key=f"box-edit-term-{sid}-{n}"):
            st.markdown(f"**{plain(item['name'])}**")
            values = {}
            for col, (label, field, help_text) in zip(
                st.columns(3),
                (
                    ("Starting value", "start_value", "What you have now."),
                    ("Walk-away point", "walk_away_value", "Your limit for accepting."),
                    ("Target", "target_value", "The result you want."),
                ),
                strict=True,
            ):
                values[field] = col.number_input(
                    label,
                    value=float(item[field]),
                    min_value=0.0,
                    disabled=False,
                    help=help_text,
                    key=f"edit_item_{n}_{field}_{sid}",
                )
            with st.expander(
                "Item name, unit and direction", expanded=item["unit"] == "CUSTOM"
            ):
                name_col, unit_col, direction_col = st.columns(3)
                name = name_col.text_input(
                    "Name",
                    value=item["name"],
                    disabled=False,
                    key=f"edit_item_{n}_name_{sid}",
                )
                unit = unit_col.selectbox(
                    "Unit",
                    units,
                    index=units.index(item["unit"]),
                    format_func=UNIT_NAMES.get,
                    disabled=False,
                    key=f"edit_item_{n}_unit_{sid}",
                )
                direction = direction_col.selectbox(
                    "What would improve the deal?",
                    directions,
                    index=directions.index(item["direction"]),
                    format_func=DIRECTION_LABELS.get,
                    disabled=False,
                    key=f"edit_item_{n}_direction_{sid}",
                )
                unit_label = ""
                if item["unit"] == "CUSTOM":
                    unit_label = st.text_input(
                        "Custom unit name",
                        value=item.get("unit_label", ""),
                        placeholder="e.g. lessons",
                        help="Only used when Unit is set to Other.",
                        disabled=False,
                        key=f"edit_item_{n}_unit_label_{sid}",
                    )
        row = {"name": name, "unit": unit, "direction": direction, **values}
        if unit == "CUSTOM":
            row["unit_label"] = unit_label
        items.append(row)
    return items


def close_copy_edit_dialog() -> None:
    for key in [k for k in st.session_state if str(k).startswith("copy_edit_open_")]:
        st.session_state[key] = False


@st.dialog("Start a new negotiation from this one", on_dismiss=close_copy_edit_dialog)
def copy_for_edit_dialog(scenario: api.Scenario) -> None:
    """Edit on a negotiation that already has tries: editing would change
    the settings its saved tries were played under, so instead this makes a
    NEW copy — same settings and talking points, same difficulty, no tries —
    and opens that copy for editing. The original is never changed."""
    sid = scenario["id"]
    st.markdown(
        "This negotiation already has practice tries, so it can't be edited "
        "in place. Starting a new negotiation from it keeps the original "
        "and its tries exactly as they are."
    )
    st.markdown(
        "The copy starts with the same settings and talking points, at the "
        f"same difficulty ({DIFFICULTY_LABELS[scenario['difficulty']]}), "
        "and with no practice history. You can keep the suggested title or "
        "rename it on the next screen."
    )
    if st.button(
        "Start a new negotiation from this one",
        icon=":material/content_copy:",
        key=f"edit_copy_{sid}",
        type="primary",
    ):
        copy = write(api.copy_scenario, sid, scenario["difficulty"])
        if copy is not None:
            close_copy_edit_dialog()
            st.session_state["new_editable_copy"] = copy["id"]
            st.session_state[f"edit_open_{copy['id']}"] = True
            open_screen(f"Created “{copy['title']}”.", scenario=copy["id"])


@st.dialog("Edit negotiation", width="large", on_dismiss=close_edit_dialog)
def edit_dialog(scenario: api.Scenario) -> None:
    """Edit a negotiation with no tries yet: everything is changeable. A
    negotiation with tries never opens this dialog (see
    copy_for_edit_dialog in room_screen): editing it would change the
    settings its saved tries were played under."""
    sid = scenario["id"]

    with st.form(f"edit_form_{sid}", border=False, enter_to_submit=False):
        if st.session_state.get("new_editable_copy") == sid:
            st.info(
                "You're editing the new negotiation. Keep the suggested title "
                "or enter a different one, then select Save changes."
            )
        title = st.text_input("Title", value=scenario["title"], key=f"edit_title_{sid}")
        with st.expander("Other side and notes"):
            counterpart = st.text_input(
                "Who are you negotiating with?",
                value=scenario["counterpart"],
                key=f"edit_counterpart_{sid}",
            )
            context = st.text_area(
                "Notes",
                value=scenario["context"],
                key=f"edit_context_{sid}",
                max_chars=NOTES_LIMIT,
            )
            char_counter(NOTES_LIMIT, f"edit_context_{sid}", NOTES_LIMIT_TEXT)
        st.subheader("Practice settings")
        kinds, levels = list(KIND_NAMES), list(DIFFICULTY_LABELS)
        kind_col, level_col = st.columns(2)
        kind = kind_col.selectbox(
            "Negotiation type",
            kinds,
            index=kinds.index(scenario["kind"]),
            format_func=KIND_NAMES.get,
            key=f"edit_kind_{sid}",
        )
        difficulty = level_col.selectbox(
            "Difficulty",
            levels,
            index=levels.index(scenario["difficulty"]),
            format_func=DIFFICULTY_LABELS.get,
            key=f"edit_difficulty_{sid}",
        )
        kind_label = ""
        if scenario["kind"] == "OTHER":
            with st.expander(
                "Custom name for an Other type", expanded=scenario["kind"] == "OTHER"
            ):
                kind_label = st.text_input(
                    "Name for Other",
                    value=scenario.get("kind_label", ""),
                    help="Only used when Negotiation type is set to Other.",
                    max_chars=30,
                    key=f"edit_kind_label_{sid}",
                ).strip()
        kind_feedback = st.empty()
        items = item_rows(scenario)
        with st.container(key="edit-actions"):
            submitted = st.form_submit_button(
                "Save changes", type="primary", width="stretch"
            )
    if not submitted:
        return

    changes: dict = {}
    for field, value in (
        ("title", title),
        ("counterpart", counterpart),
        ("context", context),
    ):
        if value != scenario[field]:
            changes[field] = value
    if kind == "OTHER":
        if not kind_label:
            kind_feedback.error("Enter a name under Custom name for an Other type.")
            return
        if kind_label != scenario.get("kind_label", ""):
            changes["kind_label"] = kind_label
    # No tries yet, so the backend accepts kind, difficulty and items changes.
    if kind != scenario["kind"]:
        changes["kind"] = kind
    if difficulty != scenario["difficulty"]:
        changes["difficulty"] = difficulty
    keep = (
        "name",
        "unit",
        "direction",
        "start_value",
        "target_value",
        "walk_away_value",
    )
    before = [{k: i[k] for k in keep} for i in scenario["items"]]
    for row, old in zip(before, scenario["items"], strict=True):
        if old["unit"] == "CUSTOM":
            row["unit_label"] = old.get("unit_label", "")
    if items != before:
        changes["items"] = items
    if not changes:
        close_edit_dialog()
        st.rerun()
    hint = "Fix the fields above and press Save changes again."
    saved = write(api.update_scenario, sid, changes, hint=hint)
    if saved is not None:
        close_edit_dialog()
        open_screen(f"Saved “{saved['title']}”.", scenario=sid)


def refresh_arguments(notice: str) -> None:
    st.session_state["notice"] = notice
    st.rerun()


def new_argument_form(sid: int) -> None:
    with st.form(f"new_argument_{sid}"):
        text = st.text_area(
            "Your argument", key=f"new_argument_text_{sid}", max_chars=ARGUMENT_LIMIT
        )
        char_counter(ARGUMENT_LIMIT, f"new_argument_text_{sid}", ARGUMENT_LIMIT_TEXT)
        st.caption("This adds a quick reply. You choose when to send it in practice.")
        add, cancel = st.columns(2)
        if add.form_submit_button("Add argument", type="primary", width="stretch"):
            hint = "Edit your argument and try again."
            if write(api.create_argument, sid, text, "BACKUP", hint=hint) is not None:
                st.session_state.pop(f"adding_{sid}", None)
                refresh_arguments("Argument added to your practice replies.")
        if cancel.form_submit_button("Cancel", width="stretch"):
            st.session_state.pop(f"adding_{sid}", None)
            st.rerun()


def clear_argument_deletion() -> None:
    st.session_state.pop("argument_to_delete", None)


@st.dialog("Delete talking point?", on_dismiss=clear_argument_deletion)
def confirm_argument_deletion(argument: api.Argument) -> None:
    st.write("This permanently deletes the saved talking point. This cannot be undone.")
    st.markdown(plain(argument["text"]))
    cancel, remove = st.columns(2)
    if cancel.button("Cancel", key="cancel_delete_argument", width="stretch"):
        clear_argument_deletion()
        st.rerun()
    if remove.button(
        "Delete permanently",
        key="confirm_delete_argument",
        type="primary",
        width="stretch",
    ) and delete(api.delete_argument, argument["id"]):
        clear_argument_deletion()
        refresh_arguments("Argument deleted.")


def argument_row(argument: api.Argument) -> None:
    aid = argument["id"]
    with st.container(key=f"arg-{aid}"):
        text_col, menu_col = st.columns([3, 1.4], vertical_alignment="center")
        text_col.markdown(plain(argument["text"]))
        with menu_col.popover(
            "Edit argument", icon=":material/edit:", key=f"argument_menu_{aid}"
        ):
            if st.button(
                "Delete", icon=":material/delete:", key=f"delete_argument_{aid}"
            ):
                st.session_state["argument_to_delete"] = aid
            with st.form(f"edit_argument_{aid}", border=False):
                text = st.text_area(
                    "Your argument",
                    value=argument["text"],
                    key=f"edit_argument_text_{aid}",
                    max_chars=ARGUMENT_LIMIT,
                )
                char_counter(
                    ARGUMENT_LIMIT, f"edit_argument_text_{aid}", ARGUMENT_LIMIT_TEXT
                )
                if st.form_submit_button("Save", type="primary"):
                    hint = "Fix it and press Save again."
                    if text == argument["text"]:
                        st.info("Nothing to change yet.")
                    elif write(api.update_argument, aid, {"text": text}, hint=hint):
                        refresh_arguments("Argument saved.")
        if st.session_state.get("argument_to_delete") == aid:
            confirm_argument_deletion(argument)


def manage_arguments(
    sid: int, arguments: list[api.Argument], *, preparation: bool = False
) -> None:
    panel = st.expander(
        "Prepare your talking points" if preparation else "Manage saved arguments",
        icon=":material/edit_note:",
        type="compact",
        key=f"prepare_arguments_{sid}" if preparation else f"manage_arguments_{sid}",
        on_change="rerun",
    )
    if preparation and not panel.open:
        return
    with panel:
        if st.session_state.get(f"adding_{sid}"):
            new_argument_form(sid)
        else:
            st.button(
                "New argument",
                icon=":material/add:",
                key=f"add_argument_{sid}",
                type="primary",
                on_click=st.session_state.update,
                kwargs={f"adding_{sid}": True},
            )
            if not arguments:
                st.markdown(NO_ARGUMENTS)
        for argument in arguments:  # the backend's order: LEAD first
            argument_row(argument)


def numbers_card(scenario: api.Scenario) -> None:
    with st.container(border=True, key=f"box-numbers-{scenario['id']}"):
        st.subheader("Your numbers")
        st.caption(NUMBERS_CAPTION)
        with st.expander("What is a walk-away point?"):
            st.markdown(
                "It’s the least favourable offer you’d still accept. "
                "You can keep it private and use it to decide when to walk away."
            )
        for item in scenario["items"]:
            iid, unit = item["id"], unit_of(item)
            st.caption(plain(item["name"]))
            cols = st.columns(3)
            for col, label, field, key in (
                (cols[0], "Now", "start_value", f"num-now-{iid}"),
                (
                    cols[1],
                    "Your walk-away point",
                    "walk_away_value",
                    f"num-floor-{iid}",
                ),
                (cols[2], "Target", "target_value", f"numt-target-{iid}"),
            ):
                with col:
                    st.caption(label)
                    with st.container(key=key):
                        st.markdown(plain(fmt_value(item[field], unit)))
            st.html(  # ticks only: the numbers above it say it
                bar_html(
                    aria=numbers_aria(item),
                    start=item["start_value"],
                    end=item["target_value"],
                    floor=item["walk_away_value"],
                    gradient=True,
                )
            )


def difficulty_of(attempt: api.Attempt) -> str:
    """The difficulty a try was played at, from its round count: 3 is Easy,
    5 is Medium, 10 is Hard."""
    for code, rounds in ROUNDS_BY_DIFFICULTY.items():
        if rounds == attempt["max_rounds"]:
            return DIFFICULTY_LABELS[code]
    return DIFFICULTY_LABELS["MEDIUM"]


def try_chip_label(attempt: api.Attempt, number: int, rows) -> str:
    level = difficulty_of(attempt)
    if attempt["status"] == "ACTIVE":
        return f"Try {number} · {level} · in progress, round {on_round(attempt)}"
    if attempt["status"] == "NO_DEAL" or not rows or rows[0]["agreed"] is None:
        return f"Try {number} · {level} · no deal"
    first = rows[0]
    value = plain(fmt_value(first["agreed"], unit_of(first)))
    return (
        f"Try {number} · {level} · {value} · "
        f"{floor_words(first['above_floor'], first.get('direction'))}"
    )


def history_button(sid: int, key: str) -> None:
    if st.button("Practice history", icon=":material/history:", key=key):
        open_screen(scenario=sid, view="tries")


def close_resume_dialog() -> None:
    for key in [k for k in st.session_state if str(k).startswith("resume_open_")]:
        st.session_state[key] = False


@st.dialog("Continue practice", on_dismiss=close_resume_dialog)
def resume_dialog(
    title: str,
    attempts: list[api.Attempt],
    sid: int,
    items: list[api.Item] | None = None,
) -> None:
    st.write(plain(title))
    numbers = try_numbers(attempts)
    active = sorted(
        (a for a in attempts if a["status"] == "ACTIVE"),
        key=lambda a: a["id"],
        reverse=True,
    )
    if not active:
        st.info("There are no active tries for this negotiation.")
    for attempt in active:
        aid = attempt["id"]
        if attempt["rounds_used"] >= attempt["max_rounds"]:
            action = "Choose an outcome"
        else:
            action = f"Resume at round {on_round(attempt)}"
        if st.button(f"Try {numbers[aid]} · {action}", key=f"resume_try_{aid}"):
            close_resume_dialog()
            open_screen(attempt=aid)
        st.caption(
            f"Started {fmt_day(attempt['created_at'])} · "
            f"Round {on_round(attempt)} of {attempt['max_rounds']}"
        )
        if attempt["rounds"]:
            last = attempt["rounds"][-1]
            if items:
                by_id = {item["id"]: item for item in items}
                offered = []
                for offer in last["counterpart_offer"]:
                    item = by_id.get(offer["item_id"])
                    if item is not None:
                        offered.append(
                            f"{plain(item['name'])} "
                            f"{plain(fmt_value(offer['value'], unit_of(item)))}"
                        )
                if offered:
                    st.caption("Latest offer: " + ", ".join(offered))
            if last.get("counterpart_message"):
                st.caption("They said: " + plain(last["counterpart_message"]))
            st.caption("Last message: " + plain(last["user_message"]))
    if st.button("See all tries", key=f"resume_all_tries_{sid}"):
        close_resume_dialog()
        open_screen(scenario=sid, view="tries")


def tries_card(sid: int, attempts: list[api.Attempt]) -> None:
    numbers = try_numbers(attempts)
    with st.container(border=True, key=f"box-tries-{sid}"):
        st.subheader("Your tries")
        if not attempts:
            st.markdown(NO_TRIES)
        with st.container(horizontal=True):
            for attempt in sorted(attempts, key=lambda a: a["id"]):
                aid = attempt["id"]
                rows = None
                if attempt["status"] == "DEAL":  # only closed tries have an outcome
                    rows = load("Loading the room…", api.history_results, attempt)
                label = try_chip_label(attempt, numbers[aid], rows)
                if st.button(label, key=f"try_chip_{aid}"):
                    open_screen(attempt=aid)


def room_screen(sid: int) -> None:
    scenario = load("Loading the room…", api.get_scenario, sid)
    summary = all_summaries.get(sid) or load("Loading the room…", api.get_summary, sid)
    attempts = load("Loading the room…", api.attempt_history, sid)

    with st.container(key="room-heading"):
        with st.container(key="label-room"):
            st.markdown("The negotiation room")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.title(plain(scenario["title"]))
            example_pill(scenario)
        st.caption(
            plain(
                f"Talk with {scenario['counterpart']} · "
                f"{DIFFICULTY_LABELS[scenario['difficulty']]}"
            )
        )
        with st.container(horizontal=True, vertical_alignment="center"):
            if st.button("Edit", icon=":material/edit:", key=f"edit_{sid}"):
                if summary["tries"] > 0:
                    # Editing would change the settings the saved tries were
                    # played under: Edit opens the new-copy dialog instead.
                    st.session_state[f"copy_edit_open_{sid}"] = True
                else:
                    st.session_state[f"edit_open_{sid}"] = True
            delete_negotiation_button(scenario, key=f"delete_scenario_{sid}")
    with st.container(key="room-practice", horizontal_alignment="center"):
        if any(a["status"] == "ACTIVE" for a in attempts):
            if st.button(
                "Continue practice",
                icon=":material/play_arrow:",
                key=f"continue_{sid}",
                disabled=not ai_available(),
            ):
                st.session_state[f"resume_open_{sid}"] = True
            if st.session_state.get(f"resume_open_{sid}"):
                resume_dialog(scenario["title"], attempts, sid, scenario["items"])
        if st.button(
            "Start practice chat",
            width="stretch",
            icon=":material/arrow_forward:",
            key=f"start_{sid}",
            type="primary",
            disabled=not ai_available(),
        ):
            open_intro(sid)
        history_button(sid, f"all_tries_{sid}")
    if st.session_state.get(f"copy_edit_open_{sid}"):
        copy_for_edit_dialog(scenario)
    if st.session_state.get(f"edit_open_{sid}"):
        edit_dialog(scenario)

    numbers_card(scenario)
    arguments = load("Loading talking points…", api.list_arguments, sid)
    manage_arguments(sid, arguments, preparation=True)
    tries_card(sid, attempts)


# --- 4) Practice chat ---


def offers_by_item(attempt: api.Attempt) -> dict[int, list[api.Offer]]:
    by_item: dict[int, list[api.Offer]] = {}
    for rnd in attempt["rounds"]:
        for offer in rnd["counterpart_offer"]:
            by_item.setdefault(offer["item_id"], []).append(offer)
    return by_item


TRACK_LEGEND = "● their offer ┆ your floor ▏target"


def track_legend(items: list[api.Item]) -> str:
    """The strip's one legend line: the walk-away mark is a floor when more
    is better, a ceiling when less is better, and a walk-away point when a
    negotiation holds both."""
    directions = {item.get("direction") for item in items}
    if directions == {"LESS"}:
        name = "ceiling"
    elif directions == {"MORE"}:
        name = "floor"
    else:
        name = "walk-away point"
    return f"● their offer ┆ your {name} ▏target"


def offer_bar(item: api.Item, values: list[float], height: int) -> str:
    """The track's bar for one item: ticks, earlier offers, the current dot.

    No fill: a filled bar with a dot reads as a slider, and these bars are
    display-only.
    """
    unit = unit_of(item)
    aria = numbers_aria(item)
    if values:
        listed = ", ".join(aria_value(v, unit) for v in values)
        aria += f", offers {listed}, on the table {aria_value(values[-1], unit)}"
    return bar_html(
        aria=aria,
        start=item["start_value"],
        end=item["target_value"],
        floor=item["walk_away_value"],
        fill=False,
        past=values[:-1],
        current=values[-1] if values else None,
        height=height,
    )


def on_table_is_start(attempt: api.Attempt, scenario: api.Scenario) -> bool:
    """True when every value on the table is still the user's start value:
    the status quo, not an offer the other side has made yet."""
    if not attempt["rounds"]:
        return False
    latest = attempt["rounds"][-1]["counterpart_offer"]
    starts = {item["id"]: item["start_value"] for item in scenario["items"]}
    return bool(latest) and all(
        offer["value"] == starts.get(offer["item_id"]) for offer in latest
    )


def offer_improved(item: api.Item, current: float, previous: float) -> bool:
    return current > previous if item["direction"] == "MORE" else current < previous


def offer_status(item: api.Item, offer: api.Offer) -> tuple[str, str]:
    target = item["target_value"]
    value = offer["value"]
    if value == item["start_value"]:
        # Still where things started: not an offer to judge yet, so no badge.
        return "", "gray"
    reached = value >= target if item["direction"] == "MORE" else value <= target
    if reached:
        return "Target reached", "green"
    if offer["above_floor"]:
        return "Within your range", "violet"
    return "Outside your acceptable range", "orange"


def track_strip(attempt: api.Attempt, scenario: api.Scenario) -> None:
    """The compact track at the top: per item its offer and change, a thin bar
    with no text, one legend line, and the full card in an expander."""
    by_item = offers_by_item(attempt)
    items = scenario["items"]
    status_quo = on_table_is_start(attempt, scenario)
    with st.container(border=True, key="track"):
        with st.container(key="table-eyebrow"):
            st.markdown("On the table")
        if attempt["rounds"]:
            with st.container(key="table-state"):
                st.markdown(
                    "**Where things stand now**"
                    if status_quo
                    else "**Their latest offer**"
                )
        if items:
            for column, item in zip(st.columns(len(items)), items, strict=True):
                offers = by_item.get(item["id"], [])
                values = [o["value"] for o in offers] or [item["start_value"]]
                unit = unit_of(item)
                line = f"{plain(item['name'])} **{plain(fmt_value(values[-1], unit))}**"
                movement = None
                if len(values) > 1:
                    change = values[-1] - values[-2]
                    if change:
                        improved = offer_improved(item, values[-1], values[-2])
                        movement = "Offer improved" if improved else "Offer got worse"
                        color = "green" if improved else "orange"
                        line += f" :{color}[({plain(fmt_change(change, unit))})]"
                    else:
                        line += " :gray[(no move)]"
                with column, st.container(key=f"offer-term-{item['id']}"):
                    st.markdown(line)
                    status, color = (
                        offer_status(item, offers[-1]) if offers else ("", "gray")
                    )
                    if status:
                        st.badge(status, color=color)
                    if movement:
                        st.caption(movement)
                    st.html(offer_bar(item, values, height=18))
        first = items[0]
        unit = unit_of(first)
        st.caption(plain(f"Your goal · {fmt_value(first['target_value'], unit)}"))
        st.caption(
            plain(f"Your walk-away point · {fmt_value(first['walk_away_value'], unit)}")
        )
        with st.container(key="track-details"), st.expander("Show the track"):
            for item in items:
                unit = unit_of(item)
                current = fmt_value(item["start_value"], unit)
                target = fmt_value(item["target_value"], unit)
                st.caption(
                    plain(
                        f"{item['name']} · Starting value {current} · "
                        f"Your target {target}"
                    )
                )
            if attempt["rounds"]:
                st.caption(track_legend(items))
            track_card(attempt, scenario)


def track_item(item: api.Item, offers: list[api.Offer]) -> tuple[bool, bool] | None:
    """One item of the full track; return (below the floor, moved) if offered."""
    unit = unit_of(item)
    name_col, offer_col = st.columns([1, 1.4])
    name_col.markdown(f"**{plain(item['name'])}**")
    values = [o["value"] for o in offers]
    result = None
    if offers:
        latest = offers[-1]
        change = values[-1] - values[-2] if len(values) > 1 else 0
        if change:
            color = (
                "green" if offer_improved(item, values[-1], values[-2]) else "orange"
            )
            move = f":{color}[{plain(fmt_change(change, unit))} this round]"
        else:
            move = ":gray[no move yet]"
        value = plain(fmt_value(latest["value"], unit))
        offer_col.markdown(f"On the table **{value}** {move}")
        result = (not latest["above_floor"], bool(change))
    st.html(offer_bar(item, values, height=32))
    legend(
        unit,
        start=item["start_value"],
        floor=item["walk_away_value"],
        target=item["target_value"],
        direction=item["direction"],
        dot=("On the table", values[-1]) if values else None,
    )
    return result


def track_card(attempt: api.Attempt, scenario: api.Scenario) -> None:
    """The full track, inside "Show the track": the bars and their
    legends, which are the only place the walk-away value's number is
    shown in the room. No summary sentence: the per-item badges already
    say whether each offer is within range, and the strip above already
    says whether anything moved this round."""
    by_item = offers_by_item(attempt)
    st.caption("How far their offer has moved toward your target")
    for item in scenario["items"]:
        track_item(item, by_item.get(item["id"], []))


def close_fork_dialog() -> None:
    st.session_state.pop("fork_round_id", None)
    for key in [k for k in st.session_state if str(k).startswith("fork_pick_open_")]:
        st.session_state[key] = False


def branch(attempt: api.Attempt, number: int, text: str, try_number: int) -> None:
    try:
        with st.spinner("Sending…"):
            new_try = api.fork_attempt(attempt["id"], number, text)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.InvalidInput as error:
        hint = "Fix your answer and press Branch from here again."
        st.error(plain(f"{api.describe_422(error.detail)} {hint}"))
    except api.BackendError as error:
        st.error(plain(str(error)))
    else:
        close_fork_dialog()
        open_screen(
            f"New try branched from Try {try_number} at round {number}.",
            attempt=new_try["id"],
        )


@st.dialog("Try a different answer", on_dismiss=close_fork_dialog)
def fork_dialog(attempt: api.Attempt, rnd: api.Round, try_number: int) -> None:
    number = rnd["number"]
    label = f"Your new answer for round {number}"
    text = st.text_area(label, key=f"fork_text_{rnd['id']}", max_chars=MESSAGE_LIMIT)
    char_counter(MESSAGE_LIMIT, f"fork_text_{rnd['id']}", MESSAGE_LIMIT_TEXT)
    if st.button(
        "Branch from here",
        key=f"fork_submit_{rnd['id']}",
        type="primary",
        disabled=not ai_available(),
    ):
        branch(attempt, number, text, try_number)


@st.dialog("Try a different answer", on_dismiss=close_fork_dialog)
def fork_pick_dialog(attempt: api.Attempt, try_number: int) -> None:
    aid = attempt["id"]
    rounds = [r["number"] for r in attempt["rounds"]]
    number = st.pills(
        "Which round?",
        rounds,
        default=rounds[-1],
        required=True,
        key=f"fork_round_{aid}",
    )
    number = number or rounds[-1]
    label = f"Your new answer for round {number}"
    text = st.text_area(label, key=f"fork_pick_text_{aid}", max_chars=MESSAGE_LIMIT)
    char_counter(MESSAGE_LIMIT, f"fork_pick_text_{aid}", MESSAGE_LIMIT_TEXT)
    if st.button(
        "Branch from here",
        key=f"fork_pick_submit_{aid}",
        type="primary",
        disabled=not ai_available(),
    ):
        branch(attempt, number, text, try_number)


def offer_chips(
    rnd: api.Round,
    items: dict,
    previous: dict[int, float],
    *,
    show_values: bool = False,
) -> None:
    """Small chips under their message: the change since their last offer."""
    moves = set()
    with st.container(horizontal=True):
        for offer in rnd["counterpart_offer"]:
            item = items.get(offer["item_id"])
            if item is None:
                continue
            before = previous.get(offer["item_id"])
            if before is None:
                value = fmt_value(offer["value"], unit_of(item))
                text = f"{item['name']} {value}"
                _, color = offer_status(item, offer)
            elif offer["value"] != before:
                change = fmt_change(offer["value"] - before, unit_of(item))
                text = f"{item['name']} {change}"
                improved = offer_improved(item, offer["value"], before)
                moves.add(improved)
                color = "green" if improved else "orange"
            else:
                text, color = f"{item['name']}, no move", "gray"
            if show_values and before is not None:
                value = fmt_value(offer["value"], unit_of(item))
                text = f"{item['name']} {value}"
                if offer["value"] != before:
                    text += f" ({change})"
            st.badge(plain(text), color=color)
            previous[offer["item_id"]] = offer["value"]

    if rnd["counterpart_offer"]:
        if rnd["number"] == 1 and all(
            offer["value"] == items[offer["item_id"]]["start_value"]
            for offer in rnd["counterpart_offer"]
            if offer["item_id"] in items
        ):
            # Round 1 offers the start values: the per-item chips above
            # already show them, and the panel beside the chat says
            # "Where things stand now" — a "Current terms" badge here
            # would say the same thing a third time. No summary badge.
            return
        label, color = {
            frozenset(): (
                "Opening offer" if rnd["number"] == 1 else "Offer held",
                "gray",
            ),
            frozenset({True}): ("Offer improved", "green"),
            frozenset({False}): ("Offer got worse", "orange"),
            frozenset({True, False}): ("Mixed movement", "violet"),
        }[frozenset(moves)]
        st.badge(label, color=color)


def conversation(
    attempt: api.Attempt,
    scenario: api.Scenario,
    try_number: int,
    arriving_round: int | None = None,
    *,
    show_offer_values: bool = False,
) -> None:
    """Every round, oldest first. Under each of your messages you can branch."""
    items = {item["id"]: item for item in scenario["items"]}
    name = first_upper(scenario["counterpart"])
    them = api.counterpart_avatar(scenario["counterpart"])
    previous: dict[int, float] = {}
    for rnd in attempt["rounds"]:
        rid = rnd["id"]
        with st.container(key=f"round-{rid}"):
            st.caption(f"Round {rnd['number']}")
        with st.chat_message("user", avatar=USER_AVATAR):
            with st.container(key=f"you-{rid}"):
                st.caption("You")
                st.markdown(plain(rnd["user_message"]))
            with st.container(
                key=f"branchrow-{rid}", horizontal=True, horizontal_alignment="right"
            ):
                if st.button(
                    "Try a different answer here",
                    key=f"branch_{rid}",
                    type="tertiary",
                    disabled=not ai_available(),
                ):
                    st.session_state["fork_round_id"] = rid
        with (
            st.chat_message("assistant", avatar=them),
            st.container(
                key=f"them-arriving-{rid}" if rid == arriving_round else f"them-{rid}"
            ),
        ):
            st.caption(f"**{plain(name)}**")
            reply = rnd["counterpart_message"]
            st.markdown(plain(reply) if reply else "No reply was saved for this round.")
            offer_chips(rnd, items, previous, show_values=show_offer_values)
            if rnd.get("reply_source") == "scripted":
                st.caption(SCRIPTED_REPLY)

    open_round = st.session_state.get("fork_round_id")
    for rnd in attempt["rounds"]:
        if rnd["id"] == open_round:
            fork_dialog(attempt, rnd, try_number)


def close_try(aid: int, outcome: str, notice: str) -> None:
    if write(api.close_attempt, aid, outcome) is not None:
        open_screen(notice, attempt=aid)


def send(aid: int, text: str) -> None:
    """Send one message. If it fails, the text is kept to show back."""
    unsent_key = f"unsent_{aid}"
    try:
        with st.spinner("Sending…"):
            reply = api.send_round(aid, text)
    except api.BackendError as error:
        if st.session_state.get(unsent_key) != text:
            st.session_state[unsent_key] = text
        st.error(plain(str(error)))
        if isinstance(error, api.BackendUnavailable):
            unsent_area(aid)  # nothing typed is lost, even when the backend is down
            st.stop()
        return
    st.session_state.pop(unsent_key, None)
    st.session_state["arriving_reply"] = (aid, reply["id"])
    st.rerun()  # the new round on screen is the confirmation


def unsent_area(aid: int) -> None:
    unsent_key = f"unsent_{aid}"
    if not st.session_state.get(unsent_key):
        return
    st.text_area("Your unsent message", key=unsent_key, max_chars=MESSAGE_LIMIT)
    char_counter(MESSAGE_LIMIT, unsent_key, MESSAGE_LIMIT_TEXT)
    if st.button("Send again", key=f"resend_{aid}", disabled=not ai_available()):
        send(aid, st.session_state[unsent_key])


def chat_header(attempt, scenario, try_number: int, live: bool) -> None:
    aid = attempt["id"]
    with st.container(key="dialogue-heading"):
        if st.button("← The room", key=f"back_{aid}", type="tertiary"):
            open_screen(scenario=scenario["id"])
        head, rounds = st.columns([3, 1], vertical_alignment="bottom")
        with head:
            st.title(plain(scenario["title"]))
            difficulty = DIFFICULTY_LABELS[scenario["difficulty"]]
            st.caption(
                plain(
                    f"Try {try_number} · with {scenario['counterpart']} · {difficulty}"
                )
            )
        if live:
            r = on_round(attempt)
            left = attempt["max_rounds"] - attempt["rounds_used"]
            clock = "round-clock-late" if left <= 3 else "round-clock"
            with rounds, st.container(key=clock):
                st.markdown(f"**Round {r} of {attempt['max_rounds']}**")
                # The meter below says how many rounds are left; a
                # caption saying the same in words would repeat it.
                segments = '<span class="played"></span>' * attempt["rounds_used"]
                segments += "<span></span>" * left
                st.html(
                    f'<div class="round-meter" role="img" '
                    f'aria-label="{attempt["rounds_used"]} of {attempt["max_rounds"]} '
                    f'rounds used">{segments}</div>'
                )


def decision_buttons(attempt: api.Attempt, scenario: api.Scenario, suffix: str) -> None:
    """Walk away / Accept this offer. The suffix keeps the keys unique where
    the same decision is drawn twice (the top bar and the bottom row)."""
    aid = attempt["id"]
    latest = attempt["rounds"][-1]["counterpart_offer"] if attempt["rounds"] else []
    starts = {item["id"]: item["start_value"] for item in scenario["items"]}
    status_quo = bool(latest) and all(
        offer["value"] == starts.get(offer["item_id"]) for offer in latest
    )
    # No "Walk away" at the start: there is nothing to walk away from
    # until at least one round exists.
    if attempt["rounds_used"] >= 1 and st.button(
        "Walk away", key=f"walk_{aid}{suffix}"
    ):
        close_try(aid, "NO_DEAL", "You walked away.")
    # Nothing to accept while the table still holds the start values.
    if latest and st.button(
        "Accept this offer",
        key=f"accept_{aid}{suffix}",
        type="primary",
        disabled=status_quo,
        help="Available after the counterpart changes their starting terms."
        if status_quo
        else None,
    ):
        close_try(aid, "DEAL", "You accepted the offer.")
    if status_quo:
        st.caption("No new offer to accept yet. Continue the conversation.")


def on_the_table(attempt: api.Attempt, scenario: api.Scenario) -> None:
    """One slim bar right above the input: done talking, walk away or accept."""
    latest = attempt["rounds"][-1]["counterpart_offer"] if attempt["rounds"] else []
    starts = {item["id"]: item["start_value"] for item in scenario["items"]}
    # A term still at its start value has not fallen short of anything: warn
    # only about a term the other side has actually moved and left short.
    if any(
        not offer["above_floor"] and offer["value"] != starts.get(offer["item_id"])
        for offer in latest
    ):
        st.warning("Some terms fall short of your walk-away point.")
    with st.container(key="on-the-table", horizontal=True, vertical_alignment="center"):
        with st.container(key="table-decision-label"):
            st.caption(
                "Decide on this offer"
                if latest
                else "Their starting terms are on the table"
            )
        decision_buttons(attempt, scenario, "")


def fill_message(key: str, messages, aid: int) -> None:
    """A pill was chosen: put its text in the chat input, so it can be
    edited or sent as-is — never send it straight away. The pill is
    cleared, so a rerun with the same round count can never fill it twice."""
    choice = st.session_state.get(key)
    if choice is not None:
        st.session_state[f"reply_{aid}"] = fit_to_limit(messages[choice], MESSAGE_LIMIT)
        st.session_state[key] = None


def requested_terms(scenario: api.Scenario) -> str:
    return ", ".join(
        f"{item['name']} of {fmt_value(item['target_value'], unit_of(item))}"
        for item in scenario["items"]
    )


def draft_suggestion(attempt: api.Attempt, scenario: api.Scenario) -> None:
    rounds = attempt["rounds"]
    terms = requested_terms(scenario)
    latest = rounds[-1]["counterpart_offer"] if rounds else []
    if not latest:
        heading = "Not sure how to start?"
        hint = "Say what you want. You can add one short reason."
        message = f"Could we agree on {terms}?"
    else:
        heading = "Not sure what to say next?"
        if any(not offer["above_floor"] for offer in latest):
            hint = "If the offer falls short of your limit, ask if they can improve it."
            message = f"Thanks for the offer. Could we get closer to {terms}?"
        else:
            hint = "Check the details before you agree."
            message = "Can we go over the terms once more before I decide?"

    with st.container(border=True, key="box-chat-help"):
        st.subheader(heading)
        st.markdown(hint)
        with st.container(key="quote-draft-suggestion"):
            st.markdown(plain(message))
        st.button(
            "Use this draft",
            icon=":material/edit_note:",
            key=f"use_draft_{attempt['id']}",
            on_click=st.session_state.update,
            kwargs={f"reply_{attempt['id']}": fit_to_limit(message, MESSAGE_LIMIT)},
            disabled=not ai_available(),
        )


def quick_replies(
    attempt: api.Attempt, scenario: api.Scenario, arguments: list[api.Argument]
) -> None:
    """Offer each unused suggestion in the current conversation."""
    aid, used = attempt["id"], attempt["rounds_used"]
    sent = {rnd["user_message"].strip().casefold() for rnd in attempt["rounds"]}
    texts = [a["text"] for a in arguments if a["text"].strip().casefold() not in sent]
    tactics = {
        "Ask for my target": f"Could we agree on {requested_terms(scenario)}?",
        **TACTICS,
    }
    tactics = {
        label: msg for label, msg in tactics.items() if msg.casefold() not in sent
    }

    with st.container(key="quick-replies"):
        if texts:
            key = f"argument_pick_{aid}_{used}"
            st.pills(
                "Use one of your arguments",
                list(range(len(texts))),
                format_func=lambda n: plain(texts[n]),
                key=key,
                on_change=fill_message,
                args=(key, texts, aid),
                disabled=not ai_available(),
            )
        if tactics:
            key = f"tactic_{aid}_{used}"
            st.pills(
                "Use a suggested reply" if used else "Use a suggested opening",
                list(tactics),
                key=key,
                on_change=fill_message,
                args=(key, tactics, aid),
                disabled=not ai_available(),
            )
        manage_arguments(scenario["id"], arguments)


PRACTICE_ART = "/app/static/illustrations/agora.webp"
# Round 3: the classical busts from Roni's references (Wikimedia Commons;
# see frontend/CREDITS.md). Franklin is the manager across the table,
# Aristotle the advisor figure beside the offer panel.
FRANKLIN_BUST = "/app/static/images/franklin-bust.webp"
ARISTOTLE_BUST = "/app/static/images/aristotle-bust.webp"
# Round 4: every kind has its own bust, so the counterpart panel is never
# imageless and never falls back to initials. Cicero is the orator across
# the table for a purchase (seller, landlord, tutor); Plato the client
# for a freelance quote; Socrates the questioner for anything else.
COUNTERPART_BUSTS = {
    "JOB_TERMS": FRANKLIN_BUST,
    "PURCHASE": "/app/static/images/cicero-bust.webp",
    "FREELANCE": "/app/static/images/plato-bust.webp",
    "OTHER": "/app/static/images/socrates-bust.webp",
}


def open_intro(scenario_id: int) -> None:
    """Open "Before you start" for a negotiation: the difficulty is chosen
    there, before any try is created."""
    open_screen(scenario=scenario_id, view="intro")


def enter_practice(attempt_id: int) -> None:
    """Open the practice chat for a try, skipping its intro: the user just
    came from it. open_screen clears practice_entered, so the navigation is
    done directly."""
    st.session_state["practice_entered"] = attempt_id
    st.session_state["scroll_to_top"] = True
    st.query_params.from_dict({"attempt": attempt_id})
    st.rerun()


def begin_practice(scenario: api.Scenario, difficulty: str) -> None:
    """From "Before you start": set the difficulty, create the try, enter
    the chat. A negotiation with no tries yet takes the difficulty as its
    own; one with tries keeps its own, so a different level starts a copy
    of it instead — the backend locks difficulty once tries exist."""
    target = scenario
    if difficulty != scenario["difficulty"]:
        attempts = load("Loading the room…", api.list_attempts, scenario["id"])
        if attempts:
            target = write(api.copy_scenario, scenario["id"], difficulty)
        else:
            target = write(
                api.update_scenario, scenario["id"], {"difficulty": difficulty}
            )
        if target is None:
            return
    created = write(api.create_attempt, target["id"])
    if created is None:
        return
    enter_practice(created["id"])


def intro_screen(sid: int) -> None:
    """The "Before you start" screen for a negotiation: pick the difficulty,
    then enter the practice chat."""
    scenario = load("Loading the room…", api.get_scenario, sid)
    practice_intro(scenario)


def practice_intro(
    scenario: api.Scenario,
    attempt: api.Attempt | None = None,
) -> None:
    """Before you start: how to open, the difficulty, then the chat. With no
    try yet the difficulty is picked here — Easy 3 rounds, Medium 5, Hard
    10 — and the try is created from it. For a try that already exists (a
    resume with no rounds yet) its difficulty is fixed and shown as text."""
    aid = attempt["id"] if attempt is not None else None
    with st.container(border=True, key="box-practice-intro"):
        copy, art = st.columns([1, 1], gap="large", vertical_alignment="center")
        with copy:
            st.caption(plain(scenario["title"]))
            st.title("Before you start")
            st.write(
                "Open with what you want and why. After the first offer, try a "
                "new reason or offer something in return. A strong argument can "
                "earn a larger concession. When you're ready to "
                "finish, choose **Accept this offer** or **Walk away**."
            )
            st.markdown(PRACTICE_NOTE)
            if attempt is not None:
                level = attempt["max_rounds"]
                name = next(
                    (
                        label
                        for code, label in DIFFICULTY_LABELS.items()
                        if ROUNDS_BY_DIFFICULTY[code] == level
                    ),
                    "Medium",
                )
                st.markdown(f"**Difficulty: {name} · {level} rounds**")
            else:
                picked = st.pills(
                    "Difficulty",
                    list(DIFFICULTY_LABELS),
                    default=scenario["difficulty"],
                    format_func=lambda code: (
                        f"{DIFFICULTY_LABELS[code]} · "
                        f"{ROUNDS_BY_DIFFICULTY[code]} rounds"
                    ),
                    key="intro_difficulty",
                )
            if st.button(
                "Enter practice chat",
                icon=":material/arrow_forward:",
                key=f"enter_practice_{aid or scenario['id']}",
                type="primary",
                width="stretch",
            ):
                if attempt is not None:
                    st.session_state["practice_entered"] = aid
                    st.session_state["practice_reveal"] = aid
                    st.rerun()
                else:
                    begin_practice(scenario, picked or scenario["difficulty"])
            if st.button(
                "Back to the room",
                key=f"intro_back_{aid or scenario['id']}",
                type="tertiary",
            ):
                open_screen(scenario=scenario["id"])
        with art:
            st.html(f'<img class="practice-art" src="{PRACTICE_ART}" alt="">')


def counterpart_panel(scenario: api.Scenario) -> None:
    """The black panel on the left of the practice room: who is across the
    table, as in Roni's reference. Every kind has its own classical bust
    (Franklin for job terms, Cicero for a purchase, Plato for a freelance
    quote, Socrates for anything else) — the panel is never imageless and
    never falls back to initials. Text goes through normal Streamlit
    elements (never HTML); only the fixed image src is an <img>."""
    name = scenario["counterpart"]
    bust = COUNTERPART_BUSTS.get(scenario["kind"], COUNTERPART_BUSTS["OTHER"])
    with st.container(key="counterpart-panel"):
        st.html(f'<img class="counterpart-bust" alt="" src="{api.asset_url(bust)}">')
        label_key = (
            "counterpart-placeholder"
            if name.strip().casefold() == "my manager"
            else "counterpart-name"
        )
        with st.container(key=label_key):
            st.markdown(f"**{plain(name.upper())}**")
        if scenario.get("counterpart_role"):
            st.caption(plain(scenario["counterpart_role"]))
        traits = scenario.get("counterpart_traits") or []
        if traits:
            st.caption(plain(" · ".join(traits)))


def mobile_table(attempt: api.Attempt, scenario: api.Scenario) -> None:
    """A persistent phone summary with native, working decision buttons."""
    latest = attempt["rounds"][-1]["counterpart_offer"] if attempt["rounds"] else []
    values = {offer["item_id"]: offer["value"] for offer in latest}
    items = scenario["items"]
    first = items[0]
    first_value = values.get(first["id"], first["start_value"])
    with st.container(key="mobile-table"):
        with st.container(horizontal=True, key="mobile-table-heading"):
            st.markdown("On the table")
            st.caption(f"Round {on_round(attempt)} of {attempt['max_rounds']}")
        with st.container(key="mobile-table-summary"):
            with st.container(horizontal=True, key="mobile-table-first"):
                st.markdown(f"**{plain(fmt_value(first_value, unit_of(first)))}**")
                st.caption(plain(first["name"]))
            st.html(offer_bar(first, [first_value] if latest else [], height=12))
            with st.container(key="mobile-table-goals"):
                goal = fmt_value(first["target_value"], unit_of(first))
                floor = fmt_value(first["walk_away_value"], unit_of(first))
                st.html(api.mobile_goals_html(goal, floor))
            if len(items) > 1:
                with st.container(key="mobile-table-more"):
                    for item in items[1:]:
                        with st.container(
                            horizontal=True, key=f"mobile-term-{item['id']}"
                        ):
                            st.caption(plain(item["name"]))
                            value = values.get(item["id"], item["start_value"])
                            st.markdown(f"**{plain(fmt_value(value, unit_of(item)))}**")
            starts = {item["id"]: item["start_value"] for item in items}
            if any(
                not o["above_floor"] and o["value"] != starts.get(o["item_id"])
                for o in latest
            ):
                st.caption(":orange[Some terms are below your minimum.]")
        with st.container(horizontal=True, key="mobile-table-actions"):
            decision_buttons(attempt, scenario, "_mobile")
            if not attempt["rounds"]:
                st.caption("Send your opening message to begin.")


def measure_room_layout(*, scroll_latest: bool = False) -> None:
    """Measure visible phone controls so messages clear them at any zoom."""
    st.html(
        """<script>(() => {
          window.__agoraRoomLayout?.();
          const root = document.documentElement;
          const nodes = ['.st-key-top-nav', '.st-key-mobile-table',
            '.st-key-reply-lane'];
          const variables = ['--mobile-nav-height', '--mobile-table-height',
            '--reply-height'];
          function update() {
            nodes.forEach((selector, i) => {
              const el = document.querySelector(selector);
              const height = el ? Math.ceil(el.getBoundingClientRect().height) : 0;
              const value = height + 'px';
              if (root.style.getPropertyValue(variables[i]) !== value)
                root.style.setProperty(variables[i], value);
            });
            const view = window.visualViewport;
            const height = (view ? view.height : innerHeight) + 'px';
            root.style.setProperty('--visual-height', height);
            const inset = view
              ? Math.max(0, innerHeight - view.height - view.offsetTop) : 0;
            root.style.setProperty('--keyboard-inset', inset + 'px');
          }
          const observer = new ResizeObserver(update);
          nodes.forEach(s => {
            const el = document.querySelector(s);
            if (el) observer.observe(el);
          });
          window.visualViewport?.addEventListener('resize', update);
          window.visualViewport?.addEventListener('scroll', update);
          window.__agoraRoomLayout = () => {
            observer.disconnect();
            window.visualViewport?.removeEventListener('resize', update);
            window.visualViewport?.removeEventListener('scroll', update);
          };
          update();
          document.fonts.ready.then(update);
          if (__SCROLL_LATEST__) requestAnimationFrame(() => {
            const dialogue = document.querySelector('.st-key-dialogue');
            const target = innerWidth <= 700
              ? document.getElementById('stMain') : dialogue;
            if (target) target.scrollTop = target.scrollHeight;
          });
        })();</script>""".replace(
            "__SCROLL_LATEST__", "true" if scroll_latest else "false"
        ),
        unsafe_allow_javascript=True,
    )


def practice_workspace(attempt, scenario, arguments, try_number, round_id) -> bool:
    with st.container(key="practice-workspace"):
        counterpart_panel(scenario)
        with st.container(key="offer-panel"):
            track_strip(attempt, scenario)
        with st.container(key="dialogue"):
            chat_header(attempt, scenario, try_number, live=True)
            if not attempt["rounds"]:
                st.markdown(
                    plain("Send your first message below to start the negotiation.")
                )
                with st.expander("Help with your opening message"):
                    draft_suggestion(attempt, scenario)
            conversation(attempt, scenario, try_number, arriving_round=round_id)

            full = attempt["rounds_used"] >= attempt["max_rounds"]
            if full:
                st.markdown(
                    plain(
                        f"That's {attempt['max_rounds']} rounds. "
                        "Accept the offer or walk away."
                    )
                )
            else:
                if attempt["rounds"]:
                    with st.expander(
                        "Help writing your next reply", icon=":material/edit_note:"
                    ):
                        draft_suggestion(attempt, scenario)
                quick_replies(attempt, scenario, arguments)
        with st.container(key="decision"):
            on_the_table(attempt, scenario)
        with st.container(key="offer-statue"):
            st.html(
                f'<img class="offer-art" alt="" src="{api.asset_url(ARISTOTLE_BUST)}">'
            )
    return full


def chat_screen(attempt, scenario, arguments, try_number: int) -> None:
    """A compact desktop room and a phone conversation with a fixed table."""
    aid = attempt["id"]
    if st.session_state.pop("practice_reveal", None) == aid:
        st.html('<div class="practice-transition" aria-hidden="true"></div>')
    arriving = st.session_state.pop("arriving_reply", None)
    round_id = arriving[1] if arriving and arriving[0] == aid else None
    typed = None
    with st.container(key="conversation-room"):
        full = practice_workspace(attempt, scenario, arguments, try_number, round_id)
        mobile_table(attempt, scenario)
        if not full:
            with st.container(key="reply-lane"):
                typed = st.chat_input(
                    f"Your reply to {scenario['counterpart']}…",
                    key=f"reply_{aid}",
                    disabled=not ai_available(),
                    max_chars=MESSAGE_LIMIT,
                )
                char_counter(MESSAGE_LIMIT, f"reply_{aid}", MESSAGE_LIMIT_TEXT)
    measure_room_layout(scroll_latest=round_id is not None)
    if full:
        unsent_area(aid)
        # The decision is also at the bottom: after the last round the user
        # should not have to scroll up to accept or walk away.
        with st.container(
            key="decision-bottom", horizontal=True, vertical_alignment="center"
        ):
            st.caption("Decide on this offer")
            decision_buttons(attempt, scenario, "_bottom")
        return

    message = typed
    if message:
        send(aid, message)
    unsent_area(aid)


# --- 5) Outcome, the read-only conversation, and the tries tree ---


def outcome_sentence(rows: list[api.OutcomeRow], status: str) -> str:
    """Built only from the backend's above_floor and verdicts."""
    if status == "NO_DEAL":
        return "You walked away, so nothing was agreed."
    above = sum(1 for r in rows if r["above_floor"])
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICT_ICONS}
    parts = [f"{above} of {len(rows)} items closed at or past your walk-away point."]
    if counts["REACHED_TARGET"]:
        parts.append(f"You reached your target on {counts['REACHED_TARGET']}.")
    if counts["MAXED_OUT"]:
        parts.append(f"You got all they could give on {counts['MAXED_OUT']}.")
    if counts["LEFT_ON_TABLE"]:
        parts.append(f"They had room left on {counts['LEFT_ON_TABLE']}.")
    return " ".join(parts)


def outcome_table(rows: list[api.OutcomeRow]) -> None:
    if not rows:
        return
    with st.container(border=True, key="box-table"):
        st.subheader("Terms at a glance")
        for index, row in enumerate(rows):
            if index:
                st.divider()
            unit = unit_of(row)
            agreed = (
                "No agreement"
                if row["agreed"] is None
                else fmt_value(row["agreed"], unit)
            )
            st.markdown(f"**{plain(row['name'])}**")
            with st.container(horizontal=True, key=f"result-terms-{index}"):
                for label, value in (
                    ("Your target", fmt_value(row["target_value"], unit)),
                    ("Your walk-away point", fmt_value(row["walk_away_value"], unit)),
                    ("Agreed", agreed),
                ):
                    with st.container(key=f"term-value-{index}-{label.split()[-1]}"):
                        st.caption(label)
                        st.markdown(plain(value))
            st.markdown(verdict_words(row))


TACTIC_WORDS = {
    "ANCHOR": "Named a number",
    "JUSTIFY": "Gave a reason",
    "QUESTION": "Asked a question",
    "TRADE": "Offered a trade",
    "CONCEDE": "Moved toward them",
    "ALTERNATIVE": "Mentioned another option",
    "ACCEPT": "Accepted",
    "OTHER": "Other",
}


def ask_for_feedback(aid: int) -> None:
    """POST feedback; on success the card shows it after the rerun."""
    try:
        with st.spinner("Writing your feedback…"):
            api.request_feedback(aid)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        st.error(plain(str(error)))
        return
    st.rerun()  # the review in the card is the confirmation


def moved_caption(attempt: api.Attempt) -> None:
    """How many of the rounds the backend assessed it marked as moved; nothing
    when it assessed none (no AI service, or a single round)."""
    moved, rated = api.moved_count(attempt)
    if rated == 0:
        return
    if moved == 0:
        st.caption("None of your arguments moved them this time.")
    else:
        st.caption(f"Your arguments moved them in {moved} of {rated} rounds.")


def feedback_card(attempt: api.Attempt) -> None:
    aid = attempt["id"]
    with st.container(border=True, key=f"feedback-{aid}"):
        st.subheader("Coach feedback")
        if attempt["rounds_used"] == 0:
            st.markdown("There are no rounds to review.")
            return
        feedback = load("Loading the outcome…", api.get_feedback, aid)
        if feedback is None:
            st.caption("Get a round-by-round review of this try.")
            if st.button(
                "Get feedback",
                key=f"feedback_get_{aid}",
                type="primary",
                disabled=not ai_available(),
            ):
                ask_for_feedback(aid)
            return
        moved = {r["number"] for r in attempt["rounds"] if api.argument_moved(r)}
        with st.container(key="coach-next"):
            st.markdown("**Next time**")
            st.markdown(plain(feedback["next_try"]))
        with st.container(key="coach-observations"):
            st.markdown("**What worked**")
            st.markdown("\n".join(f"- {plain(line)}" for line in feedback["strengths"]))
            if feedback["missed"]:
                st.markdown("**What you could try**")
                st.markdown(
                    "\n".join(f"- {plain(line)}" for line in feedback["missed"])
                )
        notes = feedback["rounds"]
        with st.expander("Review your messages by round", expanded=len(notes) <= 2):
            for note in notes:
                number = note["number"]
                words = TACTIC_WORDS.get(note["tactic"], "Other")
                marker = " · Moved them" if number in moved else ""
                with st.container(key=f"coach-round-{number}"):
                    st.markdown(f"**Round {number} · {words}{marker}**")
                    message = round_message(attempt, number)
                    if message:
                        excerpt = (
                            message
                            if len(message) <= 200
                            else message[:197].rstrip() + "…"
                        )
                        st.caption(plain(f"You wrote “{excerpt}”"))
                    st.markdown(plain(note["note"]))
        if feedback["model"] == "offline":
            st.caption("Built-in coach · Uses local practice rules.")
        if st.button(
            "Write it again",
            key=f"feedback_redo_{aid}",
            type="tertiary",
            disabled=not ai_available(),
        ):
            ask_for_feedback(aid)


def tree_order(attempts: list[api.Attempt]) -> list[tuple[api.Attempt, int]]:
    """Tries with no parent by id, each followed depth-first by its forks."""
    by_id = {a["id"]: a for a in attempts}
    children: dict[int | None, list[api.Attempt]] = {}
    for a in sorted(attempts, key=lambda a: a["id"]):
        parent = a["parent_attempt_id"] if a["parent_attempt_id"] in by_id else None
        children.setdefault(parent, []).append(a)
    ordered: list[tuple[api.Attempt, int]] = []

    def visit(parent: int | None, depth: int) -> None:
        for a in children.get(parent, []):
            ordered.append((a, depth))
            visit(a["id"], depth + 1)

    visit(None, 0)
    return ordered


def round_message(attempt: api.Attempt, number: int | None) -> str | None:
    for r in attempt["rounds"]:
        if r["number"] == number:
            return r["user_message"]
    return None


def try_title(attempt: api.Attempt, n: int, here: bool) -> str:
    level = difficulty_of(attempt)
    if attempt["status"] == "ACTIVE":
        title = (
            f"**Try {n}** · {level} · In progress · "
            f"round {on_round(attempt)} of {attempt['max_rounds']}"
        )
    else:
        status = "Deal" if attempt["status"] == "DEAL" else "No deal"
        used = attempt["rounds_used"]
        rounds = plural(used, "1 round", f"{used} rounds")
        title = f"**Try {n} · {level} · {status} · {rounds}**"
    return title + (" · you're here" if here else "")


def try_card(attempt, numbers, by_id, outcomes, here: int | None) -> None:
    aid = attempt["id"]
    with st.container(border=True, key=f"try-{aid}"):
        head, button = st.columns([4.4, 1.3], vertical_alignment="center")
        with head:
            st.markdown(try_title(attempt, numbers[aid], aid == here))
            st.caption(f"Started {fmt_meeting(attempt['created_at'])}")
            parent = by_id.get(attempt["parent_attempt_id"])
            if parent is not None:
                at_round = attempt["forked_at_round"]
                st.caption(f"from Try {numbers[parent['id']]}, round {at_round}")
                mine = round_message(attempt, at_round)
                if mine is not None and mine != round_message(parent, at_round):
                    st.caption("You tried instead:")
                    with st.container(key=f"quote-{aid}"):
                        st.markdown(plain(mine))
            for row in outcomes.get(aid, []):
                unit = unit_of(row)
                agreed = (
                    "—" if row["agreed"] is None else fmt_value(row["agreed"], unit)
                )
                st.markdown(
                    f"{plain(row['name'])} {plain(agreed)} · {verdict_words(row)}"
                )
        active = attempt["status"] == "ACTIVE"
        label = "Continue" if active else "View summary"
        if button.button(label, key=f"open_attempt_{aid}"):
            open_screen(attempt=aid)
        if button.button("Read conversation", key=f"read_attempt_{aid}"):
            open_screen(attempt=aid, view="chat")


def tries_tree(attempts: list[api.Attempt], here: int | None) -> None:
    numbers = try_numbers(attempts)
    by_id = {a["id"]: a for a in attempts}
    outcomes = {
        a["id"]: load("Loading the outcome…", api.history_results, a)
        for a in attempts
        if a["status"] != "ACTIVE"  # only closed tries have an outcome
    }
    st.subheader("Your tries")
    if not attempts:
        st.markdown(NO_TRIES)
    for attempt, depth in tree_order(attempts):
        if depth:
            indent = min(depth, 4)
            line, card = st.columns([indent, 20 - indent])
            with line, st.container(key=f"connector-{attempt['id']}"):
                st.space("small")
            with card:
                try_card(attempt, numbers, by_id, outcomes, here)
        else:
            try_card(attempt, numbers, by_id, outcomes, here)


def clear_attempt_deletion() -> None:
    st.session_state.pop("attempt_to_delete", None)


@st.dialog("Delete this try?", on_dismiss=clear_attempt_deletion)
def confirm_attempt_deletion(aid: int, sid: int, try_number: int) -> None:
    st.write(
        f"This permanently deletes Try {try_number}, including its conversation "
        "and outcome. This cannot be undone."
    )
    cancel, remove = st.columns(2)
    if cancel.button("Cancel", key="cancel_delete_attempt", width="stretch"):
        clear_attempt_deletion()
        st.rerun()
    if remove.button(
        "Delete permanently",
        key="confirm_delete_attempt",
        type="primary",
        width="stretch",
    ) and delete(api.delete_attempt, aid):
        clear_attempt_deletion()
        open_screen(f"Deleted Try {try_number}.", scenario=sid)


def outcome_screen(attempt, scenario, siblings, try_number: int) -> None:
    aid = attempt["id"]
    rows = load("Loading the outcome…", api.get_outcome, aid)

    with st.container(horizontal=True):
        if st.button(
            "Back to the conversation",
            icon=":material/arrow_back:",
            key=f"back_chat_{aid}",
            type="tertiary",
        ):
            open_screen(attempt=aid, view="chat")
        history_button(scenario["id"], f"summary_history_{aid}")
        if st.button(
            "Delete this try",
            icon=":material/delete:",
            key=f"delete_attempt_{aid}",
            type="tertiary",
        ):
            st.session_state["attempt_to_delete"] = aid
    used = attempt["rounds_used"]
    rounds = plural(used, "1 round", f"{used} rounds")
    status = "Deal" if attempt["status"] == "DEAL" else "No deal"
    with st.container(key="result-heading"):
        st.html(
            '<img class="result-statue" alt="" '
            f'src="{api.asset_url("/app/static/images/franklin-bust.webp")}">'
        )
        with st.container(key="label-outcome"):
            st.markdown(f"Try {try_number} · {status} after {rounds}")
        first = rows[0] if rows else None
        if attempt["status"] == "DEAL" and first and first["agreed"] is not None:
            st.title(
                plain(f"You closed at {fmt_value(first['agreed'], unit_of(first))}.")
            )
        else:
            st.title("No deal this time.")
        st.markdown(outcome_sentence(rows, attempt["status"]))

    moved_caption(attempt)
    feedback_card(attempt)
    outcome_table(rows)

    again_col, branch_col, _ = st.columns([1.3, 1.7, 2])
    if again_col.button(
        "Practise again", key=f"again_{aid}", type="primary", width="stretch"
    ):
        open_intro(scenario["id"])
    if attempt["rounds"] and branch_col.button(
        "Try a different answer", key=f"branch_pick_{aid}", width="stretch"
    ):
        st.session_state[f"fork_pick_open_{aid}"] = True
    if attempt["rounds"] and st.session_state.get(f"fork_pick_open_{aid}"):
        fork_pick_dialog(attempt, try_number)

    st.divider()
    tries_tree(siblings, here=aid)
    if st.session_state.get("attempt_to_delete") == aid:
        confirm_attempt_deletion(aid, scenario["id"], try_number)


def read_only_chat(attempt, scenario, try_number: int) -> None:
    aid = attempt["id"]
    chat_header(attempt, scenario, try_number, live=False)
    active = attempt["status"] == "ACTIVE"
    with st.container(horizontal=True):
        label = "Continue practice" if active else "View summary"
        if st.button(label, key=f"to_outcome_{aid}", type="primary"):
            open_screen(attempt=aid)
        history_button(scenario["id"], f"chat_history_{aid}")
    with st.container(border=True, key=f"box-attempt-summary-{aid}"):
        st.subheader("Attempt summary")
        used = attempt["rounds_used"]
        rounds = plural(used, "1 round", f"{used} rounds")
        if active:
            st.markdown(f"In progress · {rounds} saved")
        else:
            rows = load("Loading the outcome…", api.get_outcome, aid)
            status = "Deal" if attempt["status"] == "DEAL" else "No deal"
            st.markdown(f"{status} · {rounds}")
            st.markdown(outcome_sentence(rows, attempt["status"]))
    if attempt["rounds"]:
        track_strip(attempt, scenario)
    st.subheader("Conversation history")
    if not attempt["rounds"]:
        st.info("There are no saved messages for this attempt yet.")
        return
    conversation(attempt, scenario, try_number, show_offer_values=True)


def attempt_screen(aid: int, view: str | None) -> None:
    spinner = "Loading the conversation…"
    attempt = load(spinner, api.get_attempt, aid)
    sid = attempt["scenario_id"]
    scenario = load(spinner, api.get_scenario, sid)
    history = (
        api.attempt_history if attempt["status"] != "ACTIVE" else api.list_attempts
    )
    siblings = load(spinner, history, sid)
    numbers = try_numbers(siblings)
    try_number = numbers.get(aid, len(numbers) + 1)
    note_screen("practice" if attempt["status"] == "ACTIVE" else "outcome")
    if view == "chat":
        read_only_chat(attempt, scenario, try_number)
        return
    if attempt["status"] == "ACTIVE":
        # The intro is only for a try with no rounds yet: resuming a try
        # that already has rounds goes straight to the chat.
        if st.session_state.get("practice_entered") != aid and not attempt["rounds"]:
            practice_intro(scenario, attempt)
            return
        arguments = load(spinner, api.list_arguments, sid)
        chat_screen(attempt, scenario, arguments, try_number)
    else:
        st.session_state.pop("practice_entered", None)
        outcome_screen(attempt, scenario, siblings, try_number)


def tries_screen(sid: int) -> None:
    scenario = load("Loading the room…", api.get_scenario, sid)
    attempts = load("Loading the room…", api.attempt_history, sid)
    if st.button("← The room", key=f"back_room_{sid}", type="tertiary"):
        open_screen(scenario=sid)
    st.title(plain(scenario["title"]))
    st.header("Practice history")
    st.caption("Review each attempt’s saved conversation and result.")
    tries_tree(attempts, here=None)


# --- the page ---

st.set_page_config(
    page_title=BRAND_NAME,
    page_icon="app/static/branding/favicon.svg",
    layout="wide",
)
visual_css = api.stylesheet_text()
if appearance_theme() == "dark":
    dark_css = visual_css
    for light, dark in DARK_COLORS.items():
        dark_css = dark_css.replace(light, dark)
    st.html(
        "<style>" + dark_css + "</style>" + DARK_WIDGETS + api.architectural_frame()
    )
else:
    st.html("<style>" + visual_css + "</style>" + api.architectural_frame())
TZ = st.context.timezone  # the viewer's time zone; None means UTC


def query_id(name: str) -> int | None:
    value = st.query_params.get(name)
    return int(value) if value and value.isdigit() else None


# One anonymous id per browser session, sent with every backend call.
if "analytics_id" not in st.session_state:
    st.session_state["analytics_id"] = api.new_analytics_id()
api.set_analytics_id(st.session_state["analytics_id"])


def note_screen(name: str) -> None:
    """Count a screen once per visit: a rerun on the same screen sends nothing."""
    if st.session_state.get("last_screen") != name:
        st.session_state["last_screen"] = name
        api.track_screen(name)


# A fresh launch always opens on the Overview. The URL can still carry a
# screen from a previous visit, and a new browser session must not resume it:
# the marker is set once per session, so in-session navigation (open_screen)
# and reruns leave the URL alone. Only the theme survives the reset.
if "launched" not in st.session_state:
    st.session_state["launched"] = True
    theme = st.query_params.get("theme")
    st.query_params.clear()
    if theme is not None:
        st.query_params["theme"] = theme

scenario_id = query_id("scenario")
attempt_id = query_id("attempt")
if attempt_id is None:
    st.session_state.pop("practice_entered", None)
view = st.query_params.get("view")
is_new = st.query_params.get("new") == "1"
is_negotiations = st.query_params.get("negotiations") == "1"
is_how = st.query_params.get("how") == "1"

if api.DEMO_MODE:
    st.caption(
        ":material/lock: This demo saves practice under your login. "
        "Everyone with access sees the same workspace. Use fictional details."
    )


try:
    with st.spinner("Loading your negotiations…"):
        st.session_state["ai_available"] = api.ai_available(api.health())
except api.BackendError as error:
    backend_down(error)

all_scenarios, all_summaries = load("Loading your negotiations…", api.overview_data)
if is_new:
    screen = "new"
elif attempt_id is not None:
    screen = "attempt"
elif scenario_id is not None:
    screen = "room"
elif is_negotiations:
    screen = "negotiations"
elif is_how:
    screen = "how"
else:
    screen = "overview"
profile = load("Loading your negotiations…", api.get_profile)
USER_AVATAR = PROFILE_AVATARS[selected_avatar(profile)][1]
if is_new and "setup" in st.session_state:
    # Keep the set-up before the page reads the draft, so both agree.
    prepare_setup(st.session_state["setup"])
    keep_draft(st.session_state["setup"])
saved_draft = load("Loading your negotiations…", api.get_draft)
if not is_setup(saved_draft):
    saved_draft = None  # not a set-up the page can continue
top_nav(screen, profile)

# No status bar anywhere: a notice from a write is dropped, never shown as a
# banner. The navigation itself is the confirmation.
st.session_state.pop("notice", None)
if alert := st.session_state.pop("alert", None):
    st.error(plain(alert))
if not ai_available():
    st.warning(api.AI_UNAVAILABLE_NOTICE)

if attempt_id is not None:
    attempt_screen(attempt_id, view)
elif scenario_id is not None and view == "tries":
    note_screen("room")
    tries_screen(scenario_id)
elif scenario_id is not None and view == "intro":
    note_screen("room")
    intro_screen(scenario_id)
elif scenario_id is not None:
    note_screen("room")
    room_screen(scenario_id)
elif is_negotiations:
    note_screen("negotiations")
    negotiations_screen(all_scenarios, all_summaries)
elif is_how:
    note_screen("how")
    how_it_works_screen()
elif is_new:
    note_screen("setup")
    with st.container(key="setup-page"):
        setup_screen(saved_draft, all_scenarios)
else:
    note_screen("overview")
    overview(all_scenarios, all_summaries, saved_draft)


scroll_after_navigation()

# The analytics disclosure lives at the bottom of the page now that the
# sidebar is gone: one line, only when analytics is actually on.
if api.analytics_enabled():
    st.caption(ANALYTICS_NOTE)

if pending := st.session_state.get("negotiation_to_delete"):
    confirm_negotiation_deletion(*pending)

if not setup_in_progress():
    close_leave_home()
elif st.session_state.get("leave_home_open"):
    confirm_leave_home()
