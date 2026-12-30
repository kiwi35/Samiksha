"""All settings in one place."""
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
WEB_DIR = APP_DIR / "web"
MODEL_DIRS = [
    APP_DIR.parent / "Models" / "Final_model",
    Path(r"C:\Users\Kasula Anand Chary\OneDrive\Desktop\Samiksha\Models\Final_model"),
]

MAX_LENGTH = 128                                           # same as training
BATCH_SIZE = int(os.getenv("SAMIKSHA_BATCH_SIZE", "24"))   # try 8 if memory is tight
CACHE_LIMIT = 200_000                                      # predictions kept in memory

HOST = "127.0.0.1"                                         # reachable from this PC only
PORT = int(os.getenv("SAMIKSHA_PORT", "8000"))
MAX_UPLOAD_MB = 50
