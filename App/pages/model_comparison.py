"""Secondary view (not linked; call render() from app.py to show it): saved benchmark results, read only."""
import pandas as pd
import streamlit as st

from services.prediction import REPO_ROOT

METRICS_FILE = REPO_ROOT / "Reports" / "finetuning" / "final_model_metrics.csv"


def render() -> None:
    st.markdown("## Model Comparison")
    if not METRICS_FILE.is_file():
        st.info("Benchmark file not found: Reports/finetuning/final_model_metrics.csv")
        return
    table = pd.read_csv(METRICS_FILE).pivot(index="slice", columns="model", values="macro_f1")
    st.caption("Macro-F1 per benchmark slice, base vs fine-tuned. UCI slices are scored "
               "on positive and negative only.")
    st.dataframe(table.round(4), width="stretch")
