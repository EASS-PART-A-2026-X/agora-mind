"""socratic-mind: prepare a negotiation, practise it, see how it went.

The UI contract (labels, keys, messages) is in CLAUDE.md. Every backend call
goes through api.py; the backend owns every rule and every computed fact
(verdicts, limits, best values, readiness steps, above_floor). This page turns
them into words and draws the numbers it was given.
"""

import string

import streamlit as st

import api

# --- words (CLAUDE.md, UI contract) ---

FOOTER = "Practice counterpart: scripted replies. It doesn't read your message yet."
NO_SCENARIOS = "No negotiations yet. Start with New negotiation."
NO_TRIES = "No tries yet. Start practising to make your first one."
NO_ARGUMENTS = (
    "No arguments yet. Write the two or three things you most want them to hear."
)
NEW_TRY = "New try started. Your first message opens the conversation."
TEN_ROUNDS = "That's 10 rounds. Accept the offer or walk away."
NOT_A_NUMBER = (
    "'{typed}' isn't a number. Type the amount as digits, like 18,000 or 18k."
)
NUMBERS_CAPTION = "To change these, use Edit (before your first try)."

KIND_LABELS = {
    "JOB_TERMS": "Job terms",
    "PURCHASE": "Purchase",
    "FREELANCE": "Freelance",
}
KIND_NAMES = {**KIND_LABELS, "OTHER": "Other"}  # in Edit; OTHER shows its label
KIND_BADGE = {
    "JOB_TERMS": "violet",
    "PURCHASE": "orange",
    "FREELANCE": "violet",
    "OTHER": "gray",
}
DIFFICULTY_LABELS = {"EASY": "Easy", "MEDIUM": "Medium", "HARD": "Hard"}
UNIT_LABELS = {
    "CURRENCY": "Money",
    "DAYS": "Days",
    "HOURS": "Hours",
    "PERCENT": "Percent",
    "COUNT": "Count",
}
UNIT_NAMES = {**UNIT_LABELS, "CUSTOM": "Other"}  # in Edit; CUSTOM shows its label
DIRECTION_LABELS = {"MORE": "More", "LESS": "Less"}
PRIORITY_LABELS = {"LEAD": "Lead with this", "BACKUP": "Backup"}
PRIORITY_BADGE = {"LEAD": "green", "BACKUP": "violet"}

TACTICS = {
    "Ask for their range": "Before we go further, what range do you have in mind?",
    "Anchor with a reason": "Given what I bring to this, I'm aiming for my target, "
    "and I can explain why it's fair.",
    "Propose a trade": "If you can move on this, I can be flexible on something "
    "that matters to you.",
    "Ask what would make it possible": "What would need to happen for you to say "
    "yes to my number?",
}

# The backend's steps, in order: (key, words, why).
STEPS = [
    ("date_set", "Set a date for the real talk", "A date turns practice into a plan."),
    ("arguments", "Write your arguments", "Two or three points you want them to hear."),
    ("practised", "Practise once", "Say it out loud once before it counts."),
    (
        "closed_above_floor",
        "Close a deal above your floor",
        "Proof you can get what you need.",
    ),
]

VERDICT_ICONS = {
    "REACHED_TARGET": ":material/flag:",
    "MAXED_OUT": ":material/check_circle:",
    "LEFT_ON_TABLE": ":material/trending_up:",
    "NO_DEAL": ":material/block:",
}

# Colors used inside the bars' HTML (fixed values, never user text).
PURPLE, GREEN, INK, MUTED = "#5B4A9A", "#3D7556", "#2A2540", "#655F73"
TRACK, FILL, ROOM = "#ECE6F4", "#C9BFE6", "#CFE3D5"

# Only what the theme in .streamlit/config.toml cannot do. One static string;
# selectors are data-testid attributes or st-key-* classes only.
CSS = """
<style>
[data-testid="stMainBlockContainer"] { max-width: 1180px; padding-top: 4.5rem; }
[data-testid="stSidebar"] { border-right: 1px solid #E6DFEE; }
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
  justify-content: flex-start; border-radius: 12px; padding: 0.45rem 0.8rem;
  border: none; color: #2A2540;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-tertiary"] *,
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] * {
  justify-content: flex-start; text-align: left;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {
  background: #EDE8F5;
}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { margin-top: -0.6rem; }
.st-key-nav-heading [data-testid="stCaptionContainer"],
[class*="st-key-label-"] p {
  text-transform: uppercase; letter-spacing: 0.08em; font-weight: 600;
  font-size: 0.8rem; color: #655F73;
}
.st-key-nav-heading [data-testid="stCaptionContainer"] { margin: 1rem 0 0.2rem; }
.st-key-sidebar-footer { margin-top: 3rem; }
h1 { font-size: 2.6rem !important; letter-spacing: -0.01em; }
.st-key-overview-header, .st-key-next-up, [class*="st-key-card-"],
.st-key-room-steps, .st-key-track, .st-key-on-the-table, .st-key-revealed,
.st-key-draft-card, [class*="st-key-try-"], [class*="st-key-box-"] {
  background: #FFFDFB;
}
.st-key-next-up-steps {
  background: #EDE8F5; border-radius: 18px; padding: 1.4rem 1.5rem;
}
[class*="st-key-big-"] p, [class*="st-key-bigt-"] p {
  font-family: SourceSerif4, Georgia, serif; font-size: 3.6rem;
  line-height: 1.05; margin: 0;
}
[class*="st-key-bigt-"] p { color: #5B4A9A; }
[class*="st-key-num-"] p, [class*="st-key-numt-"] p {
  font-family: SourceSerif4, Georgia, serif; font-size: 1.55rem;
  font-weight: 600; margin: 0; white-space: nowrap;
}
[class*="st-key-numt-"] p { color: #5B4A9A; }
[class*="st-key-monogram-"], [class*="st-key-mono-"] {
  background: #F6E3D6; width: 46px; height: 46px; min-width: 46px;
  border-radius: 999px; align-items: center; justify-content: center;
}
[class*="st-key-monogram-"] p, [class*="st-key-mono-"] p {
  margin: 0; font-weight: 600; color: #2A2540;
}
[class*="st-key-you-"] {
  background: #EDE8F5; border-radius: 18px; padding: 0.8rem 1.15rem;
  max-width: 75%; margin-left: auto;
}
[class*="st-key-branchrow-"] { margin-top: -0.6rem; }
[class*="st-key-round-"] p {
  display: flex; align-items: center; gap: 1rem; text-transform: uppercase;
  letter-spacing: 0.08em; color: #655F73;
}
[class*="st-key-round-"] p::before, [class*="st-key-round-"] p::after {
  content: ""; flex: 1; border-top: 1px solid #E6DFEE;
}
[class*="st-key-arg-"] {
  background: #F4F0FA; border-radius: 16px; padding: 0.85rem 1.1rem;
}
[class*="st-key-edit_"] button {
  background: #F6E3D6; color: #A04E2A; border: none; padding: 0.2rem 0.9rem;
}
[class*="st-key-quote-"] {
  background: #F7F3EE; border-radius: 12px; padding: 0.6rem 0.9rem;
}
[class*="st-key-connector-"] {
  border-left: 2px solid #E6DFEE; border-bottom: 2px solid #E6DFEE;
  border-bottom-left-radius: 12px; height: 2.4rem; width: 40%; margin-left: 45%;
}
[class*="st-key-here-"] { border: 1.5px solid #5B4A9A; border-radius: 18px; }
[class*="st-key-danger-"] { opacity: 0.85; }
[data-testid="stChatInput"] {
  box-shadow: 0 6px 24px rgba(42, 37, 64, 0.08); border-radius: 18px;
}
[data-testid="stChatMessage"] { background: transparent; }
[data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"],
[data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"] img {
  width: 40px; height: 40px; min-width: 40px; border-radius: 0; background: none;
}
[data-testid="stChatMessage"]:has([class*="st-key-you-"]) {
  flex-direction: row-reverse;
}
.st-key-next-up, [class*="st-key-card-"] { position: relative; }
[class*="st-key-open_room_"] {
  position: absolute; inset: 0; z-index: 1; margin: 0; width: 100% !important;
}
[class*="st-key-open_room_"] > div, [class*="st-key-open_room_"] button {
  width: 100%; height: 100%;
}
[class*="st-key-open_room_"] button {
  background: transparent; border: none; border-radius: 18px; cursor: pointer;
}
[class*="st-key-open_room_"] button * { opacity: 0; }
[class*="st-key-open_room_"] button:hover { background: rgba(91, 74, 154, 0.04); }
[class*="st-key-open_room_"] button:focus-visible {
  outline: 3px solid #5B4A9A; outline-offset: 2px;
}
[class*="st-key-practise_now_"] { position: relative; z-index: 2; }
.st-key-profile_avatar [role="radiogroup"] {
  display: grid; grid-template-columns: repeat(4, auto); gap: 0.5rem;
  justify-content: start;
}
.st-key-profile_avatar [role="radio"] { padding: 4px; border-radius: 999px; }
.st-key-profile_avatar img {
  height: 40px !important; width: 40px !important;
  max-height: none !important; max-width: none !important; display: block;
}
[data-testid="stProgressBarTrack"] { background: #ECE6F4; }
[data-testid="stBottomBlockContainer"] {
  max-width: 1180px; margin-left: auto; margin-right: auto;
  padding-left: 80px; padding-right: 80px;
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


def parse_number(text: str) -> float | None:
    """ "18000", "18,000", "18k", "12.5", "1.5k" -> a number; anything else None."""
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


def step_words(summary: api.Summary) -> list[tuple[bool, str, str]]:
    """The backend's four steps, in order, as (done, words, why)."""
    steps = summary["steps"]
    return [(bool(steps.get(key)), words, why) for key, words, why in STEPS]


def step_line(done: bool, words: str) -> str:
    """The mark and the words; a done step also says "Done" in words."""
    if done:
        return f":green[:material/check_circle:] {words} :green-badge[Done]"
    return f":gray[:material/radio_button_unchecked:] {words}"


def show_step(done: bool, words: str, why: str) -> None:
    st.markdown(step_line(done, plain(words)))
    st.caption(plain(why))


def floor_words(above: bool | None) -> str:
    return ":green[above your floor]" if above else ":orange[below your floor]"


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
        f'height:{DOT_SIZE}px;border-radius:50%;background:{PURPLE};"></span>'
    )


def _tick(color: str, dashed: bool = False, height: int = 22) -> str:
    style = "dashed" if dashed else "solid"
    return (
        f'<span class="bar-tick" style="display:block;width:0;height:{height}px;'
        f'border-left:2px {style} {color};"></span>'
    )


LABEL_GAP = 22.0  # labels closer than this (% of the bar) go on separate rows
LABEL_ROW = 1.45  # rem per row of labels
SINGLE_WORDS = {
    "now": "Now",
    "floor": "Your floor",
    "line": "Their line",
    "target": "Target",
}
EXTRA_COLOR = "#7A7486"  # a fork's parent, labelled "Try P <value>"
FIRST_WORDS = {"now": "Now", "floor": "Floor", "line": "Their line", "target": "Target"}
LATER_WORDS = {"floor": "your floor", "line": "their line", "target": "target"}
LABEL_ORDER = ["now", "floor", "target", "line"]


def label_text(kinds: list[str], value: str) -> str:
    """One label for one value: "Now 1,200", or, when several marks share the
    value, "Now and your floor 1,200", "Floor and their line 2"."""
    if len(kinds) == 1:
        return f"{SINGLE_WORDS[kinds[0]]} {value}"
    later = " and ".join(LATER_WORDS[k] for k in kinds[1:])
    return f"{FIRST_WORDS[kinds[0]]} and {later} {value}"


def label_rows(marks: list[tuple[float, str, str, bool]], gap: float = LABEL_GAP):
    """Give each label a row: the first row where it keeps `gap` from the label
    before it. Returns (position, text, color, bold, row), left to right."""
    last_on_row: list[float] = []
    placed = []
    for at, text, color, bold in sorted(marks, key=lambda m: m[0]):
        for row, last in enumerate(last_on_row):
            if at - last >= gap:
                last_on_row[row] = at
                break
        else:
            row = len(last_on_row)
            last_on_row.append(at)
        placed.append((at, text, color, bold, row))
    return placed


def _labels(labels: list[tuple[float, str, str, bool]]) -> str:
    """Fixed words and numbers under a bar, staggered so none overlap. Each
    label carries its position and row as data attributes (numbers only)."""
    placed = label_rows(labels)
    rows = 1 + max((row for *_, row in placed), default=0)
    spans = []
    for left, text, color, bold, row in placed:
        if left <= 4:
            align = "left:0;"
        elif left >= 96:
            align = "right:0;"
        else:
            align = f"left:{left:.2f}%;transform:translateX(-50%);"
        weight = "600" if bold else "400"
        spans.append(
            f'<span data-pos="{left:.2f}" data-row="{row}" '
            f'style="position:absolute;top:{row * LABEL_ROW:.2f}rem;{align}'
            f'color:{color};font-weight:{weight};white-space:nowrap;">{text}</span>'
        )
    return (
        f'<div style="position:relative;height:{rows * LABEL_ROW:.2f}rem;'
        f'margin-top:0.5rem;font-size:0.9rem;">{"".join(spans)}</div>'
    )


def bar_labels(start, end, unit, floor, line, target, extra=None) -> list:
    """Now, your floor, their line and target. Marks with the same value share
    one label, so a floor on the start reads "Now and your floor 1,200".
    `extra` is one more (value, fixed words) label, such as a fork's parent."""
    points = [("now", start), ("floor", floor)]
    if line is not None:
        points.append(("line", line))
    points.append(("target", target))
    by_value: dict[float, list[str]] = {}
    for kind, value in points:
        by_value.setdefault(value, []).append(kind)
    marks = []
    for value, kinds in by_value.items():
        kinds = sorted(kinds, key=LABEL_ORDER.index)
        if "line" in kinds:
            color, bold = GREEN, True
        elif "floor" in kinds:
            color, bold = INK, False
        else:
            color, bold = MUTED, False
        text = label_text(kinds, fmt_value(value, unit))
        marks.append((_pos(value, start, end), text, color, bold))
    if extra is not None:
        value, words = extra
        text = f"{words} {fmt_value(value, unit)}"
        marks.append((_pos(value, start, end), text, EXTRA_COLOR, False))
    return marks


def bar_html(
    *,
    aria: str,
    start: float,
    end: float,
    unit: str,
    floor: float,
    fill_to: float | None = None,
    past: list[float] | tuple = (),
    current: float | None = None,
    room: tuple[float, float] | None = None,
    line: float | None = None,
    parent: tuple[float, str] | None = None,
    target: float | None = None,
    gradient: bool = False,
) -> str:
    """One horizontal bar, display-only. Every value is a number; the words
    are fixed. Ticks mark the values; only `current` is a dot."""
    target = end if target is None else target

    def span(cls: str, left: float, width: float, color: str) -> str:
        return (
            f'<span class="{cls}" style="position:absolute;left:{left:.2f}%;'
            f"width:{width:.2f}%;top:50%;height:6px;transform:translateY(-50%);"
            f'border-radius:3px;background:{color};"></span>'
        )

    rail = "linear-gradient(90deg,#F6E3D6,#EDE8F5)" if gradient else TRACK
    parts = [span("bar-rail", 0, 100, rail)]
    if room is not None:
        a, b = sorted((_pos(room[0], start, end), _pos(room[1], start, end)))
        parts.append(span("bar-room", a, b - a, ROOM))
    if fill_to is not None:
        parts.append(span("bar-fill", 0, _pos(fill_to, start, end), FILL))
    parts.append(_marker(_pos(start, start, end), _tick(MUTED)))
    parts.append(_marker(_pos(target, start, end), _tick(MUTED)))
    parts.append(_marker(_pos(floor, start, end), _tick(INK, dashed=True)))
    if line is not None:
        parts.append(_marker(_pos(line, start, end), _tick(GREEN, height=30)))
    for value in past:
        parts.append(_marker(_pos(value, start, end), _tick("#8E80C4", height=12)))
    if parent is not None:
        parts.append(_marker(_pos(parent[0], start, end), _tick(EXTRA_COLOR, True)))
    if current is not None:
        parts.append(_marker(_pos(current, start, end), _dot()))
    out = (
        f'<div role="img" aria-label="{aria}" style="margin:0.2rem 0 0.4rem;">'
        f'<div style="position:relative;height:32px;">{"".join(parts)}</div>'
    )
    out += _labels(bar_labels(start, end, unit, floor, line, target, parent))
    return out + "</div>"


def ring_html(ready: int) -> str:
    """The readiness ring: a conic gradient with fixed words and two numbers."""
    share = ready / 4 * 100
    return (
        f'<div role="img" aria-label="{ready} of 4 steps ready" '
        'style="display:flex;justify-content:center;margin-bottom:0.6rem;">'
        '<div style="width:148px;height:148px;border-radius:50%;'
        f"background:conic-gradient({PURPLE} 0 {share:.1f}%,"
        f"#DCD3EE {share:.1f}% 100%);"
        'display:flex;align-items:center;justify-content:center;">'
        '<div style="width:118px;height:118px;border-radius:50%;background:#EDE8F5;'
        'display:flex;flex-direction:column;align-items:center;justify-content:center;">'
        '<span style="font-family:SourceSerif4,Georgia,serif;font-size:2.1rem;'
        f'font-weight:600;color:{INK};line-height:1;">{ready}/4</span>'
        f'<span style="font-size:0.95rem;color:{MUTED};margin-top:0.2rem;">ready</span>'
        "</div></div></div>"
    )


def numbers_aria(item: api.Item) -> str:
    unit = unit_of(item)
    return (
        f"Now {fmt_value(item['start_value'], unit)}, your floor "
        f"{fmt_value(item['walk_away_value'], unit)}, target "
        f"{fmt_value(item['target_value'], unit)}"
    )


# --- navigation, notices and errors ---


def open_screen(notice: str | None = None, **params: object) -> None:
    """Show another screen (kept in the URL, so a reload stays there)."""
    st.query_params.clear()
    for key, value in params.items():
        st.query_params[key] = str(value)
    if notice:
        st.session_state["notice"] = notice
    st.rerun()


def backend_down(error: api.BackendError) -> None:
    st.error(plain(str(error)))
    st.stop()  # nothing else works without the backend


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


def delete(call, record_id: int) -> bool:
    """A delete (204, no body). True when it worked."""
    try:
        with st.spinner("Saving…"):
            call(record_id)
    except api.BackendUnavailable as error:
        backend_down(error)
    except api.BackendError as error:
        st.error(plain(str(error)))
        return False
    return True


def start_try(scenario_id: int) -> None:
    created = write(api.create_attempt, scenario_id)
    if created is not None:
        open_screen(NEW_TRY, attempt=created["id"])


# --- sidebar ---


LOGO = (
    '<div style="display:flex;align-items:center;gap:0.8rem;margin:0.2rem 0 1rem;">'
    '<span style="display:flex;width:44px;height:44px;border-radius:12px;'
    f"background:{PURPLE};color:#FFFFFF;align-items:center;justify-content:center;"
    "font-family:SourceSerif4,Georgia,serif;font-size:1.3rem;"
    'font-weight:600;">s</span>'
    '<span style="font-family:SourceSerif4,Georgia,serif;font-size:1.4rem;'
    "white-space:nowrap;"
    f'font-weight:600;color:{INK};">socratic-mind</span></div>'
)


def picture_words(option: str) -> str:
    """A profile picture pill: the preset's image (alt text its name)."""
    if option == "upload":
        return "Your picture"
    return f"![{api.AVATAR_PRESETS[option]}]({api.preset_url(option)})"


def save_profile(profile: api.Profile, name: str, picked: str | None, upload) -> None:
    """A picked file goes first (it becomes the picture); then only what changed."""
    changes: dict = {}
    if name != profile["display_name"]:
        changes["display_name"] = name
    if upload is not None:
        uploaded = write(
            api.upload_avatar, upload.name, upload.getvalue(), upload.type or ""
        )
        if uploaded is None:
            return
    elif picked is not None and picked != profile["avatar"]:
        changes["avatar"] = picked
    if changes and write(api.update_profile, changes) is None:
        return
    if upload is None and not changes:
        st.info("Nothing to change yet.")
        return
    st.session_state["notice"] = "Profile saved."
    st.rerun()


def profile_menu(profile: api.Profile) -> None:
    with (
        st.popover("Your profile", icon=":material/person:", key="profile_menu"),
        st.form("profile_form", border=False),
    ):
        name = st.text_input(
            "Display name", value=profile["display_name"], key="profile_name"
        )
        options = list(api.AVATAR_PRESETS)
        if profile["has_avatar_image"]:
            options.append("upload")
        picked = st.pills(
            "Picture",
            options,
            default=profile["avatar"] if profile["avatar"] in options else None,
            format_func=picture_words,
            key="profile_avatar",
        )
        upload = st.file_uploader(
            "Upload your own",
            type=["png", "jpg", "jpeg"],
            max_upload_size=1,  # MB; the backend allows at most 300 KB
            key="profile_upload",
        )
        if st.form_submit_button("Save", type="primary"):
            save_profile(profile, name, picked, upload)


def sidebar(scenarios, summaries, screen: str, open_id: int | None, profile) -> None:
    with st.sidebar:
        st.html(LOGO)  # fixed words only
        if st.button(
            "Overview",
            icon=":material/home:",
            key="nav_overview",
            type="primary" if screen == "overview" else "tertiary",
            width="stretch",
        ):
            st.session_state.pop("setup", None)
            open_screen()
        if st.button(
            "New negotiation",
            icon=":material/add:",
            key="nav_new",
            type="primary" if screen == "new" else "tertiary",
            width="stretch",
        ):
            open_screen(new=1)
        with st.container(key="nav-heading"):
            st.caption("Your negotiations")
        for scenario in scenarios:
            sid = scenario["id"]
            if st.button(
                plain(scenario["title"]),
                key=f"nav_scenario_{sid}",
                type="primary" if sid == open_id else "tertiary",
                width="stretch",
            ):
                open_screen(scenario=sid)
            ready = summaries[sid]["ready_steps"]
            line = f"{fmt_day(scenario['meeting_at'])} · {ready} of 4 ready"
            st.caption(plain(line))
        with st.container(key="sidebar-footer"):
            if profile is not None:
                profile_menu(profile)
            st.caption(FOOTER)


# --- 1) Overview ---


def next_up(scenarios: list[api.Scenario]) -> api.Scenario:
    """The nearest future meeting, else the newest. By date only, never results.
    Examples are picked only when there is nothing but examples."""
    own = [s for s in scenarios if not s.get("is_example")]
    scenarios = own or scenarios
    future = [
        s for s in scenarios if s["meeting_at"] and api.is_future(s["meeting_at"], TZ)
    ]
    if future:
        return min(future, key=lambda s: api.local_time(s["meeting_at"], TZ))
    return max(scenarios, key=lambda s: s["id"])


def overview(scenarios: list[api.Scenario], summaries: dict) -> None:
    now = api.now(TZ)
    if now.hour < 12:
        greeting = "Good morning."
    elif now.hour < 18:
        greeting = "Good afternoon."
    else:
        greeting = "Good evening."
    upcoming = next_up(scenarios) if scenarios else None

    with st.container(border=True, key="overview-header"):
        left, right = st.columns([4, 1.4], vertical_alignment="center")
        with left:
            st.caption(f"{now:%A}, {now.day} {now:%B}")
            st.title(greeting)
            meeting = upcoming["meeting_at"] if upcoming else None
            if meeting and api.is_future(meeting, TZ):
                days = api.days_until(meeting, TZ)
                if days == 0:
                    when = "is today"
                elif days == 1:
                    when = "is tomorrow"
                else:
                    when = f"is in **{days} days**"
                k = 4 - summaries[upcoming["id"]]["ready_steps"]
                if k == 0:
                    ready = "You're ready."
                else:
                    ready = plural(
                        k, "1 step left to be ready.", f"{k} steps left to be ready."
                    )
                st.markdown(f"Your {plain(upcoming['title'])} {when}. {ready}")
            elif upcoming:
                st.markdown("Pick up where you left off.")
        if right.button(
            "New negotiation", icon=":material/add:", key="overview_new", type="primary"
        ):
            open_screen(new=1)

    if not scenarios:
        st.info(NO_SCENARIOS)
        return

    next_up_card(upcoming, summaries[upcoming["id"]])
    others = [s for s in scenarios if s["id"] != upcoming["id"]]
    for start in range(0, len(others), 2):
        columns = st.columns(2)
        for column, scenario in zip(columns, others[start : start + 2], strict=False):
            with column:
                scenario_card(scenario, summaries[scenario["id"]])


def next_up_card(scenario: api.Scenario, summary: api.Summary) -> None:
    sid = scenario["id"]
    items = scenario["items"]
    first = items[0]
    unit = unit_of(first)
    with st.container(border=True, key="next-up"):
        left, right = st.columns([3, 2], gap="large")
        with left:
            with st.container(horizontal=True):
                st.badge("Next up", color="violet")
                example_pill(scenario)
            st.subheader(plain(scenario["title"]))
            st.caption(
                plain(
                    f"with {scenario['counterpart']} · "
                    f"{fmt_meeting(scenario['meeting_at'])}"
                )
            )
            now_col, arrow_col, target_col = st.columns(
                [3, 0.6, 3], vertical_alignment="bottom"
            )
            with now_col:
                st.caption(plain(f"{first['name']} now"))
                with st.container(key=f"big-now-{sid}"):
                    st.markdown(plain(fmt_value(first["start_value"], unit)))
            arrow_col.markdown(":material/arrow_forward:")
            with target_col:
                st.caption("Your target")
                with st.container(key=f"bigt-target-{sid}"):
                    st.markdown(plain(fmt_value(first["target_value"], unit)))
            if len(items) > 1:
                rest = " · ".join(
                    f"{i['name']} {fmt_value(i['start_value'], unit_of(i))} → "
                    f"{fmt_value(i['target_value'], unit_of(i))}"
                    for i in items[1:]
                )
                st.caption(plain(f"+ {rest}"))
        with right, st.container(key="next-up-steps"):
            st.html(ring_html(summary["ready_steps"]))
            for done, words, why in step_words(summary):
                show_step(done, words, why)

        best = summary["best"][0] if summary["best"] else None
        if best and best["value"] is not None:
            st.divider()
            head, pill = st.columns([3, 1.4], vertical_alignment="center")
            with head, st.container(key=f"label-best-{sid}"):
                st.markdown(plain(f"Your best result so far · {first['name']}"))
            with pill:
                words = (
                    "above your floor" if best["above_floor"] else "below your floor"
                )
                st.badge(
                    plain(f"{fmt_value(best['value'], unit)} · {words}"),
                    color="green" if best["above_floor"] else "orange",
                )
            st.html(
                bar_html(
                    aria=f"{numbers_aria(first)}, best "
                    f"{fmt_value(best['value'], unit)}",
                    start=first["start_value"],
                    end=first["target_value"],
                    unit=unit,
                    floor=first["walk_away_value"],
                    fill_to=best["value"],
                    current=best["value"],
                )
            )
        practise_col, _ = st.columns([1, 4])
        if practise_col.button(
            "Practise now", key=f"practise_now_{sid}", type="primary", width="stretch"
        ):
            start_try(sid)
        card_button(scenario)


def example_pill(scenario: api.Scenario) -> None:
    """The examples added on first start say so (from the backend's flag)."""
    if scenario.get("is_example"):
        st.badge("Example", icon=":material/school:", color="gray")


def card_button(scenario: api.Scenario) -> None:
    """The whole card opens the room: one button, stretched over the card by
    CSS, named "Open <title>" for screen readers and the keyboard."""
    sid = scenario["id"]
    if st.button(plain(f"Open {scenario['title']}"), key=f"open_room_{sid}"):
        open_screen(scenario=sid)


def scenario_card(scenario: api.Scenario, summary: api.Summary) -> None:
    sid = scenario["id"]
    first = scenario["items"][0]
    unit = unit_of(first)
    with st.container(border=True, key=f"card-{sid}"):
        kind_col, meta_col = st.columns(2)
        with kind_col, st.container(horizontal=True):
            st.badge(plain(kind_name(scenario)), color=KIND_BADGE[scenario["kind"]])
            example_pill(scenario)
        if scenario["meeting_at"]:
            meta = fmt_day(scenario["meeting_at"])
        else:
            meta = f"{summary['ready_steps']} of 4 ready"
        meta_col.caption(plain(meta))
        st.subheader(plain(scenario["title"]))
        start = plain(f"{first['name']} {fmt_value(first['start_value'], unit)}")
        st.markdown(f"{start} → **{plain(fmt_value(first['target_value'], unit))}**")
        card_button(scenario)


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
    "more": "date",
    "date": "draft",
}
QUESTIONS = {
    "title": "Let's set this up together. What are you negotiating? "
    "Give it a short name.",
    "counterpart": "Who's on the other side?",
    "kind": "What kind of negotiation is it?",
    "kind_label": "What would you call it?",
    "unit": "How is it measured?",
    "unit_label": "What do you measure it in?",
    "direction": "Do you want more of it, or less?",
    "start": "What is it now?",
    "target": "And the number you're aiming for?",
    "floor": "One more, and it's the one most people skip: what's the least you'd "
    "accept? Below it, you'd rather walk away.",
    "more": "Anything else on the table?",
    "date": "When is the real conversation?",
    "draft": "Here's what you'll walk in with. Check it, pick how tough they "
    "should be, and create it.",
}
FLOOR_CAPTION = "Your floor stays private. You'll see it on the track while you talk."
OTHER_PILL = "Other…"
LABEL_PILL = "label:"  # pill code prefix for a label from GET /labels
STATIC_CHOICES = {
    "direction": DIRECTION_LABELS,
    "more": {"ADD": "Add another", "DONE": "That's it"},
}
# kind and unit: (the "Other…" code, built-in words, the GET /labels list)
LABELLED = {
    "kind": ("OTHER", KIND_LABELS, "kind_labels"),
    "unit": ("CUSTOM", UNIT_LABELS, "unit_labels"),
}
LABEL_STEPS = {"kind_label": "kind", "unit_label": "unit"}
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
    "meeting_at": "date",
    "difficulty": "draft",
}
MAX_SETUP_ITEMS = 3


def new_setup(keep: dict | None = None) -> dict:
    return {
        "step": "title",
        "item": 0,
        "answers": {
            "items": [{}],
            "kind_label": "",
            "meeting_at": None,
            "meeting_text": None,
        },
        "log": [],
        "asked": None,
        "keep": keep,
        "fix": False,
        "confirm": None,  # a pending "Did you mean …?": {"typed", "match", "value"}
        "history": [],  # snapshots before each answer, for Undo
    }


def question(state: dict) -> str:
    if state["step"] == "item_name":
        if state["item"] == 0:
            return "What's the first thing you want to agree on?"
        return "What's the next thing you want to agree on?"
    return QUESTIONS[state["step"]]


def ask(state: dict) -> None:
    """Add the current question to the chat once."""
    marker = (state["step"], state["item"])
    if state["asked"] == marker:
        return
    caption = FLOOR_CAPTION if state["step"] == "floor" else None
    state["log"].append({"role": "coach", "text": question(state), "caption": caption})
    state["asked"] = marker


def say(state: dict, role: str, text: str) -> None:
    state["log"].append({"role": role, "text": text, "caption": None})


# What Undo restores: everything an answer can change.
SNAPSHOT = ("step", "item", "answers", "log", "asked", "keep", "fix", "confirm")


def clone(value):
    """A deep copy of the set-up's plain data (dicts, lists, tuples, scalars)."""
    if isinstance(value, dict):
        return {k: clone(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return type(value)(clone(v) for v in value)
    return value


def remember(state: dict) -> None:
    """Keep the set-up as it is before an answer, so Undo can go back to it."""
    state.setdefault("history", []).append({k: clone(state[k]) for k in SNAPSHOT})


def undo(state: dict) -> None:
    """Back exactly one answer: that question is open again with its input,
    and the answer and everything after it are gone."""
    state.update(state["history"].pop())


def reask(state: dict, typed: str, sentence: str) -> None:
    """Show what was typed and why it can't be used, then ask again."""
    remember(state)
    say(state, "you", typed)
    say(state, "coach", sentence)
    state["asked"] = None
    st.rerun()


def choice_options(step: str, labels: api.Labels) -> dict[str, str]:
    """Pill codes and their words; kind and unit add earlier labels and Other…"""
    if step in STATIC_CHOICES:
        return STATIC_CHOICES[step]
    other, builtins, listed = LABELLED[step]
    earlier = {f"{LABEL_PILL}{label}": label for label in labels[listed]}
    return {**builtins, **earlier, other: OTHER_PILL}


def choice_value(step: str, code: str):
    """kind and unit answers are (code, label); "Other…" has no label yet."""
    if step not in LABELLED:
        return code
    other = LABELLED[step][0]
    if code.startswith(LABEL_PILL):
        return (other, code.removeprefix(LABEL_PILL))
    return (code, "")


def shown_answer(step: str, value) -> str:
    if step in LABELLED or step in LABEL_STEPS:
        code, label = value
        builtins = LABELLED[LABEL_STEPS.get(step, step)][1]
        return label or builtins.get(code, OTHER_PILL)
    if step in STATIC_CHOICES:
        return STATIC_CHOICES[step][value]
    if step in NUMBER_STEPS:
        return fmt_number(value)
    if step == "date":
        return value[1] or "No date yet"
    return str(value)


def kept_value(state: dict):
    """The earlier answer for this question, after "Change something"."""
    keep, step = state["keep"], state["step"]
    if not keep or step in ("more", "draft"):
        return None
    if step in ("kind", "kind_label"):
        if keep.get("kind") is None or (step == "kind_label" and not keep.get(step)):
            return None
        return (keep["kind"], keep.get("kind_label", ""))
    items = keep.get("items", [])
    current = items[state["item"]] if state["item"] < len(items) else {}
    if step in ("unit", "unit_label"):
        if current.get("unit") is None or (
            step == "unit_label" and not current.get(step)
        ):
            return None
        return (current["unit"], current.get("unit_label", ""))
    if step in ITEM_FIELDS:
        return current.get(ITEM_FIELDS[step])
    if step == "date":
        return (keep.get("meeting_at"), keep.get("meeting_text"))
    return keep.get(step)


def answer(state: dict, value, shown: str) -> None:
    remember(state)
    state["confirm"] = None
    step, answers = state["step"], state["answers"]
    item = answers["items"][state["item"]]
    say(state, "you", shown)
    if step in ("kind", "kind_label"):
        answers["kind"], answers["kind_label"] = value
    elif step in ("unit", "unit_label"):
        item["unit"], label = value
        if label:
            item["unit_label"] = label
        else:
            item.pop("unit_label", None)
    elif step in ITEM_FIELDS:
        item[ITEM_FIELDS[step]] = value
    elif step == "date":
        answers["meeting_at"], answers["meeting_text"] = value
    elif step != "more":
        answers[step] = value

    if step in LABELLED and value[0] == LABELLED[step][0] and not value[1]:
        state["step"] = f"{step}_label"  # "Other…": ask for its name first
    elif state["fix"]:  # back from a 422: straight on to the draft
        state["fix"] = False
        state["step"] = "draft"
    elif step == "floor":
        full = len(answers["items"]) >= MAX_SETUP_ITEMS
        state["step"] = "date" if full else "more"
    elif step == "more" and value == "ADD":
        answers["items"].append({})
        state["item"] += 1
        state["step"] = "item_name"
    else:
        state["step"] = NEXT_STEP[step]


def setup_item(item: dict) -> api.ItemIn:
    """An item as the backend takes it: unit_label only for CUSTOM."""
    fields = ["name", "unit", "direction", "start_value", "target_value"]
    out = {k: item[k] for k in fields if k in item}
    if item.get("unit") == "CUSTOM":
        out["unit_label"] = item.get("unit_label", "")
    if "walk_away_value" in item:
        out["walk_away_value"] = item["walk_away_value"]
    return out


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


def label_value(step: str, typed: str, labels: api.Labels):
    """A typed kind or unit name, and the existing word it may have meant."""
    other, builtins, listed = LABELLED[LABEL_STEPS[step]]
    by_word = {word: (code, "") for code, word in builtins.items()}
    by_word.update({label: (other, label) for label in labels[listed]})
    match = api.closest_label(typed, list(by_word))
    meant = None if match is None else (match, by_word[match])
    return (other, typed), meant


def confirm_pills(state: dict, n: int):
    """ "Did you mean …?": Yes picks the existing word, No keeps the typed text."""
    confirm = state["confirm"]
    yes, no = f"Yes, {confirm['match']}", f"No, keep {confirm['typed']}"
    picked = st.pills(
        "Did you mean it?",
        [yes, no],
        format_func=plain,
        label_visibility="collapsed",
        key=f"setup_confirm_{state['step']}_{n}",
    )
    if picked is None:
        return None
    # answer() clears the pending question after Undo's snapshot keeps it.
    if picked == yes:
        return (tuple(confirm["meant"]), yes)
    return ((LABELLED[LABEL_STEPS[state["step"]]][0], confirm["typed"]), no)


def back_to_field(state: dict, error: dict) -> None:
    """After a 422 at Create, go back to the question that owns the field."""
    loc = [part for part in error.get("loc", []) if part != "body"]
    item = next((part for part in loc if isinstance(part, int)), 0)
    field = loc[-1] if loc else "title"
    if isinstance(field, int):  # an error on a whole item
        floor = error.get("type") == "floor_out_of_range"
        field = "walk_away_value" if floor else "target_value"
    if field == "items":
        field = "name"
    state["step"] = FIELD_STEPS.get(str(field), "title")
    if state["step"] in ITEM_FIELDS or state["step"] == "unit":
        state["item"] = item
    state["fix"] = state["step"] != "draft"
    state["asked"] = None


def create_from_setup(state: dict, difficulty: str) -> None:
    answers = state["answers"]
    try:
        with st.spinner("Saving…"):
            created = api.create_scenario(
                title=answers["title"],
                counterpart=answers["counterpart"],
                kind=answers["kind"],
                kind_label=answers.get("kind_label", ""),
                difficulty=difficulty,
                items=[setup_item(item) for item in answers["items"]],
                meeting_at=answers["meeting_at"],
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
        st.session_state.pop("setup", None)
        open_screen(f"Created “{created['title']}”.", scenario=created["id"])


def draft_card(state: dict) -> None:
    answers = state["answers"]
    with st.container(border=True, key="draft-card"):
        head, tag = st.columns([3, 1])
        with head:
            st.subheader(plain(answers["title"]))
            kind = kind_name(answers)
            st.caption(plain(f"with {answers['counterpart']} · {kind}"))
        with tag, st.container(key="label-goal"):
            st.markdown("Your goal")
        rows = [
            {
                "Item": item["name"],
                "Now": fmt_value(item["start_value"], unit_of(item)),
                "Your floor": fmt_value(item["walk_away_value"], unit_of(item)),
                "Your target": fmt_value(item["target_value"], unit_of(item)),
            }
            for item in answers["items"]
        ]
        st.table(rows, hide_index=True)
        st.caption(plain(answers["meeting_text"] or "No date yet"))
        pills_col, change_col, create_col = st.columns(
            [2, 1, 1.4], vertical_alignment="bottom"
        )
        with pills_col:
            difficulty = st.pills(
                "Difficulty",
                list(DIFFICULTY_LABELS),
                default="MEDIUM",
                required=True,
                format_func=DIFFICULTY_LABELS.get,
                key="setup_difficulty",
            )
        if change_col.button("Change something", key="setup_change", width="stretch"):
            st.session_state["setup"] = new_setup(keep=dict(answers))
            st.rerun()
        if create_col.button(
            "Create and open the room",
            key="setup_create",
            type="primary",
            width="stretch",
        ):
            create_from_setup(state, difficulty or "MEDIUM")


def setup_screen() -> None:
    state = st.session_state.setdefault("setup", new_setup())
    state.setdefault("confirm", None)
    labels = load("Loading your negotiations…", api.get_labels)
    ask(state)

    head, note = st.columns([3, 2], vertical_alignment="bottom")
    head.title("New negotiation")
    note.caption("A few questions, then you practise.")
    st.divider()

    yours = [n for n, entry in enumerate(state["log"]) if entry["role"] != "coach"]
    latest = yours[-1] if yours and state.get("history") else None
    for n, entry in enumerate(state["log"]):
        coach = entry["role"] == "coach"
        avatar = api.COACH_AVATAR if coach else USER_AVATAR
        with st.chat_message("assistant" if coach else "user", avatar=avatar):
            st.markdown(plain(entry["text"]))
            if entry["caption"]:
                st.caption(plain(entry["caption"]))
            if n == latest and st.button(
                "Undo", icon=":material/undo:", key="setup_undo", type="tertiary"
            ):
                undo(state)
                st.rerun()

    step, n = state["step"], state["item"] + 1
    chosen = None
    confirming = state["confirm"] is not None
    kept = None if confirming else kept_value(state)
    if kept is not None and kept != (None, None):
        label = f"Keep “{shown_answer(step, kept)}”"
        if st.pills(
            "Your earlier answer",
            [label],
            format_func=plain,
            label_visibility="collapsed",
            key=f"setup_keep_{step}_{n}",
        ):
            chosen = (kept, shown_answer(step, kept))

    if confirming:
        chosen = confirm_pills(state, n)
    elif (step in STATIC_CHOICES or step in LABELLED) and chosen is None:
        options = choice_options(step, labels)
        picked = st.pills(
            "Choose one",  # the question itself is in the coach's message
            list(options),
            format_func=lambda code: plain(options[code]),
            label_visibility="collapsed",
            key=f"setup_{step}_{n}",
        )
        if picked:
            chosen = (choice_value(step, picked), options[picked])
    elif step == "date" and chosen is None:
        day_col, time_col, use_col = st.columns(
            [2, 1.4, 1.4], vertical_alignment="bottom"
        )
        day = day_col.date_input("Date", value="today", key="setup_date")
        at = time_col.time_input("Time", value="09:00", key="setup_time")
        if use_col.button("Use this date", key="setup_date_ok", width="stretch"):
            text = f"{day:%a} {day.day} {day:%b}, {at:%H:%M}"
            chosen = ((api.to_utc_iso(day, at, TZ), text), text)
        if st.pills(
            "No date",
            ["No date yet"],
            label_visibility="collapsed",
            key="setup_no_date",
        ):
            chosen = ((None, None), "No date yet")
    elif step == "draft":
        with st.chat_message("assistant", avatar=api.COACH_AVATAR):
            draft_card(state)

    typing = (step in TEXT_STEPS or step in NUMBER_STEPS) and not confirming
    typed = st.chat_input(
        "Type your answer…" if typing else "Pick one of the options above",
        key="setup_input",
        disabled=not typing,
    )
    if typed and typing and chosen is None:
        typed = typed.strip()
        if step in NUMBER_STEPS:
            number = parse_number(typed)
            if number is None:
                reask(state, typed, NOT_A_NUMBER.format(typed=typed))
            chosen = (number, fmt_number(number))
        elif step in LABEL_STEPS:
            value, meant = label_value(step, typed, labels)
            if meant is not None:
                remember(state)
                state["confirm"] = {
                    "typed": typed,
                    "match": meant[0],
                    "meant": meant[1],
                }
                say(state, "you", typed)
                say(state, "coach", f"Did you mean {meant[0]}?")
                st.rerun()
            chosen = (value, typed)
        else:
            chosen = (typed, typed)

    if chosen is not None:
        if step in CHECKED_STEPS:
            check_number(state, chosen[0], chosen[1])
        answer(state, chosen[0], chosen[1])
        st.rerun()


# --- 3) The room ---


def close_edit_dialog() -> None:
    for key in [k for k in st.session_state if str(k).startswith("edit_open_")]:
        st.session_state[key] = False


def item_rows(scenario: api.Scenario, locked: bool) -> list[dict]:
    sid = scenario["id"]
    units, directions = list(UNIT_NAMES), list(DIRECTION_LABELS)
    items = []
    for n, item in enumerate(scenario["items"], 1):
        cols = st.columns([2, 1.2, 1.2, 1, 1.1, 1.1, 1.1])
        name = cols[0].text_input(
            "Name", value=item["name"], disabled=locked, key=f"edit_item_{n}_name_{sid}"
        )
        unit = cols[1].selectbox(
            "Unit",
            units,
            index=units.index(item["unit"]),
            format_func=UNIT_NAMES.get,
            disabled=locked,
            key=f"edit_item_{n}_unit_{sid}",
        )
        unit_label = cols[2].text_input(
            "Unit name",
            value=item.get("unit_label", ""),
            disabled=locked,
            key=f"edit_item_{n}_unit_label_{sid}",
        )
        direction = cols[3].selectbox(
            "More or less",
            directions,
            index=directions.index(item["direction"]),
            format_func=DIRECTION_LABELS.get,
            disabled=locked,
            key=f"edit_item_{n}_direction_{sid}",
        )
        values = {}
        for col, label, field in (
            (cols[4], "Now", "start_value"),
            (cols[5], "Your floor", "walk_away_value"),
            (cols[6], "Target", "target_value"),
        ):
            values[field] = col.number_input(
                label,
                value=float(item[field]),
                min_value=0.0,
                disabled=locked,
                key=f"edit_item_{n}_{field}_{sid}",
            )
        row = {"name": name, "unit": unit, "direction": direction, **values}
        if unit == "CUSTOM":
            row["unit_label"] = unit_label
        items.append(row)
    return items


@st.dialog("Edit negotiation", width="large", on_dismiss=close_edit_dialog)
def edit_dialog(scenario: api.Scenario, locked: bool) -> None:
    sid = scenario["id"]
    meeting = scenario["meeting_at"]
    local = api.local_time(meeting, TZ) if meeting else None
    with st.form(f"edit_form_{sid}", border=False):
        title = st.text_input("Title", value=scenario["title"], key=f"edit_title_{sid}")
        counterpart = st.text_input(
            "Who's on the other side?",
            value=scenario["counterpart"],
            key=f"edit_counterpart_{sid}",
        )
        role = st.text_input(
            "Their role", value=scenario["counterpart_role"], key=f"edit_role_{sid}"
        )
        traits = st.multiselect(
            "Traits",
            scenario["counterpart_traits"],
            default=scenario["counterpart_traits"],
            accept_new_options=True,
            max_selections=5,
            key=f"edit_traits_{sid}",
        )
        day_col, time_col, none_col = st.columns(
            [2, 1.4, 1.4], vertical_alignment="bottom"
        )
        day = day_col.date_input(
            "Date", value=local.date() if local else "today", key=f"edit_date_{sid}"
        )
        at = time_col.time_input(
            "Time", value=local.time() if local else "09:00", key=f"edit_time_{sid}"
        )
        no_date = none_col.checkbox(
            "No date yet", value=local is None, key=f"edit_no_date_{sid}"
        )
        context = st.text_area(
            "Context", value=scenario["context"], key=f"edit_context_{sid}"
        )
        kinds, levels = list(KIND_NAMES), list(DIFFICULTY_LABELS)
        kind_col, label_col, level_col = st.columns(3)
        kind = kind_col.selectbox(
            "Kind",
            kinds,
            index=kinds.index(scenario["kind"]),
            format_func=KIND_NAMES.get,
            disabled=locked,
            key=f"edit_kind_{sid}",
        )
        kind_label = label_col.text_input(
            "Name for Other",
            value=scenario.get("kind_label", ""),
            key=f"edit_kind_label_{sid}",
        )
        difficulty = level_col.selectbox(
            "Difficulty",
            levels,
            index=levels.index(scenario["difficulty"]),
            format_func=DIFFICULTY_LABELS.get,
            disabled=locked,
            key=f"edit_difficulty_{sid}",
        )
        items = item_rows(scenario, locked)
        if locked:
            st.caption("Locked once you've practised")
        submitted = st.form_submit_button("Save changes", type="primary")
    if not submitted:
        return

    changes: dict = {}
    for field, value in (
        ("title", title),
        ("counterpart", counterpart),
        ("counterpart_role", role),
        ("context", context),
    ):
        if value != scenario[field]:
            changes[field] = value
    if kind_label != scenario.get("kind_label", ""):
        changes["kind_label"] = kind_label
    if list(traits) != scenario["counterpart_traits"]:
        changes["counterpart_traits"] = list(traits)
    new_meeting = None if no_date else api.to_utc_iso(day, at, TZ)
    if new_meeting != meeting:
        changes["meeting_at"] = new_meeting
    if not locked:  # the backend would refuse these with 409 once tries exist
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
        st.info("Nothing to change yet.")
        return
    hint = "Fix the fields above and press Save changes again."
    saved = write(api.update_scenario, sid, changes, hint=hint)
    if saved is not None:
        close_edit_dialog()
        open_screen(f"Saved “{saved['title']}”.", scenario=sid)


def priority_pills(key: str, default: str) -> str:
    picked = st.pills(
        "Priority",
        list(PRIORITY_LABELS),
        default=default,
        required=True,
        format_func=PRIORITY_LABELS.get,
        key=key,
    )
    return picked or default


def new_argument_form(sid: int) -> None:
    with st.form(f"new_argument_{sid}"):
        text = st.text_area("Your argument", key=f"new_argument_text_{sid}")
        priority = priority_pills(f"new_argument_priority_{sid}", "BACKUP")
        if st.form_submit_button("Save", type="primary"):
            hint = "Fix it and press Save again."
            if write(api.create_argument, sid, text, priority, hint=hint) is not None:
                st.session_state[f"adding_{sid}"] = False
                open_screen("Argument added.", scenario=sid)


def argument_row(sid: int, argument: api.Argument) -> None:
    aid = argument["id"]
    with st.container(key=f"arg-{aid}"):
        icon_col, text_col, badge_col, menu_col = st.columns(
            [0.5, 5.2, 2.6, 0.9], vertical_alignment="center"
        )
        lead = argument["priority"] == "LEAD"
        icon = ":material/campaign:" if lead else ":material/notes:"
        icon_col.markdown(f":violet[{icon}]")
        text_col.markdown(plain(argument["text"]))
        with badge_col:
            st.badge(
                PRIORITY_LABELS[argument["priority"]],
                color=PRIORITY_BADGE[argument["priority"]],
            )
        with menu_col.popover(
            "", icon=":material/more_horiz:", key=f"argument_menu_{aid}"
        ):
            with st.form(f"edit_argument_{aid}", border=False):
                st.caption("Edit")
                text = st.text_area(
                    "Your argument",
                    value=argument["text"],
                    key=f"edit_argument_text_{aid}",
                )
                priority = priority_pills(
                    f"edit_argument_priority_{aid}", argument["priority"]
                )
                if st.form_submit_button("Save", type="primary"):
                    changes = {}
                    if text != argument["text"]:
                        changes["text"] = text
                    if priority != argument["priority"]:
                        changes["priority"] = priority
                    hint = "Fix it and press Save again."
                    if not changes:
                        st.info("Nothing to change yet.")
                    elif write(api.update_argument, aid, changes, hint=hint):
                        open_screen("Argument saved.", scenario=sid)
            if st.button(
                "Delete", icon=":material/delete:", key=f"delete_argument_{aid}"
            ):
                if delete(api.delete_argument, aid):
                    open_screen("Argument deleted.", scenario=sid)


def arguments_card(sid: int, arguments: list[api.Argument]) -> None:
    with st.container(border=True, key=f"box-arguments-{sid}"):
        head, add = st.columns([3, 1.3], vertical_alignment="center")
        with head:
            st.subheader("Your arguments")
            st.caption("They show up as quick replies while you practise.")
        if add.button(
            "Add argument",
            icon=":material/add:",
            key=f"add_argument_{sid}",
            type="primary",
            width="stretch",
        ):
            st.session_state[f"adding_{sid}"] = True
        if st.session_state.get(f"adding_{sid}"):
            new_argument_form(sid)
        if not arguments:
            st.markdown(NO_ARGUMENTS)
        for argument in arguments:  # the backend's order: LEAD first
            argument_row(sid, argument)


def numbers_card(scenario: api.Scenario) -> None:
    with st.container(border=True, key=f"box-numbers-{scenario['id']}"):
        st.subheader("Your numbers")
        st.caption(NUMBERS_CAPTION)
        for item in scenario["items"]:
            iid, unit = item["id"], unit_of(item)
            st.caption(plain(item["name"]))
            cols = st.columns(3)
            for col, label, field, key in (
                (cols[0], "Now", "start_value", f"num-now-{iid}"),
                (cols[1], "Your floor", "walk_away_value", f"num-floor-{iid}"),
                (cols[2], "Target", "target_value", f"numt-target-{iid}"),
            ):
                with col:
                    st.caption(label)
                    with st.container(key=key):
                        st.markdown(plain(fmt_value(item[field], unit)))
            st.html(
                bar_html(
                    aria=numbers_aria(item),
                    start=item["start_value"],
                    end=item["target_value"],
                    unit=unit,
                    floor=item["walk_away_value"],
                    gradient=True,
                )
            )


def other_side_card(scenario: api.Scenario) -> None:
    sid = scenario["id"]
    with st.container(border=True, key=f"box-other-{sid}"):
        with st.container(key=f"label-other-{sid}"):
            st.markdown("The other side")
        mono_col, name_col = st.columns([1, 4], vertical_alignment="center")
        with mono_col, st.container(key=f"monogram-{sid}", width=46, height=46):
            st.markdown(plain(scenario["counterpart"][:1].upper()))
        with name_col:
            st.markdown(f"**{plain(first_upper(scenario['counterpart']))}**")
            if scenario["counterpart_role"]:
                st.caption(plain(scenario["counterpart_role"]))
        if scenario["counterpart_traits"]:
            with st.container(horizontal=True):
                for n, trait in enumerate(scenario["counterpart_traits"]):
                    st.badge(plain(trait), color="violet" if n % 2 == 0 else "orange")
        st.caption(
            "The AI counterpart will play them this way (EX3). "
            "The scripted one ignores it."
        )


def try_chip_label(attempt: api.Attempt, number: int, rows) -> str:
    if attempt["status"] == "ACTIVE":
        return f"Try {number} · in progress, round {on_round(attempt)}"
    if attempt["status"] == "NO_DEAL" or not rows or rows[0]["agreed"] is None:
        return f"Try {number} · no deal"
    first = rows[0]
    value = plain(fmt_value(first["agreed"], unit_of(first)))
    return f"Try {number} · {value} · {floor_words(first['above_floor'])}"


def steps_card(summary: api.Summary) -> None:
    with st.container(border=True, key="room-steps"):
        words = step_words(summary)
        first_open = next((n for n, (done, *_) in enumerate(words) if not done), None)
        for n, (col, (done, text, why)) in enumerate(
            zip(st.columns(4), words, strict=True)
        ):
            with col:
                if n == first_open:
                    st.badge("Now", color="violet")
                else:
                    st.caption(f"Step {n + 1}")
                show_step(done, text, why)
        ready = summary["ready_steps"]
        st.progress(ready / 4, text=f"{ready} of 4 ready")


def tries_card(sid: int, attempts: list[api.Attempt]) -> None:
    numbers = try_numbers(attempts)
    with st.container(border=True, key=f"box-tries-{sid}"):
        head, link = st.columns([3, 1], vertical_alignment="center")
        head.subheader("Your tries")
        if link.button("See all and compare", key=f"all_tries_{sid}", type="tertiary"):
            open_screen(scenario=sid, view="tries")
        if not attempts:
            st.markdown(NO_TRIES)
        with st.container(horizontal=True):
            for attempt in sorted(attempts, key=lambda a: a["id"]):
                aid = attempt["id"]
                rows = None
                if attempt["status"] == "DEAL":  # only closed tries have an outcome
                    rows = load("Loading the room…", api.get_outcome, aid)
                label = try_chip_label(attempt, numbers[aid], rows)
                if st.button(label, key=f"try_chip_{aid}"):
                    open_screen(attempt=aid)


def room_screen(sid: int) -> None:
    scenario = load("Loading the room…", api.get_scenario, sid)
    summary = load("Loading the room…", api.get_summary, sid)
    arguments = load("Loading the room…", api.list_arguments, sid)
    attempts = load("Loading the room…", api.list_attempts, sid)

    head, start = st.columns([4, 1.3], vertical_alignment="center")
    with head:
        with st.container(key="label-room"):
            st.markdown("The negotiation room")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.title(plain(scenario["title"]))
            example_pill(scenario)
            if st.button("Edit", icon=":material/edit:", key=f"edit_{sid}"):
                st.session_state[f"edit_open_{sid}"] = True
        st.caption(
            plain(
                f"Talk with {scenario['counterpart']} · "
                f"{fmt_meeting(scenario['meeting_at'])} · "
                f"{DIFFICULTY_LABELS[scenario['difficulty']]}"
            )
        )
    if start.button(
        "Start practising",
        icon=":material/arrow_forward:",
        key=f"start_{sid}",
        type="primary",
    ):
        start_try(sid)
    if st.session_state.get(f"edit_open_{sid}"):
        edit_dialog(scenario, locked=summary["tries"] > 0)

    steps_card(summary)
    left, right = st.columns([3, 2], gap="medium")
    with left:
        arguments_card(sid, arguments)
    with right:
        numbers_card(scenario)
        other_side_card(scenario)
    tries_card(sid, attempts)

    with st.container(key=f"danger-{sid}"):
        st.divider()
        if st.button(
            "Delete negotiation",
            icon=":material/delete:",
            key=f"delete_scenario_{sid}",
            type="tertiary",
        ) and delete(api.delete_scenario, sid):
            open_screen(f"Deleted “{scenario['title']}”.")


# --- 4) Practice chat ---


def offers_by_item(attempt: api.Attempt) -> dict[int, list[api.Offer]]:
    by_item: dict[int, list[api.Offer]] = {}
    for rnd in attempt["rounds"]:
        for offer in rnd["counterpart_offer"]:
            by_item.setdefault(offer["item_id"], []).append(offer)
    return by_item


def track_item(item: api.Item, offers: list[api.Offer]) -> tuple[bool, bool] | None:
    """Draw one item of the track; return (below the floor, moved) if offered."""
    unit = unit_of(item)
    name_col, offer_col = st.columns([1, 1.4])
    name_col.markdown(f"**{plain(item['name'])}**")
    values = [o["value"] for o in offers]
    result = None
    if offers:
        latest = offers[-1]
        change = values[-1] - values[-2] if len(values) > 1 else 0
        if change:
            move = f":green[{plain(fmt_change(change, unit))} this round]"
        else:
            move = ":gray[no move yet]"
        value = plain(fmt_value(latest["value"], unit))
        offer_col.markdown(f"On the table **{value}** {move}")
        result = (not latest["above_floor"], bool(change))
    aria = numbers_aria(item)
    if values:
        listed = ", ".join(fmt_value(v, unit) for v in values)
        aria += f", offers {listed}, on the table {fmt_value(values[-1], unit)}"
    st.html(
        bar_html(
            aria=aria,
            start=item["start_value"],
            end=item["target_value"],
            unit=unit,
            floor=item["walk_away_value"],
            fill_to=values[-1] if values else None,
            past=values[:-1],
            current=values[-1] if values else None,
        )
    )
    return result


def track_card(attempt: api.Attempt, scenario: api.Scenario) -> None:
    by_item = offers_by_item(attempt)
    with st.container(border=True, key="track"):
        head, note = st.columns([1, 2])
        with head, st.container(key="label-track"):
            st.markdown("The track")
        note.caption("How far their offer has moved toward your target")
        if not attempt["rounds"]:
            st.markdown("No offer yet. Send your first message.")
        results = [
            r
            for item in scenario["items"]
            if (r := track_item(item, by_item.get(item["id"], []))) is not None
        ]
        if results:
            n = len(results)
            below = sum(1 for b, _ in results if b)
            moved = sum(1 for _, m in results if m)
            sentence = (
                "Every offer is above your floor."
                if below == 0
                else f"{below} of {n} offers are below your floor."
            )
            if len(attempt["rounds"]) > 1:
                sentence += (
                    f" They moved on {moved} of {n} items this round."
                    if moved
                    else " They didn't move this round."
                )
            st.markdown(sentence)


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
    text = st.text_area(label, key=f"fork_text_{rnd['id']}")
    if st.button("Branch from here", key=f"fork_submit_{rnd['id']}", type="primary"):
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
    text = st.text_area(label, key=f"fork_pick_text_{aid}")
    if st.button("Branch from here", key=f"fork_pick_submit_{aid}", type="primary"):
        branch(attempt, number, text, try_number)


def offer_chips(rnd: api.Round, items: dict, previous: dict[int, float]) -> None:
    """Small chips under their message: the change since their last offer."""
    with st.container(horizontal=True):
        for offer in rnd["counterpart_offer"]:
            item = items.get(offer["item_id"])
            if item is None:
                continue
            before = previous.get(offer["item_id"])
            if before is None:
                value = fmt_value(offer["value"], unit_of(item))
                text, color = f"{item['name']} {value}", "gray"
            elif offer["value"] != before:
                change = fmt_change(offer["value"] - before, unit_of(item))
                text, color = f"{item['name']} {change}", "green"
            else:
                text, color = f"{item['name']}, no move", "gray"
            st.badge(plain(text), color=color)
            previous[offer["item_id"]] = offer["value"]


def conversation(attempt: api.Attempt, scenario: api.Scenario, try_number: int):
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
                st.markdown(plain(rnd["user_message"]))
            with st.container(
                key=f"branchrow-{rid}", horizontal=True, horizontal_alignment="right"
            ):
                if st.button(
                    "Try a different answer here", key=f"branch_{rid}", type="tertiary"
                ):
                    st.session_state["fork_round_id"] = rid
        with (
            st.chat_message("assistant", avatar=them),
            st.container(key=f"them-{rid}"),
        ):
            st.caption(f"**{plain(name)}**")
            reply = rnd["counterpart_message"]
            st.markdown(plain(reply) if reply else "No reply was saved for this round.")
            offer_chips(rnd, items, previous)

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
            api.send_round(aid, text)
    except api.BackendError as error:
        st.session_state[unsent_key] = text
        st.error(plain(str(error)))
        if isinstance(error, api.BackendUnavailable):
            unsent_area(aid)  # nothing typed is lost, even when the backend is down
            st.stop()
        return
    st.session_state.pop(unsent_key, None)
    st.rerun()  # the new round on screen is the confirmation


def unsent_area(aid: int) -> None:
    unsent_key = f"unsent_{aid}"
    if not st.session_state.get(unsent_key):
        return
    st.text_area("Your unsent message", key=unsent_key)
    if st.button("Send again", key=f"resend_{aid}"):
        send(aid, st.session_state[unsent_key])


def chat_header(attempt, scenario, try_number: int, live: bool) -> None:
    aid = attempt["id"]
    if st.button("← The room", key=f"back_{aid}", type="tertiary"):
        open_screen(scenario=scenario["id"])
    head, rounds = st.columns([3, 1], vertical_alignment="bottom")
    with head:
        st.title(plain(scenario["title"]))
        difficulty = DIFFICULTY_LABELS[scenario["difficulty"]]
        st.caption(
            plain(f"Try {try_number} · with {scenario['counterpart']} · {difficulty}")
        )
    if live:
        r = on_round(attempt)
        rounds.markdown(f"**Round {r}**")
        if r < 8:
            rounds.caption("End whenever you're ready")
        else:
            left = attempt["max_rounds"] - attempt["rounds_used"]
            rounds.caption(plural(left, "1 round left", f"{left} rounds left"))


def on_the_table(attempt: api.Attempt, scenario: api.Scenario) -> None:
    aid = attempt["id"]
    latest = attempt["rounds"][-1]["counterpart_offer"] if attempt["rounds"] else []
    items = {item["id"]: item for item in scenario["items"]}
    with st.container(border=True, key="on-the-table"):
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.container(key="label-table", width="content"):
                st.markdown("On the table")
            if not latest:
                st.markdown("Nothing on the table yet.")
            for offer in latest:
                item = items.get(offer["item_id"])
                if item is not None:
                    value = fmt_value(offer["value"], unit_of(item))
                    st.badge(plain(f"{item['name']} {value}"), color="violet")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.caption("Done talking?")
            if st.button("Walk away", key=f"walk_{aid}"):
                close_try(aid, "NO_DEAL", "You walked away.")
            # Nothing to accept before their first offer.
            if latest and st.button(
                "Accept this offer", key=f"accept_{aid}", type="primary"
            ):
                close_try(aid, "DEAL", "You accepted the offer.")


def queue_message(key: str, messages) -> None:
    """A pill was chosen: queue its message and clear the pill, so a rerun with
    the same round count can never send it twice."""
    choice = st.session_state.get(key)
    if choice is not None:
        st.session_state["queued_message"] = messages[choice]
        st.session_state[key] = None


def chat_screen(attempt, scenario, arguments, try_number: int) -> None:
    aid = attempt["id"]
    chat_header(attempt, scenario, try_number, live=True)
    track_card(attempt, scenario)
    conversation(attempt, scenario, try_number)
    on_the_table(attempt, scenario)

    if attempt["rounds_used"] >= attempt["max_rounds"]:
        st.info(TEN_ROUNDS)
        unsent_area(aid)
        return

    # st.chat_input is pinned to the bottom of the page, wherever it is called.
    placeholder = f"Your reply to {scenario['counterpart']}…"
    typed = st.chat_input(placeholder, key=f"reply_{aid}")
    used = attempt["rounds_used"]
    if arguments:
        texts = [a["text"] for a in arguments]  # the backend's order: LEAD first
        key = f"argument_pick_{aid}_{used}"
        st.pills(
            "Your arguments:",
            list(range(len(texts))),
            format_func=lambda n: plain(texts[n]),
            key=key,
            on_change=queue_message,
            args=(key, texts),
        )
    key = f"tactic_{aid}_{used}"
    st.pills(
        "Not sure what to say? Try one:",
        list(TACTICS),
        key=key,
        on_change=queue_message,
        args=(key, TACTICS),
    )
    message = st.session_state.pop("queued_message", None) or typed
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
    parts = [f"{above} of {len(rows)} items closed above your floor."]
    if counts["REACHED_TARGET"]:
        parts.append(f"You reached your target on {counts['REACHED_TARGET']}.")
    if counts["MAXED_OUT"]:
        parts.append(f"You got all they could give on {counts['MAXED_OUT']}.")
    if counts["LEFT_ON_TABLE"]:
        parts.append(f"They had room left on {counts['LEFT_ON_TABLE']}.")
    return " ".join(parts)


def further(a: float, b: float, direction: str) -> float:
    """Whichever of two values lies further toward the user's side."""
    return max(a, b) if direction == "MORE" else min(a, b)


def revealed_card(rows, parent_rows, parent_number) -> None:
    """parent_rows is given only for a fork whose parent is closed."""
    parent = {r["item_id"]: r["agreed"] for r in parent_rows or []}
    with st.container(border=True, key="revealed"):
        with st.container(key="label-revealed"):
            st.markdown("Revealed: where their line was")
        for row in rows:
            unit = unit_of(row)
            start, target = row["start_value"], row["target_value"]
            limit, agreed = row["hidden_limit"], row["agreed"]
            hollow = parent.get(row["item_id"])  # the parent try's value
            aria = (
                f"Now {fmt_value(start, unit)}, your floor "
                f"{fmt_value(row['walk_away_value'], unit)}, target "
                f"{fmt_value(target, unit)}, their line {fmt_value(limit, unit)}"
            )
            if agreed is not None:
                aria += f", you closed at {fmt_value(agreed, unit)}"
            if hollow is not None:
                aria += f", Try {parent_number} at {fmt_value(hollow, unit)}"
            st.markdown(f"**{plain(row['name'])}**")
            st.html(
                bar_html(
                    aria=aria,
                    start=start,
                    end=further(target, limit, row["direction"]),
                    unit=unit,
                    floor=row["walk_away_value"],
                    room=(agreed if agreed is not None else start, limit),
                    line=limit,
                    current=agreed,
                    parent=None if hollow is None else (hollow, f"Try {parent_number}"),
                    target=target,
                )
            )
        reachable = sum(1 for r in rows if r["target_was_reachable"])
        st.markdown(
            f"Their line was at or past your target on {reachable} of "
            f"{len(rows)} items."
        )


def outcome_table(rows: list[api.OutcomeRow]) -> None:
    widths = [2.2, 1.2, 1.2, 1.2, 2.4]
    with st.container(border=True, key="box-table"):
        titles = ("Item", "You wanted", "You got", "Their line", "Result")
        for col, title in zip(st.columns(widths), titles, strict=True):
            col.caption(title)
        for row in rows:
            unit = unit_of(row)
            agreed = "—" if row["agreed"] is None else fmt_value(row["agreed"], unit)
            cols = st.columns(widths)
            cols[0].markdown(plain(row["name"]))
            cols[1].markdown(plain(fmt_value(row["target_value"], unit)))
            cols[2].markdown(f"**{plain(agreed)}**")
            cols[3].markdown(plain(fmt_value(row["hidden_limit"], unit)))
            words = verdict_words(row)
            if row["verdict"] in ("REACHED_TARGET", "MAXED_OUT"):
                words = f":green[{words}]"
            cols[4].markdown(words)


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
    if attempt["status"] == "ACTIVE":
        title = f"**Try {n}** · In progress · round {on_round(attempt)}"
    else:
        status = "Deal" if attempt["status"] == "DEAL" else "No deal"
        used = attempt["rounds_used"]
        rounds = plural(used, "1 round", f"{used} rounds")
        title = f"**Try {n} · {status} · {rounds}**"
    return title + (" · you're here" if here else "")


def try_card(attempt, numbers, by_id, outcomes, here: int | None) -> None:
    aid = attempt["id"]
    with st.container(border=True, key=f"try-{aid}"):
        head, button = st.columns([5, 1], vertical_alignment="center")
        with head:
            st.markdown(try_title(attempt, numbers[aid], aid == here))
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
        label = "Continue" if attempt["status"] == "ACTIVE" else "Open"
        if button.button(label, key=f"open_attempt_{aid}"):
            open_screen(attempt=aid)


def tries_tree(attempts: list[api.Attempt], here: int | None) -> None:
    numbers = try_numbers(attempts)
    by_id = {a["id"]: a for a in attempts}
    outcomes = {
        a["id"]: load("Loading the outcome…", api.get_outcome, a["id"])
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


def outcome_screen(attempt, scenario, siblings, try_number: int) -> None:
    aid = attempt["id"]
    rows = load("Loading the outcome…", api.get_outcome, aid)
    numbers = try_numbers(siblings)
    parent = {a["id"]: a for a in siblings}.get(attempt["parent_attempt_id"])
    parent_rows = None
    if parent is not None and parent["status"] != "ACTIVE":
        parent_rows = load("Loading the outcome…", api.get_outcome, parent["id"])

    if st.button(
        "Back to the conversation",
        icon=":material/arrow_back:",
        key=f"back_chat_{aid}",
        type="tertiary",
    ):
        open_screen(attempt=aid, view="chat")
    used = attempt["rounds_used"]
    rounds = plural(used, "1 round", f"{used} rounds")
    status = "Deal" if attempt["status"] == "DEAL" else "No deal"
    with st.container(key="label-outcome"):
        st.markdown(f"Try {try_number} · {status} after {rounds}")
    first = rows[0] if rows else None
    if attempt["status"] == "DEAL" and first and first["agreed"] is not None:
        st.title(plain(f"You closed at {fmt_value(first['agreed'], unit_of(first))}."))
    else:
        st.title("No deal this time.")
    st.markdown(outcome_sentence(rows, attempt["status"]))

    parent_number = numbers.get(parent["id"]) if parent else None
    revealed_card(rows, parent_rows, parent_number)
    outcome_table(rows)

    again_col, branch_col, _ = st.columns([1, 1.2, 3])
    if again_col.button(
        "Practise again", key=f"again_{aid}", type="primary", width="stretch"
    ):
        start_try(scenario["id"])
    if attempt["rounds"] and branch_col.button(
        "Try a different answer", key=f"branch_pick_{aid}", width="stretch"
    ):
        st.session_state[f"fork_pick_open_{aid}"] = True
    if attempt["rounds"] and st.session_state.get(f"fork_pick_open_{aid}"):
        fork_pick_dialog(attempt, try_number)

    st.divider()
    tries_tree(siblings, here=aid)
    if st.button(
        "Delete this try",
        icon=":material/delete:",
        key=f"delete_attempt_{aid}",
        type="tertiary",
    ) and delete(api.delete_attempt, aid):
        open_screen(f"Deleted Try {try_number}.", scenario=scenario["id"])


def read_only_chat(attempt, scenario, try_number: int) -> None:
    chat_header(attempt, scenario, try_number, live=False)
    if st.button("See the outcome", key=f"to_outcome_{attempt['id']}", type="primary"):
        open_screen(attempt=attempt["id"])
    track_card(attempt, scenario)
    conversation(attempt, scenario, try_number)


def attempt_screen(aid: int, view: str | None) -> None:
    spinner = "Loading the conversation…"
    attempt = load(spinner, api.get_attempt, aid)
    sid = attempt["scenario_id"]
    scenario = load(spinner, api.get_scenario, sid)
    siblings = load(spinner, api.list_attempts, sid)
    numbers = try_numbers(siblings)
    try_number = numbers.get(aid, len(numbers) + 1)
    if attempt["status"] == "ACTIVE":
        arguments = load(spinner, api.list_arguments, sid)
        chat_screen(attempt, scenario, arguments, try_number)
    elif view == "chat":
        read_only_chat(attempt, scenario, try_number)
    else:
        outcome_screen(attempt, scenario, siblings, try_number)


def tries_screen(sid: int) -> None:
    scenario = load("Loading the room…", api.get_scenario, sid)
    attempts = load("Loading the room…", api.list_attempts, sid)
    if st.button("← The room", key=f"back_room_{sid}", type="tertiary"):
        open_screen(scenario=sid)
    st.title(plain(scenario["title"]))
    tries_tree(attempts, here=None)


# --- the page ---

st.set_page_config(page_title="socratic-mind", layout="wide")
st.html(CSS)  # a static string, never user text
TZ = st.context.timezone  # the viewer's time zone; None means UTC


def user_avatar(profile: api.Profile):
    """The profile's picture: a preset, the uploaded image, or the initial."""
    if profile["avatar"] in api.AVATAR_PRESETS:
        return api.preset_url(profile["avatar"])
    if profile["avatar"] == "upload":
        try:
            image = api.get_avatar_image()
        except api.BackendError:
            image = None
        if image:
            return image
    return api.default_avatar(profile["display_name"])


def query_id(name: str) -> int | None:
    value = st.query_params.get(name)
    return int(value) if value and value.isdigit() else None


scenario_id = query_id("scenario")
attempt_id = query_id("attempt")
view = st.query_params.get("view")
is_new = st.query_params.get("new") == "1"

try:
    with st.spinner("Loading your negotiations…"):
        api.health()
except api.BackendError as error:
    backend_down(error)

all_scenarios = load("Loading your negotiations…", api.list_scenarios)
all_summaries = {
    s["id"]: load("Loading your negotiations…", api.get_summary, s["id"])
    for s in all_scenarios
}
if is_new:
    screen = "new"
elif attempt_id is not None:
    screen = "attempt"
elif scenario_id is not None:
    screen = "room"
else:
    screen = "overview"
profile = load("Loading your negotiations…", api.get_profile)
USER_AVATAR = user_avatar(profile)
sidebar(all_scenarios, all_summaries, screen, scenario_id, profile)

if notice := st.session_state.pop("notice", None):
    st.success(plain(notice))

if attempt_id is not None:
    attempt_screen(attempt_id, view)
elif scenario_id is not None and view == "tries":
    tries_screen(scenario_id)
elif scenario_id is not None:
    room_screen(scenario_id)
elif is_new:
    setup_screen()
else:
    overview(all_scenarios, all_summaries)
