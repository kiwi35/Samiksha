"""The single scrollable dashboard. Reads session_state; never calls the model."""
import html
import itertools

import pandas as pd
import streamlit as st

from components import charts, metrics, theme
from components.review_cards import review_cards
from services import analysis

MAX_PRODUCTS = 50      # bars drawn in the product chart
MIN_FOR_WARNING = 5    # reviews needed before a product is called out


def render() -> None:
    results = st.session_state.get("results")
    if results is None:
        _empty_state()
        return

    polar = st.session_state.get("polar_mode", False)
    labels = analysis.labels_for(polar)
    frame = analysis.apply_mode(results["frame"], polar)  # instant, no model run
    number = itertools.count(1)  # section numbers stay in order if one is hidden

    _summary(frame, labels, polar, next(number))
    _phrases(frame, next(number))
    if "date" in frame:
        _trend(frame, next(number))
    if "product" in frame:
        _products(frame, labels, next(number))
    _download(results["source"], frame)


def _empty_state() -> None:
    with st.container(key="card_empty"):
        st.markdown("### Start with your reviews")
        st.markdown(
            "1. Upload a CSV or Excel file in the sidebar.\n"
            "2. Check which column holds the review text. Date and product are optional.\n"
            "3. Click **Analyze Reviews**."
        )


def _summary(frame: pd.DataFrame, labels: list[str], polar: bool, number: int) -> None:
    with st.container(key="card_summary"):
        st.markdown(f"### {number}. Overall Sentiment Summary")
        metrics.summary_cards(analysis.summarise(frame, labels))
        if polar:
            st.caption("Polar mode: neutral reviews are counted on the more likely side.")


def _phrases(frame: pd.DataFrame, number: int) -> None:
    with st.container(key="card_phrases"):
        st.markdown(f"### {number}. Praise vs. Complaints (Top Extracted Phrases)")
        columns = st.columns(2, gap="large")
        sides = (("positive", "Top Positive Phrases (Praise)"),
                 ("negative", "Top Negative Phrases (Complaints)"))
        for column, (label, heading) in zip(columns, sides):
            with column:
                texts = frame.loc[frame["label"] == label, "text"].tolist()
                metrics.phrase_bars(analysis.top_phrases(texts), label, heading)

        with st.expander("Read example reviews"):
            for column, (label, _) in zip(st.columns(2), sides):
                with column:
                    review_cards(frame, label)


def _trend(frame: pd.DataFrame, number: int) -> None:
    with st.container(key="card_trend"):
        st.markdown(f"### {number}. Monthly Activity & Trend")
        trend = analysis.monthly_trend(frame)
        if trend.empty:
            st.info("No readable dates in that column. Pick another Date column and analyze again.")
            return
        st.plotly_chart(charts.monthly_trend(trend, theme.palette()),
                        width="stretch", theme=None, config=charts.CONFIG)
        undated = int(frame["date"].isna().sum())
        if undated:
            st.caption(f"{undated:,} reviews without a readable date are left out of this chart.")


def _products(frame: pd.DataFrame, labels: list[str], number: int) -> None:
    with st.container(key="card_products"):
        st.markdown(f"### {number}. Product Breakdown")
        table = analysis.product_table(frame, labels)

        totals = table.sum(axis=1)
        enough = totals[totals >= MIN_FOR_WARNING]
        if len(enough) > 1:
            share = table.loc[enough.index, "negative"] / enough
            worst = share.idxmax()
            if share[worst] > 0:
                st.html(f'<div class="callout">Highest negative share: <b>{html.escape(str(worst))}</b> '
                        f'({share[worst]:.0%} of {totals[worst]:,} reviews)</div>')

        shown = table.head(MAX_PRODUCTS)
        figure = charts.product_breakdown(shown, theme.palette())
        # Many products: fixed-height box that scrolls
        box = st.container(height=420, border=False) if len(shown) > 10 else st.container()
        with box:
            st.plotly_chart(figure, width="stretch", theme=None, config=charts.CONFIG)
        if len(table) > MAX_PRODUCTS:
            st.caption(f"Showing the {MAX_PRODUCTS} most reviewed of {len(table):,} products. "
                       "The CSV contains every product.")


def _download(source: pd.DataFrame, frame: pd.DataFrame) -> None:
    _, right = st.columns([3, 1])
    right.download_button(
        "Download Results (.csv)", data=analysis.to_csv(source, frame),
        file_name="samiksha_results.csv", mime="text/csv",
        icon=":material/download:", width="stretch", on_click="ignore",
    )
