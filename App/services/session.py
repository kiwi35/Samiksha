"""The one open file, its analysis, and the background job that creates it."""
import threading
import time
from dataclasses import dataclass

import pandas as pd

from services import prediction
from services.analysis import phrase_sets
from services.data_loader import guess_columns, prepare_reviews, read_file


@dataclass
class Analysis:
    source: pd.DataFrame     # original rows that were analysed
    frame: pd.DataFrame      # text, date, product, probabilities, label, score
    phrases: list            # one set of phrases per row
    skipped: int
    file_name: str
    version: int


class Session:
    def __init__(self):
        self.data = None
        self.file_name = None
        self.analysis = None
        self.progress = {"state": "idle"}
        self._cancel = threading.Event()
        self._thread = None
        self._upload_id = 0
        self._version = 0

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def info(self):
        if self.data is None:
            return None
        return {"name": self.file_name, "rows": len(self.data),
                "columns": list(self.data.columns), "guess": guess_columns(self.data)}

    def upload(self, content: bytes, name: str) -> dict:
        data = read_file(content, name)
        self.cancel()
        self._upload_id += 1
        self.data, self.file_name, self.analysis = data, name, None
        return self.info()

    def start(self, text_col, date_col, product_col, limit):
        self._cancel = threading.Event()
        self.progress = {"state": "running", "stage": "Preparing rows", "done": 0, "total": 0}
        arguments = (self.data, self._upload_id, self._cancel, text_col, date_col, product_col, limit)
        self._thread = threading.Thread(target=self._work, args=arguments, daemon=True)
        self._thread.start()

    def cancel(self):
        self._cancel.set()

    def _work(self, data, upload_id, cancel, text_col, date_col, product_col, limit):
        def report(stage, done, total, eta=None):
            if upload_id == self._upload_id:
                self.progress = {"state": "running", "stage": stage, "done": done,
                                 "total": total, "eta": eta}

        try:
            source, frame, skipped = prepare_reviews(data, text_col, date_col, product_col, limit)
            if frame.empty:
                raise ValueError("That column has no review text. Choose another Review Text column.")
            total = len(frame)
            report("Loading the model", 0, total)
            prediction.load_model()
            report("Analyzing reviews", 0, total)
            started = time.time()

            def on_progress(done, total, fraction):
                eta = (time.time() - started) * (1 - fraction) / fraction if fraction > 0.04 else None
                report("Analyzing reviews", done, total, eta)

            scores = prediction.predict_sentiment(frame["text"].tolist(), on_progress, cancel)
            report("Finding praise and complaint phrases", total, total)
            frame = frame.join(pd.DataFrame(scores))
            phrases = phrase_sets(frame["text"])
            if cancel.is_set() or upload_id != self._upload_id:
                raise prediction.Cancelled
            self._version += 1
            self.analysis = Analysis(source, frame, phrases, skipped, self.file_name, self._version)
            self.progress = {"state": "done", "done": total, "total": total}
        except prediction.Cancelled:
            if upload_id == self._upload_id:
                self.progress = {"state": "cancelled"}
        except Exception as error:  # missing model, bad column, out of memory...
            hint = " Lower SAMIKSHA_BATCH_SIZE and try again." if "memory" in str(error).lower() else ""
            self.progress = {"state": "error", "error": (str(error) or type(error).__name__) + hint}
