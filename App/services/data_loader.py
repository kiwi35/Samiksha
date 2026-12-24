"""Reading uploaded files and turning them into a clean table of reviews."""
import io

import pandas as pd
import streamlit as st

MAX_UPLOAD_MB = 50
LIMITS = {
    "First 500 rows": 500,
    "First 1,000 rows": 1000,
    "First 5,000 rows": 5000,
    "Full dataset": None,
}
DEFAULT_LIMIT = "First 1,000 rows"


@st.cache_data(show_spinner="Reading file...", max_entries=2)
def read_file(content: bytes, name: str) -> pd.DataFrame:
    """Load CSV or XLSX bytes. Raises ValueError with a readable message."""
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"The file is larger than {MAX_UPLOAD_MB} MB. Split it and upload one part.")
    try:
        if name.lower().endswith(".xlsx"):
            df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        else:
            try:
                df = pd.read_csv(io.BytesIO(content), encoding="utf-8-sig")
            except UnicodeDecodeError:  # typical for CSVs saved by older Excel
                df = pd.read_csv(io.BytesIO(content), encoding="cp1252", encoding_errors="replace")
    except Exception as error:
        raise ValueError(f"Could not read this file: {error}") from error

    df = df.dropna(axis=1, how="all").dropna(axis=0, how="all")
    df.columns = [str(column).strip() for column in df.columns]
    df = df.loc[:, ~df.columns.duplicated()].reset_index(drop=True)
    if df.empty:
        raise ValueError("The file has no data rows.")
    return df


def guess_text_column(df: pd.DataFrame) -> str:
    """Prefer review-like names; among those pick the one with the longest text."""
    words = ("review", "text", "comment", "feedback", "body", "content")
    named = [c for c in df.columns if any(word in c.lower() for word in words)]
    sample = df.head(200)

    def average_length(column):
        values = sample[column].dropna()
        return values.astype(str).str.len().mean() if len(values) else 0

    return max(named or list(df.columns), key=average_length)


def guess_column(df: pd.DataFrame, keywords: tuple[str, ...]) -> str | None:
    """First column whose name contains a keyword, checked in keyword order."""
    for keyword in keywords:
        for column in df.columns:
            if keyword in column.lower().replace(" ", "_"):
                return column
    return None


def parse_dates(values: pd.Series) -> pd.Series:
    """Parse mixed date formats. Unreadable values become NaT."""
    if pd.api.types.is_datetime64_any_dtype(values):
        return values.dt.tz_localize(None) if values.dt.tz is not None else values

    if pd.api.types.is_numeric_dtype(values) and values.median() > 1e8:
        if values.median() > 1e11:                       # Unix time in milliseconds
            return pd.to_datetime(values, unit="ms", errors="coerce")
        return pd.to_datetime(values, unit="s", errors="coerce")

    text = values.astype("string").str.strip()
    # Drop time-zone suffixes so a review stays on the date the customer saw
    text = text.str.replace(r"(\d\d:\d\d(?::\d\d(?:\.\d+)?)?)\s*(?:Z|[+-]\d\d:?\d\d)$", r"\1", regex=True)
    # A bare rating or day count ("5") is not a date; "20260305.0" is 20260305
    text = text.str.replace(r"\.0$", "", regex=True)
    text = text.mask(text.str.fullmatch(r"\d{1,5}", na=False))
    result = pd.Series(pd.NaT, index=values.index, dtype="datetime64[us]")

    def convert(mask, dayfirst):
        if mask.any():
            parsed = pd.to_datetime(
                text[mask], format="mixed", dayfirst=dayfirst, errors="coerce", utc=True
            )
            result[mask] = parsed.dt.tz_localize(None).astype("datetime64[us]")

    # 2026-03-05 style: the year comes first, so there is no day/month doubt
    year_first = text.str.match(r"\d{4}", na=False)
    convert(year_first, dayfirst=False)

    # 05/03/2026 style: read as day/month unless the column proves month/day
    rest = ~year_first & text.notna()
    parts = text[rest].str.extract(r"^(\d{1,2})[-/.](\d{1,2})[-/.]").astype(float)
    month_first = bool((parts[1] > 12).any() and not (parts[0] > 12).any())
    convert(rest, dayfirst=not month_first)
    return result


def prepare_reviews(df, text_col, date_col=None, product_col=None, limit=None):
    """Drop empty reviews, apply the row limit and standardise column names.

    Returns (original rows kept, clean frame with text/date/product, rows skipped).
    Both tables share the same index.
    """
    text = df[text_col].fillna("").astype(str).str.strip()
    keep = text != ""
    source = df[keep]
    if limit:
        source = source.head(limit)

    frame = pd.DataFrame({"text": text.loc[source.index]})
    if date_col:
        frame["date"] = parse_dates(source[date_col])
    if product_col:
        names = source[product_col].fillna("Unknown").astype(str).str.strip()
        frame["product"] = names.replace("", "Unknown")
    return source, frame, int((~keep).sum())
