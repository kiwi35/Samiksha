"""Every sidebar control. render() returns what the user has chosen."""
from dataclasses import dataclass

import pandas as pd
import streamlit as st

from services import analysis, data_loader, prediction

COLUMN_LABELS = ("Review Text", "Date (Optional)", "Product (Optional)")


@dataclass
class Controls:
    data: pd.DataFrame | None = None  # the uploaded file
    text_col: str | None = None
    date_col: str | None = None
    product_col: str | None = None
    limit: int | None = None
    analyze: bool = False
    signature: tuple | None = None    # changes whenever the inputs change


def render() -> Controls:
    controls = Controls()
    with st.sidebar:
        _data_controls(controls)

        st.markdown("### 4. View")
        st.toggle("Polar mode (2-class)", key="polar_mode",
                  help="Positive or negative only. Neutral reviews go to the more likely side.")
        st.toggle("Dark mode", key="dark_mode")

        controls.analyze = st.button("Analyze Reviews", type="primary", width="stretch",
                                     disabled=controls.data is None)
        st.divider()
        _live_test()
    return controls


def _data_controls(controls: Controls) -> None:
    """Sections 1 to 3: upload, column mapping and row limit."""
    st.markdown("### 1. Upload File")
    uploaded = st.file_uploader("Browse CSV / XLSX", type=["csv", "xlsx"],
                                label_visibility="collapsed")
    if uploaded:
        try:
            controls.data = data_loader.read_file(uploaded.getvalue(), uploaded.name)
        except ValueError as error:
            st.error(str(error))

    st.markdown("### 2. Map Columns")
    df = controls.data
    if df is None:
        for label in COLUMN_LABELS:
            st.selectbox(label, ["Upload a file first"], disabled=True, key=f"empty_{label}")
    else:
        columns = list(df.columns)
        optional = ["None", *columns]

        def pick(label, options, guess):
            # The file id in the key resets the choice when a new file is uploaded
            index = options.index(guess) if guess in options else 0
            return st.selectbox(label, options, index=index, key=f"{label}_{uploaded.file_id}")

        controls.text_col = pick(COLUMN_LABELS[0], columns, data_loader.guess_text_column(df))
        date = pick(COLUMN_LABELS[1], optional,
                    data_loader.guess_column(df, ("date", "timestamp", "created", "reviewtime")))
        product = pick(COLUMN_LABELS[2], optional,
                       data_loader.guess_column(df, ("product_name", "product", "item", "sku", "asin")))
        controls.date_col = None if date == "None" else date
        controls.product_col = None if product == "None" else product

    st.markdown("### 3. Processing Limit")
    choice = st.selectbox(
        "Rows to analyse", list(data_loader.LIMITS),
        index=list(data_loader.LIMITS).index(data_loader.DEFAULT_LIMIT),
        label_visibility="collapsed",
    )
    controls.limit = data_loader.LIMITS[choice]

    if df is not None:
        controls.signature = (uploaded.file_id, controls.text_col, controls.date_col,
                              controls.product_col, controls.limit)


def _live_test() -> None:
    """Try the model on one typed review. Follows the Polar toggle instantly."""
    st.markdown("### Live Single Test")
    text = st.text_area("Review to test", label_visibility="collapsed",
                        placeholder="Great service, but shipping took a week.")

    if st.button("Check Sentiment"):
        if not text.strip():
            st.warning("Type a review first.")
        else:
            try:
                result = prediction.predict_sentiment([text.strip()])[0]
                st.session_state["live"] = (text, result)
            except Exception as error:  # show model problems instead of a traceback
                st.error(str(error))

    live = st.session_state.get("live")
    if live and live[0] == text:  # hide the old result once the text changes
        polar = st.session_state.get("polar_mode", False)
        row = analysis.apply_mode(pd.DataFrame([live[1]]), polar).iloc[0]
        shares = f"Positive {row['p_positive']:.2f}, "
        if not polar:
            shares += f"neutral {row['p_neutral']:.2f}, "
        shares += f"negative {row['p_negative']:.2f}"
        st.html(
            f'<div class="live-result {row["label"]}">Result: '
            f'<b>{row["label"].title()}</b> ({row["score"]:.2f})</div>'
            f'<div class="live-shares">Model probabilities: {shares}</div>'
        )
