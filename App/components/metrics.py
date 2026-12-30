"""HTML building blocks: page header, summary cards and phrase bars."""
import html

import pandas as pd
import streamlit as st


def header(slot, count: int | None, status: str, unit: str = "reviews") -> None:
    """Title bar. 'slot' is an st.empty() so it can be filled after analysis.

    count is None with no file, the uploaded row count before analysis
    (unit="rows"), then the number of analysed reviews.
    """
    loaded = "No data loaded" if count is None else f"Data Loaded: {count:,} {unit}"
    slot.html(
        '<div class="app-header">'
        '<div><span class="app-title">📊 Customer Review Analytics</span>'
        '<span class="app-badge">v1.0 (MVP)</span></div>'
        f'<div class="app-status">{loaded} | Status: {status}</div></div>'
    )


def summary_cards(summary: list[tuple[str, int, int]]) -> None:
    """One card per label, then a single stacked bar labelled inside."""
    most_frequent = max(summary, key=lambda item: item[1])[0]
    cards = bar = ""
    for label, count, percent in summary:
        note = " (Most frequent)" if label == most_frequent else ""
        cards += (
            f'<div class="kpi {label}"><div class="kpi-label">{label.title()}</div>'
            f'<div class="kpi-value">{percent}%</div>'
            f'<div class="kpi-sub">{count:,} reviews{note}</div></div>'
        )
        if count:
            # Two texts per segment: CSS shows the longest one that fits.
            # The title gives a hover tooltip when the segment is too thin for any.
            bar += (
                f'<div class="segment {label}" style="flex-grow:{count}" '
                f'title="{percent}% {label.title()} ({count:,} reviews)">'
                f'<span class="long">{percent}% {label.title()}</span>'
                f'<span class="short">{percent}%</span></div>'
            )
    st.html(f'<div class="kpi-row">{cards}</div><div class="stack">{bar}</div>')


def phrase_bars(phrases: pd.DataFrame, sentiment: str, heading: str) -> None:
    """Scrollable horizontal bars for the columns 'phrase' and 'mentions'."""
    if phrases.empty:
        rows = '<div class="empty">No phrase appears in more than one review yet.</div>'
    else:
        largest = phrases["mentions"].max()
        rows = "".join(
            f'<div class="phrase-row"><span class="phrase" title="{name}">{name}</span>'
            f'<div><div class="phrase-fill" style="width:{count / largest:.0%}"></div></div>'
            f'<span class="phrase-count">{count:,} review{"s" if count != 1 else ""}</span></div>'
            for name, count in zip(phrases["phrase"].map(html.escape), phrases["mentions"])
        )
    st.html(f'<div class="{sentiment}"><div class="phrase-head">{heading}</div>'
            f'<div class="phrase-list">{rows}</div></div>')
