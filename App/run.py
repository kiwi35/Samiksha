"""Start Samiksha and open it in the browser.

    python App/run.py
"""
import argparse
import threading
import webbrowser

import uvicorn

from config import HOST, PORT
from server import app


def main():
    parser = argparse.ArgumentParser(description="Start Samiksha")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    arguments = parser.parse_args()

    url = f"http://{HOST}:{PORT}"
    print(f"Samiksha is running at {url}  (press Ctrl+C to stop)")
    if not arguments.no_browser:
        threading.Timer(1.2, webbrowser.open, [url]).start()
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
