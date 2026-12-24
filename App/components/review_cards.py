"""Cards that show real example reviews behind the numbers."""
import html

import pandas as pd
import streamlit as st


def review_cards(frame: pd.DataFrame, sentiment: str, limit: int = 3) -> None:
    """Show the most confident reviews for one sentiment."""
    rows = frame[frame["label"] == sentiment].nlargest(limit, "score")
    if rows.empty:
        st.caption(f"No {sentiment} reviews.")
        return

    cards = ""
    for _, row in rows.iterrows():
        text = row["text"] if len(row["text"]) <= 300 else row["text"][:300].rstrip() + "…"
        details = [f"{sentiment.title()} {row['score']:.2f}"]
        if "product" in row:
            details.append(row["product"])
        if "date" in row and pd.notna(row["date"]):
            details.append(f"{row['date']:%d %b %Y}")
        # html.escape: review text comes from users, so never treat it as HTML
        cards += (
            f'<div class="review-card {sentiment}"><div>{html.escape(text)}</div>'
            f'<div class="review-meta">{html.escape(", ".join(details))}</div></div>'
        )
    st.html(cards)
