"""Everything computed from predictions. No model calls happen here."""
import re

import numpy as np
import pandas as pd
import streamlit as st
from sklearn.feature_extraction.text import CountVectorizer


# ---------- 3-class / polar switching ----------

def labels_for(polar: bool) -> list[str]:
    """Labels in display order for the active mode."""
    return ["positive", "negative"] if polar else ["positive", "neutral", "negative"]


def apply_mode(frame: pd.DataFrame, polar: bool) -> pd.DataFrame:
    """Return a copy with 'label' and 'score' for the active mode.

    3-class keeps the model's argmax. Polar compares p_positive with p_negative;
    its score is the winner's share of those two, so it is always 0.5 to 1.
    """
    out = frame.copy()
    if polar:
        positive = out["p_positive"] >= out["p_negative"]
        out["label"] = positive.map({True: "positive", False: "negative"})
        pair = out[["p_positive", "p_negative"]]
        out["score"] = pair.max(axis=1) / pair.sum(axis=1)
    return out


def summarise(frame: pd.DataFrame, labels: list[str]) -> list[tuple[str, int, int]]:
    """(label, count, whole percent) per label. The percentages add up to 100."""
    counts = [int((frame["label"] == label).sum()) for label in labels]
    total = sum(counts) or 1
    exact = [count * 100 / total for count in counts]
    percents = [int(value) for value in exact]
    by_remainder = sorted(range(len(exact)), key=lambda i: percents[i] - exact[i])
    for i in by_remainder[: 100 - sum(percents) if sum(counts) else 0]:
        percents[i] += 1
    return list(zip(labels, counts, percents))


# ---------- Praise and complaint phrases ----------

# Filler words a phrase may contain ("value for money") but not start or end with.
# "not", "no" and "never" are left out on purpose: "not working" must survive.
STOPWORDS = frozenset("""
a an the and or but if so as at by for from in into of on onto off out over to up with about after
again all also am any are be been being because before between both can could did do does doing
down during each few he her here hers him his how i im ive me my mine we us our you your they
them their it its is was were has have had having she this that these those there then than what
which who whom why when where will would should shall may might must just now only own same some
such more most other another one get got really quite bit lot much many every still even yet ever
let via it's i'm i've i'd i'll that's there's they're we're you're he's she's what's we've they've
""".split())
WEAK_ENDINGS = STOPWORDS | {"not", "no", "never", "very", "too"}
NEGATIONS = frozenset("not no never nothing dont doesnt didnt wont cant isnt wasnt".split())
CLAUSE_BREAK = re.compile(r"[.!?;,:()\[\]\"\n\r]+|\s[-–—]\s|\b(?:but|however|although|though)\b")


def phrases_in(text: str) -> list[str]:
    """All useful 2 and 3 word phrases that stay inside one clause."""
    # Lowercasing happens only here; the model always sees the original text
    cleaned = re.sub(r"<[^>]+>", ". ", text.lower().replace("’", "'"))  # <br> ends a clause
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    found = []
    for clause in CLAUSE_BREAK.split(cleaned):
        words = re.findall(r"[^\W_]+(?:'[^\W_]+)?", clause)
        negated_at = next((n for n, w in enumerate(words)
                           if w in NEGATIONS or w.endswith("n't")), len(words))
        for size in (2, 3):
            for i in range(len(words) - size + 1):
                first, last = words[i], words[i + size - 1]
                if first in STOPWORDS or last in WEAK_ENDINGS or last.endswith("n't"):
                    continue
                # After a negation ("not inspired to go back"), don't count "go back"
                if i > negated_at:
                    continue
                found.append(" ".join(words[i:i + size]))
    return found


@st.cache_data(show_spinner=False, max_entries=20)
def top_phrases(texts: list[str], top_n: int = 15) -> pd.DataFrame:
    """Most common phrases, counted as the number of reviews that mention them."""
    empty = pd.DataFrame(columns=["phrase", "mentions"])
    if not texts:
        return empty
    # min_df=2: a phrase used by only one customer is not a "top" phrase
    vectorizer = CountVectorizer(analyzer=phrases_in, binary=True, min_df=2)
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:  # no phrase appears often enough
        return empty

    counts = np.asarray(matrix.sum(axis=0)).ravel()
    ranked = sorted(zip(vectorizer.get_feature_names_out(), counts),
                    key=lambda item: (-item[1], -item[0].count(" "), item[0]))

    # "battery life" is dropped if most of its mentions are "poor battery life"
    inside_longer = {}
    for phrase, count in ranked:
        words = phrase.split()
        if len(words) == 3:
            for part in (" ".join(words[:2]), " ".join(words[1:])):
                inside_longer[part] = max(inside_longer.get(part, 0), count)

    picked = []
    for phrase, count in ranked:
        if inside_longer.get(phrase, 0) >= 0.7 * count:
            continue
        padded = f" {phrase} "
        if any(padded in f" {p} " or f" {p} " in padded for p, _ in picked):
            continue
        picked.append((phrase, int(count)))
        if len(picked) == top_n:
            break
    return pd.DataFrame(picked, columns=["phrase", "mentions"])


# ---------- Trend and product tables ----------

def monthly_trend(frame: pd.DataFrame) -> pd.DataFrame:
    """One row per month: review count and percent positive."""
    dated = frame.dropna(subset=["date"])
    if dated.empty:
        return pd.DataFrame(columns=["month", "reviews", "positive_pct"])
    positive = dated["label"].eq("positive").groupby(dated["date"].dt.to_period("M"))
    table = positive.agg(["size", "sum"])

    # Show empty months as gaps (skipped if a stray date makes the range huge)
    every_month = pd.period_range(table.index.min(), table.index.max(), freq="M")
    if len(every_month) <= 240:
        table = table.reindex(every_month, fill_value=0)

    return pd.DataFrame({
        "month": table.index.to_timestamp(),
        "reviews": table["size"].to_numpy(),
        "positive_pct": (table["sum"] / table["size"].replace(0, np.nan) * 100).to_numpy(),
    })


def product_table(frame: pd.DataFrame, labels: list[str]) -> pd.DataFrame:
    """Review counts per product and label, busiest product first."""
    table = pd.crosstab(frame["product"], frame["label"]).reindex(columns=labels, fill_value=0)
    order = table.sum(axis=1).sort_values(ascending=False, kind="stable").index
    return table.loc[order]


# ---------- Export ----------

def _defuse(value):
    """Stop Excel from running review text that looks like a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def to_csv(source: pd.DataFrame, scored: pd.DataFrame) -> bytes:
    """Original columns plus predictions for the active mode."""
    out = source.copy()
    for column in out.columns:
        if out[column].dtype == object or pd.api.types.is_string_dtype(out[column]):
            out[column] = out[column].map(_defuse)
    out["predicted_sentiment"] = scored["label"]
    out["confidence"] = scored["score"].round(4)
    for column in ("p_positive", "p_neutral", "p_negative"):
        out[column] = scored[column].round(4)
    return out.to_csv(index=False).encode("utf-8-sig")  # -sig so Excel reads Unicode
