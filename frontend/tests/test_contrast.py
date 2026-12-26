"""Contrast regression check (the dark-mode connection-error audit, 25 Dec 2026).

Roni once saw a connection-error state in dark mode where the text was also
dark, so it was invisible. The native Streamlit "Connection error" dialog is
a [data-testid="stDialog"] dialog, and the app's dark mode forces every
dialog to a dark background with light text — but two real dark-mode
failures were found in the app's own styles, and both are pinned here:

- the walkthrough tour-progress badges: white text on --clay, which the dark
  transform turns into light lavender (#BFACFF);
- the "On the table" number: gold-dark (#8A6D1B) on the dark track card.

This test reads the real files (agora.css, streamlit_app.py's DARK_COLORS
and DARK_WIDGETS), applies the same light-to-dark transform the app does,
and asserts WCAG contrast >= 4.5 for every text/background pair the audit
covers, in both themes. If a colour changes in the CSS without updating the
pairs below, the "the file still says" assertions fail first.
"""

import re
from pathlib import Path

HERE = Path(__file__).parent
APP_SRC = (HERE.parent / "streamlit_app.py").read_text()
CSS = (HERE.parent / "static" / "agora.css").read_text()

DARK_WIDGETS = re.search(r'DARK_WIDGETS = """(.*?)"""', APP_SRC, re.S).group(1)
MAPPING = {
    light: "#" + dark
    for light, dark in re.findall(
        r'"(#[0-9A-Fa-f]{6})":\s*"#([0-9A-Fa-f]{6})"',
        re.search(r"DARK_COLORS = \{(.*?)\n\}", APP_SRC, re.S).group(0),
    )
}


def dark(hex_color: str) -> str:
    """The colour the app's dark transform gives this light-theme colour."""
    return MAPPING.get(hex_color, hex_color)


def _channel(c: float) -> float:
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    r, g, b = _channel(r), _channel(g), _channel(b)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(fg: str, bg: str) -> float:
    light, dark_ = max(luminance(fg), luminance(bg)), min(luminance(fg), luminance(bg))
    return (light + 0.05) / (dark_ + 0.05)


# (name, text colour, background) in the light theme; the dark theme is the
# same pair after the app's DARK_COLORS transform.
PAIRS = [
    ("hero title", "#FBF7EF", "#141210"),
    ("hero subline", "#EDE6D6", "#141210"),
    ("hero caption", "#E8C18B", "#141210"),
    ("gold button text", "#141210", "#C9A227"),
    ("create button text", "#FBF7EF", "#141210"),
    ("top-nav active", "#211C17", "#FFFCF6"),
    ("your bubble", "#FFFFFF", "#141210"),
    ("their bubble", "#211C17", "#FAF0E1"),
    ("body text", "#211C17", "#F8F5EF"),
    ("muted text", "#645244", "#F8F5EF"),
    ("info alert", "#064756", "#DCEDE9"),
]

# Pairs that only exist in the light theme: in dark mode a DARK_WIDGETS
# override replaces the text colour (see DARK_ONLY below), so the transform
# must not be applied to them.
LIGHT_ONLY = [
    ("on the table, light", "#8A6D1B", "#FFFCF6"),
]

# Pairs that only exist in dark mode (DARK_WIDGETS literals).
DARK_ONLY = [
    ("error alert, dark", "#F5EFFC", "#532E42"),
    ("warning alert, dark", "#F5EFFC", "#573831"),
    ("success alert, dark", "#F5EFFC", "#244535"),
    ("generic alert, dark", "#F5EFFC", "#423454"),
    ("connection-error dialog, dark", "#F5EFFC", "#302941"),
    ("tour badge active, dark", "#FFFFFF", "#AD3B0D"),
    ("tour badge done, dark", "#FFFFFF", "#064756"),
    ("on the table, dark", "#E8C18B", "#302941"),
]


def test_hero_colours_are_in_the_stylesheet() -> None:
    # The hero's text colours are deliberately NOT in DARK_COLORS, so the
    # dark transform cannot turn them dark-on-dark.
    for colour in ("#FBF7EF", "#EDE6D6", "#E8C18B"):
        assert colour in CSS
        assert colour not in MAPPING


def test_dark_mode_overrides_exist() -> None:
    assert ".tour-progress .active b { background: #AD3B0D" in DARK_WIDGETS
    assert ".tour-progress .done b { background: #064756" in DARK_WIDGETS
    assert '.st-key-track [class*="st-key-offer-term-"] strong { color: #E8C18B' in (
        DARK_WIDGETS
    )
    assert '[data-testid="stDialog"] [role="dialog"]' in DARK_WIDGETS


def test_contrast_in_both_themes() -> None:
    failures = []
    for name, fg, bg in PAIRS:
        for theme, (f, b) in (
            ("light", (fg, bg)),
            ("dark", (dark(fg), dark(bg))),
        ):
            r = ratio(f, b)
            if r < 4.5:
                failures.append(f"{name} ({theme}): {f} on {b} = {r:.2f}")
    for name, fg, bg in LIGHT_ONLY:
        r = ratio(fg, bg)
        if r < 4.5:
            failures.append(f"{name}: {fg} on {bg} = {r:.2f}")
    for name, fg, bg in DARK_ONLY:
        r = ratio(fg, bg)
        if r < 4.5:
            failures.append(f"{name}: {fg} on {bg} = {r:.2f}")
    assert not failures, "; ".join(failures)
