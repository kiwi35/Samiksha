"""Everything computed from predictions. The model is never called here."""
import re
import statistics
import sys
from collections import Counter

import pandas as pd

MIN_WARN = 5  # reviews a product needs before it can be called out

# ---------- Phrases ----------
# Filler words a phrase may contain ("value for money") but not start or end with.
# "not", "no" and "never" are deliberately left out: "not working" must survive.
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
    cleaned = re.sub(r"<[^>]+>", ". ", text.lower().replace("’", "'"))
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
                if i > negated_at:  # "not inspired to go back" must not count "go back"
                    continue
                found.append(" ".join(words[i:i + size]))
    return found


def phrase_sets(texts) -> list[frozenset]:
    """Computed once per analysis, so every later count is instant."""
    return [frozenset(sys.intern(p) for p in phrases_in(text)) for text in texts]


def top_phrases(positions, sets, limit=10) -> list[dict]:
    """Most common phrases, counted as the number of reviews that mention them."""
    counts = Counter()
    for i in positions:
        counts.update(sets[i])
    ranked = sorted((item for item in counts.items() if item[1] >= 2),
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
        if any(padded in f" {p['phrase']} " or f" {p['phrase']} " in padded for p in picked):
            continue
        picked.append({"phrase": phrase, "count": count})
        if len(picked) == limit:
            break
    return picked


# ---------- Mode, search and summary ----------

def labels_for(polar: bool) -> list[str]:
    return ["positive", "negative"] if polar else ["positive", "neutral", "negative"]


def with_mode(frame: pd.DataFrame, polar: bool) -> pd.DataFrame:
    """'label' and 'score' for the active mode. No model run is needed."""
    out = frame.copy()
    if polar:
        positive = out["p_positive"] >= out["p_negative"]
        out["label"] = positive.map({True: "positive", False: "negative"})
        pair = out[["p_positive", "p_negative"]]
        out["score"] = pair.max(axis=1) / pair.sum(axis=1)
    return out


def term_pattern(query: str):
    """Match words that start with what was typed: 'deliver' finds 'delivery'."""
    words = query.split()
    if not words:
        return None
    return re.compile(r"(?<!\w)" + r"\W+".join(map(re.escape, words)) + r"\w*", re.IGNORECASE)


def phrase_pattern(phrase: str):
    words = [re.escape(word).replace("'", "['’]") for word in phrase.split()]
    return re.compile(r"(?<![\w'’])" + r"[^\w'’]+".join(words) + r"(?!\w)", re.IGNORECASE)


def view(frame: pd.DataFrame, polar: bool, query: str = "") -> pd.DataFrame:
    out = with_mode(frame, polar)
    pattern = term_pattern(query)
    if pattern:
        out = out[[bool(pattern.search(text)) for text in out["text"]]]
    return out


def summarise(frame: pd.DataFrame, labels: list[str]) -> list[dict]:
    """Count and whole percent per label. The percentages add up to 100."""
    counts = [int((frame["label"] == label).sum()) for label in labels]
    total = sum(counts)
    exact = [count * 100 / total if total else 0 for count in counts]
    percents = [int(value) for value in exact]
    by_remainder = sorted(range(len(exact)), key=lambda i: percents[i] - exact[i])
    for i in by_remainder[:100 - sum(percents) if total else 0]:
        percents[i] += 1
    return [{"label": l, "count": c, "percent": p} for l, c, p in zip(labels, counts, percents)]


def verdict(summary: list[dict]) -> dict:
    """The headline a shop owner reads first."""
    if not sum(item["count"] for item in summary):
        return {"title": "No reviews match", "text": "Try a different search word."}
    share = {item["label"]: item["percent"] for item in summary}
    good, bad = share["positive"], share["negative"]
    if good >= 70:
        title = "Customers are mostly happy"
    elif bad > 50:
        title = "Customers are mostly unhappy"
    elif good >= bad + 10:
        title = "More praise than complaints"
    elif bad >= good + 10:
        title = "More complaints than praise"
    else:
        title = "Opinion is split"
    tail = f", with {share['neutral']} neutral." if "neutral" in share else "."
    return {"title": title,
            "text": f"{good} of every 100 reviews are positive and {bad} are negative{tail}"}


# ---------- Trend and anomaly ----------

def monthly(frame: pd.DataFrame):
    """(one dict per month, number of undated reviews)."""
    dated = frame.dropna(subset=["date"])
    undated = len(frame) - len(dated)
    if dated.empty:
        return [], undated
    table = pd.crosstab(dated["date"].dt.to_period("M"), dated["label"]).reindex(
        columns=["positive", "neutral", "negative"], fill_value=0)
    every = pd.period_range(table.index.min(), table.index.max(), freq="M")
    if len(every) <= 240:
        table = table.reindex(every, fill_value=0)

    totals = table.sum(axis=1)
    # A month with very few reviews swings between 0% and 100%, so mark it "thin"
    floor = max(5, int(statistics.median(totals[totals > 0]) * 0.25))
    if (totals >= floor).sum() < 2:
        floor = 1
    months = []
    for period, row in table.iterrows():
        total = int(row.sum())
        months.append({
            "month": str(period), "label": period.strftime("%b %Y"), "reviews": total,
            "negative": int(row["negative"]), "thin": total < floor,
            "positive_pct": round(100 * row["positive"] / total, 1) if total else None,
        })
    return months, undated


def anomaly(months: list[dict]):
    """The sharpest fall in positive share, else the month with most complaints."""
    solid = [m for m in months if m["reviews"] and not m["thin"]]
    if len(solid) >= 2:
        before, after = max(zip(solid, solid[1:]),
                            key=lambda pair: pair[0]["positive_pct"] - pair[1]["positive_pct"])
        if before["positive_pct"] - after["positive_pct"] >= 10:
            return {"month": after["month"], "headline": f"{after['label']} saw the sharpest dip",
                    "detail": f"Positive fell from {before['positive_pct']:.0f}% in "
                              f"{before['label']} to {after['positive_pct']:.0f}%"}
    worst = max(months, key=lambda m: m["negative"], default=None)
    if worst and worst["negative"]:
        return {"month": worst["month"], "headline": f"{worst['label']} had the most complaints",
                "detail": f"{worst['negative']:,} negative reviews"}
    return None


# ---------- Products and review lists ----------

def products(frame: pd.DataFrame, labels: list[str]) -> dict:
    table = pd.crosstab(frame["product"], frame["label"]).reindex(columns=labels, fill_value=0)
    table["total"] = table.sum(axis=1)
    table = table.sort_values("total", ascending=False, kind="stable")
    items = [{"name": str(name), "total": int(row["total"]),
              "counts": {label: int(row[label]) for label in labels}}
             for name, row in table.head(300).iterrows()]
    worst = None
    enough = table[table["total"] >= MIN_WARN]
    if len(enough) > 1:
        share = enough["negative"] / enough["total"]
        if share.max() > 0:
            name = share.idxmax()
            worst = {"name": str(name), "percent": round(100 * share[name]),
                     "total": int(enough.loc[name, "total"])}
    return {"items": items, "count": len(table), "worst": worst}


def _highlight(text: str, pattern, width=420) -> list:
    """Split into [piece, is_match] pairs, trimmed around the first match."""
    first = pattern.search(text) if pattern else None
    if len(text) > width:
        start = max(0, (first.start() if first else 0) - width // 3)
        text = ("…" if start else "") + text[start:start + width].strip() + (
            "…" if start + width < len(text) else "")
    parts, last = [], 0
    for match in pattern.finditer(text) if pattern else []:
        parts += [[text[last:match.start()], False], [match.group(), True]]
        last = match.end()
    return parts + [[text[last:], False]]


def review_list(frame: pd.DataFrame, pattern=None, offset=0, limit=5) -> dict:
    """Most confident first, taking sentiments in turn, without repeating identical texts."""
    rows = frame.sort_values("score", ascending=False, kind="stable").drop_duplicates("text")
    turn = rows.groupby("label").cumcount()  # 0 = best of its sentiment, then 1, 2...
    rows = rows.assign(turn=turn).sort_values(["turn", "label"], kind="stable")
    items = []
    for _, row in rows.iloc[offset:offset + limit].iterrows():
        date = row.get("date")
        items.append({
            "label": row["label"], "score": round(float(row["score"]), 3),
            "product": row.get("product"),
            "date": f"{date:%d %b %Y}" if pd.notna(date) else None,
            "parts": _highlight(row["text"], pattern),
        })
    return {"total": len(rows), "items": items}


# ---------- What each screen needs ----------

def dashboard(analysis, polar: bool, query: str = "") -> dict:
    labels = labels_for(polar)
    frame = view(analysis.frame, polar, query)
    summary = summarise(frame, labels)
    data = {
        "version": analysis.version, "file": analysis.file_name, "polar": polar, "query": query,
        "total": len(frame), "total_all": len(analysis.frame), "skipped": analysis.skipped,
        "summary": summary, "verdict": verdict(summary), "trend": None, "products": None,
        "praise": top_phrases(frame.index[frame["label"] == "positive"], analysis.phrases),
        "complaints": top_phrases(frame.index[frame["label"] == "negative"], analysis.phrases),
    }
    if "date" in frame:
        months, undated = monthly(frame)
        data["trend"] = {"months": months, "undated": undated, "anomaly": anomaly(months)}
    if "product" in frame:
        data["products"] = products(frame, labels)
    if query:
        data["matches"] = review_list(frame, term_pattern(query), limit=4)
    return data


def compare(analysis, names: list[str], polar: bool, query: str = "") -> list[dict]:
    labels = labels_for(polar)
    frame = view(analysis.frame, polar, query)
    sides = []
    for name in names:
        part = frame[frame["product"] == name]
        sides.append({
            "name": name, "total": len(part), "summary": summarise(part, labels),
            "praise": top_phrases(part.index[part["label"] == "positive"], analysis.phrases, 3),
            "complaints": top_phrases(part.index[part["label"] == "negative"], analysis.phrases, 3),
        })
    return sides


def _defuse(value):
    """Stop Excel from running review text that looks like a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def export_csv(analysis, polar: bool, query: str = "") -> bytes:
    """Original columns plus predictions, for the rows in the current view."""
    scored = view(analysis.frame, polar, query)
    out = analysis.source.loc[scored.index].copy()
    for column in out.columns:
        if out[column].dtype == object or pd.api.types.is_string_dtype(out[column]):
            out[column] = out[column].map(_defuse)
    out["predicted_sentiment"] = scored["label"]
    out["confidence"] = scored["score"].round(4)
    for column in ("p_positive", "p_neutral", "p_negative"):
        out[column] = scored[column].round(4)
    return out.to_csv(index=False).encode("utf-8-sig")  # -sig so Excel reads Unicode
