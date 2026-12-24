"""Sentiment inference with the fine-tuned RoBERTa model. CPU only.

Text is passed to the model exactly as written (casing preserved, as in training).
The label is a plain argmax; raw probabilities are returned so that Polar Mode
can be worked out later without running the model again.
"""
from pathlib import Path

import streamlit as st

# App/services/prediction.py -> parents[2] is the repository root
REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_DIRS = [
    REPO_ROOT / "Models" / "Final_model",
    Path(r"C:\Users\Kasula Anand Chary\OneDrive\Desktop\Samiksha\Models\Final_model"),
]

MAX_LENGTH = 128   # same as training and benchmarking
BATCH_SIZE = 8     # safe on 4 GB RAM; 16 is a little faster if memory allows
LABELS = ("negative", "neutral", "positive")


def find_model_dir() -> Path:
    """Return the first model folder that has both a config and weights."""
    for folder in MODEL_DIRS:
        if (folder / "config.json").is_file():
            if not any(folder.glob("*.safetensors")) and not any(folder.glob("*.bin")):
                raise FileNotFoundError(
                    f"No model weights in {folder}. model.safetensors is not stored in Git "
                    "(too large), so copy it into this folder."
                )
            return folder
    raise FileNotFoundError(f"No model found. Put the saved model files in {MODEL_DIRS[0]}")


@st.cache_resource(show_spinner="Loading the sentiment model (first time only)...")
def load_model():
    """Load tokenizer and model once and keep them for every session."""
    # Imported here so the page appears quickly, before PyTorch is loaded
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    folder = find_model_dir()
    tokenizer = AutoTokenizer.from_pretrained(folder, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(folder, local_files_only=True)
    model.to("cpu").eval()  # CPU only (what device=-1 means in a pipeline)

    # Read the label order from config.json instead of assuming it
    id_of = {name.lower(): int(i) for i, name in model.config.id2label.items()}
    if not set(LABELS) <= set(id_of):
        raise ValueError(f"config.json id2label must name {LABELS}, found {model.config.id2label}")
    return tokenizer, model, [id_of[name] for name in LABELS]


@st.cache_data(show_spinner=False, max_entries=5)
def predict_sentiment(texts: list[str]) -> list[dict]:
    """Return one dict per text: label, score, p_positive, p_neutral, p_negative."""
    import torch

    tokenizer, model, columns = load_model()
    results: list[dict] = [{}] * len(texts)

    # Batch texts of similar length together: less padding, much faster on a CPU
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    bar = st.progress(0.0, text="Analysing reviews...") if len(texts) > BATCH_SIZE else None

    for start in range(0, len(order), BATCH_SIZE):
        batch = order[start:start + BATCH_SIZE]
        encoded = tokenizer(
            [texts[i] for i in batch],
            padding=True, truncation=True, max_length=MAX_LENGTH, return_tensors="pt",
        )
        with torch.inference_mode():
            probabilities = torch.softmax(model(**encoded).logits, dim=-1)[:, columns].tolist()

        for i, values in zip(batch, probabilities):
            scores = dict(zip(LABELS, values))
            label = max(scores, key=scores.get)
            results[i] = {
                "label": label,
                "score": scores[label],
                "p_positive": scores["positive"],
                "p_neutral": scores["neutral"],
                "p_negative": scores["negative"],
            }

        if bar:
            done = start + len(batch)
            bar.progress(done / len(order), text=f"Analysing reviews... {done:,} of {len(order):,}")

    if bar:
        bar.empty()
    return results
