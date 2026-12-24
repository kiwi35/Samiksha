"""Light and dark palettes, shared by the CSS and the Plotly charts."""
from pathlib import Path

import streamlit as st

CSS_FILE = Path(__file__).resolve().parents[1] / "styles" / "custom.css"

# Change a colour here and both the page and the charts follow
LIGHT = {
    "scheme": "light", "bg": "#f4f5f7", "surface": "#ffffff", "panel": "#f8f9fb",
    "border": "#e1e4ea", "text": "#141b2d", "muted": "#667085", "accent": "#2f6fed",
    "positive": "#1f9d55", "neutral": "#d5d9e0", "negative": "#e5484d",
    "neutral-text": "#4b5565", "positive-soft": "#edf8f1", "negative-soft": "#fdf0f0",
    "volume": "#b7d4fc", "grid": "#e8eaee",
}
DARK = {
    "scheme": "dark", "bg": "#12151b", "surface": "#1b2028", "panel": "#171b23",
    "border": "#323a48", "text": "#e8ebf1", "muted": "#9ca6b7", "accent": "#5b8ff5",
    "positive": "#3cc47c", "neutral": "#545e70", "negative": "#f26b6f",
    "neutral-text": "#bcc5d3", "positive-soft": "#173327", "negative-soft": "#3a2126",
    "volume": "#35527f", "grid": "#2b313d",
}


def is_dark() -> bool:
    return st.session_state.get("dark_mode", False)


def palette() -> dict[str, str]:
    return DARK if is_dark() else LIGHT


def inject_css() -> None:
    """Send the active palette as CSS variables, followed by custom.css."""
    variables = "".join(f"--{name}: {value};" for name, value in palette().items())
    st.html(f"<style>:root {{{variables}}}\n{CSS_FILE.read_text(encoding='utf-8')}</style>")
