"""Reading uploads, guessing columns, parsing dates and preparing rows."""
import io
import re

import pandas as pd

from config import MAX_UPLOAD_MB

WRITTEN_DATE = (r"(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9},?\s+\d{4}"
                r"|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})")


def read_file(content: bytes, name: str) -> pd.DataFrame:
    """Load CSV or XLSX bytes. Raises ValueError with a readable message."""
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"The file is larger than {MAX_UPLOAD_MB} MB. Split it and upload one part.")
    if not name.lower().endswith((".csv", ".xlsx")):
        raise ValueError("Upload a .csv or .xlsx file.")
    try:
        if name.lower().endswith(".xlsx"):
            df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        else:
            try:
                df = pd.read_csv(io.BytesIO(content), encoding="utf-8-sig")
            except UnicodeDecodeError:  # CSVs saved by older Excel
                df = pd.read_csv(io.BytesIO(content), encoding="cp1252", encoding_errors="replace")
    except Exception as error:
        raise ValueError(f"Could not read this file: {error}") from error

    df = df.dropna(axis=1, how="all").dropna(axis=0, how="all")
    df.columns = [str(column).strip() for column in df.columns]
    df = df.loc[:, ~df.columns.duplicated()].reset_index(drop=True)
    if df.empty:
        raise ValueError("The file has no data rows.")
    return df


def _find(columns, keywords):
    """First column whose name contains a keyword, checked in keyword order."""
    for keyword in keywords:
        for column in columns:
            if keyword in column.lower().replace(" ", "_"):
                return column
    return None


def guess_columns(df: pd.DataFrame) -> dict:
    """Best guesses for the three columns. The user can change them."""
    words = ("review", "text", "comment", "feedback", "body", "content")
    named = [c for c in df.columns if any(word in c.lower() for word in words)]
    sample = df.head(200)

    def average_length(column):
        values = sample[column].dropna()
        return values.astype(str).str.len().mean() if len(values) else 0

    text = max(named or list(df.columns), key=average_length)
    others = [c for c in df.columns if c != text]
    return {
        "text": text,
        "date": _find(others, ("date", "timestamp", "created", "reviewtime")),
        "product": _find(others, ("product_name", "product_title", "product", "item", "sku", "asin")),
    }


def parse_dates(values: pd.Series) -> pd.Series:
    """Parse mixed date formats. Unreadable values become NaT."""
    if pd.api.types.is_datetime64_any_dtype(values):
        return values.dt.tz_localize(None) if values.dt.tz is not None else values
    if pd.api.types.is_numeric_dtype(values) and values.median() > 1e8:
        unit = "ms" if values.median() > 1e11 else "s"  # Unix time
        return pd.to_datetime(values, unit=unit, errors="coerce")

    text = values.astype("string").str.strip()
    # Drop time-zone suffixes so a review stays on the date the customer saw
    text = text.str.replace(r"(\d\d:\d\d(?::\d\d(?:\.\d+)?)?)\s*(?:Z|[+-]\d\d:?\d\d)$", r"\1", regex=True)
    text = text.str.replace(r"\.0$", "", regex=True)
    text = text.mask(text.str.fullmatch(r"\d{1,5}", na=False))  # "5" is a rating, not a date
    result = pd.Series(pd.NaT, index=values.index, dtype="datetime64[us]")

    def convert(source, mask, dayfirst):
        if mask.any():
            parsed = pd.to_datetime(source[mask], format="mixed", dayfirst=dayfirst,
                                    errors="coerce", utc=True)
            result[mask] = parsed.dt.tz_localize(None).astype("datetime64[us]")

    year_first = text.str.match(r"\d{4}", na=False)
    convert(text, year_first, dayfirst=False)

    # 05/03/2026 is read as day/month unless the column proves month/day
    rest = ~year_first & text.notna()
    parts = text[rest].str.extract(r"^(\d{1,2})[-/.](\d{1,2})[-/.]").astype(float)
    month_first = bool((parts[1] > 12).any() and not (parts[0] > 12).any())
    convert(text, rest, dayfirst=not month_first)

    # "Reviewed in India on 12 March 2023": pull the date out of the sentence
    written = text.str.extract(WRITTEN_DATE, flags=re.IGNORECASE)[0]
    convert(written, result.isna() & written.notna(), dayfirst=True)
    return result


def prepare_reviews(df, text_col, date_col=None, product_col=None, limit=None):
    """Drop empty reviews, apply the row limit and standardise column names.

    Returns (original rows, clean frame, rows skipped). Both frames are indexed 0..n-1.
    """
    for column in (text_col, date_col, product_col):
        if column and column not in df.columns:
            raise ValueError(f"Column '{column}' is not in this file.")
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
    return source.reset_index(drop=True), frame.reset_index(drop=True), int((~keep).sum())
