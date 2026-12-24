"""Secondary view (not linked; call render() from app.py to show it): browse analysed reviews by sentiment."""
import streamlit as st

from components.review_cards import review_cards
from services import analysis


def render() -> None:
    st.markdown("## Review Analysis")
    results = st.session_state.get("results")
    if results is None:
        st.info("Analyze a file on the dashboard first.")
        return
    polar = st.session_state.get("polar_mode", False)
    sentiment = st.radio("Show", analysis.labels_for(polar), format_func=str.title, horizontal=True)
    count = st.slider("Number of reviews", 5, 50, 10)
    review_cards(analysis.apply_mode(results["frame"], polar), sentiment, count)
