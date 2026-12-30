"""Local sentiment inference with the fine-tuned RoBERTa model. CPU only.

The model is loaded once. Text is passed exactly as written (casing preserved).
Raw probabilities are cached by text, so the same review is never scored twice.
"""
import threading
import time
from collections import Counter

from config import BATCH_SIZE, CACHE_LIMIT, MAX_LENGTH, MODEL_DIRS

LABELS = ("negative", "neutral", "positive")
status = {"state": "idle", "message": ""}   # idle, loading, ready or error

_bundle = None
_load_lock = threading.Lock()
_model_lock = threading.Lock()              # one forward pass at a time
_cache: dict[str, tuple[float, float, float]] = {}


class Cancelled(Exception):
    """Raised when the user cancels a running analysis."""


def find_model_dir():
    for folder in MODEL_DIRS:
        if (folder / "config.json").is_file():
            if not any(folder.glob("*.safetensors")) and not any(folder.glob("*.bin")):
                raise FileNotFoundError(f"No model weights in {folder}. Copy model.safetensors into it.")
            return folder
    raise FileNotFoundError(f"No model found. Put the saved model files in {MODEL_DIRS[0]}")


def load_model():
    """Return (tokenizer, model, column order). Loads on the first call only."""
    global _bundle
    with _load_lock:
        if _bundle is None:
            status.update(state="loading", message="")
            try:
                from transformers import AutoModelForSequenceClassification, AutoTokenizer

                folder = find_model_dir()
                tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
                model = AutoModelForSequenceClassification.from_pretrained(folder, local_files_only=True)
                model.to("cpu").eval()  # CPU only, the same as device=-1
                id_of = {name.lower(): int(i) for i, name in model.config.id2label.items()}
                if not set(LABELS) <= set(id_of):
                    raise ValueError(f"config.json id2label must name {LABELS}")
                _bundle = tokenizer, model, [id_of[name] for name in LABELS]
                status.update(state="ready")
            except Exception as error:
                status.update(state="error", message=str(error))
                raise
    return _bundle


def _forward(texts: list[str]) -> list[list[float]]:
    """Softmax probabilities in (negative, neutral, positive) order."""
    tokenizer, model, columns = load_model()
    import torch

    encoded = tokenizer(texts, padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt")
    with _model_lock, torch.inference_mode():
        return torch.softmax(model(**encoded).logits, dim=-1)[:, columns].tolist()


def _as_result(probabilities) -> dict:
    scores = dict(zip(LABELS, probabilities))
    label = max(scores, key=scores.get)  # plain argmax
    return {"label": label, "score": scores[label], "p_positive": scores["positive"],
            "p_neutral": scores["neutral"], "p_negative": scores["negative"]}


def predict_sentiment(texts: list[str], on_progress=None, cancel=None) -> list[dict]:
    """One dict per text: label, score, p_positive, p_neutral, p_negative.

    on_progress(rows_done, rows_total, fraction_of_work) is called after each batch.
    """
    if len(_cache) > CACHE_LIMIT:
        _cache.clear()
    rows_per_text = Counter(texts)
    # Similar lengths together means less padding. Longest first keeps the ETA honest.
    todo = sorted((t for t in rows_per_text if t not in _cache), key=len, reverse=True)
    done = len(texts) - sum(rows_per_text[t] for t in todo)
    weight = lambda t: min(len(t), 500) + 40       # rough cost of one review
    total_work, work = sum(map(weight, todo)) or 1, 0

    for start in range(0, len(todo), BATCH_SIZE):
        if cancel is not None and cancel.is_set():
            raise Cancelled
        batch = todo[start:start + BATCH_SIZE]
        for text, probabilities in zip(batch, _forward(batch)):
            _cache[text] = tuple(probabilities)
        done += sum(rows_per_text[t] for t in batch)
        work += sum(map(weight, batch))
        if on_progress:
            on_progress(done, len(texts), work / total_work)
        time.sleep(0.002)  # lets a waiting Live Test request use the model

    return [_as_result(_cache[t]) for t in texts]
