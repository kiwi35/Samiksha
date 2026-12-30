"""Samiksha: Customer Review Analytics.

Run from the repository root:    streamlit run App/app.py
"""
import pandas as pd
import streamlit as st

from components import metrics, sidebar, theme
from pages import dashboard
from services import data_loader, prediction


def analyze(controls: sidebar.Controls) -> None:
    """Run the model on the chosen rows and keep the results for every rerun."""
    source, frame, skipped = data_loader.prepare_reviews(
        controls.data, controls.text_col, controls.date_col,
        controls.product_col, controls.limit,
    )
    if frame.empty:
        st.error("That column has no review text. Choose another Review Text column.")
        return
    try:
        scores = prediction.predict_sentiment(frame["text"].tolist())
    except Exception as error:  # missing files, wrong config, out of memory...
        st.error(f"Could not run the model. {error}")
        return

    st.session_state["results"] = {
        "source": source,
        "frame": frame.join(pd.DataFrame(scores, index=frame.index)),
        "skipped": skipped,
        "signature": controls.signature,
    }


def main() -> None:
    st.set_page_config(page_title="Samiksha | Review Analytics", page_icon="📊", layout="wide")
    theme.inject_css()
    controls = sidebar.render()
    header = st.empty()

    # Results belong to one file: drop them if it is removed, unreadable or replaced
    old = st.session_state.get("results")
    if old and (controls.signature is None or old["signature"][0] != controls.signature[0]):
        del st.session_state["results"]
    rows = None if controls.data is None else len(controls.data)
    if controls.analyze:
        metrics.header(header, rows, "Analysing...", unit="rows")
        analyze(controls)

    results = st.session_state.get("results")
    if results is None:
        status = "Ready to analyze" if controls.data is not None else "Waiting for a file"
        metrics.header(header, rows, status, unit="rows")
    else:
        stale = results["signature"] != controls.signature
        status = "Settings changed, click Analyze Reviews" if stale else "Ready"
        metrics.header(header, len(results["frame"]), status)
        if results["skipped"]:
            st.caption(f"{results['skipped']:,} rows with empty review text were skipped.")

    # The dashboard is the only visible view. Streamlit's automatic page list for
    # the pages/ folder is switched off in .streamlit/config.toml. Do not add
    # st.navigation here: with a pages/ folder it resets the first upload.
    dashboard.render()


main()
