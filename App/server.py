"""HTTP layer. Thin: each route calls one function in services/."""
import mimetypes
import threading
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import BATCH_SIZE, MAX_LENGTH, MAX_UPLOAD_MB, WEB_DIR
from services import analysis, prediction
from services.report import build_report
from services.session import Session

# Some Windows PCs map .js to text/plain in the registry, which breaks the page
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

session = Session()


def _warm_up():
    try:
        prediction.load_model()
    except Exception:
        pass  # the message is kept in prediction.status and shown in the page


@asynccontextmanager
async def lifespan(_app):
    threading.Thread(target=_warm_up, daemon=True).start()  # first analysis starts faster
    yield


app = FastAPI(title="Samiksha", docs_url=None, redoc_url=None, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def no_stale_files(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"  # browser re-checks after updates
    return response


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


class AnalyzeRequest(BaseModel):
    text_col: str
    date_col: str | None = None
    product_col: str | None = None
    limit: int | None = Field(default=None, gt=0)


class PredictRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


def current():
    if session.analysis is None:
        raise HTTPException(409, "Analyze a file first.")
    return session.analysis


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/status")
def status():
    ready = session.analysis
    return {
        "model": {**prediction.status, "batch_size": BATCH_SIZE, "max_length": MAX_LENGTH},
        "dataset": session.info(),
        "busy": session.busy,
        "analysis": {"reviews": len(ready.frame), "version": ready.version} if ready else None,
    }


@app.post("/api/upload")
async def upload(request: Request, name: str):
    """The file is the raw request body, so no multipart package is needed."""
    if int(request.headers.get("content-length", 0)) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_MB} MB.")
    content = await request.body()
    try:
        return await run_in_threadpool(session.upload, content, name)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error


@app.post("/api/analyze")
def analyze(body: AnalyzeRequest):
    if session.data is None:
        raise HTTPException(409, "Upload a file first.")
    if session.busy:
        raise HTTPException(409, "An analysis is already running. Wait a moment or cancel it.")
    session.start(body.text_col, body.date_col, body.product_col, body.limit)
    return {"started": True}


@app.get("/api/progress")
def progress():
    return session.progress


@app.post("/api/cancel")
def cancel():
    session.cancel()
    return {"cancelled": True}


@app.get("/api/dashboard")
def dashboard(polar: bool = False, q: str = ""):
    return analysis.dashboard(current(), polar, q.strip())


@app.get("/api/reviews")
def reviews(polar: bool = False, q: str = "", phrase: str = "", label: str = "",
            month: str = "", product: str = "", offset: int = 0, limit: int = 5):
    """Real reviews behind a phrase, month or product."""
    result = current()
    frame = analysis.view(result.frame, polar, q.strip())
    pattern = analysis.term_pattern(q.strip())
    if label:
        frame = frame[frame["label"] == label]
    if month and "date" in frame:
        frame = frame[frame["date"].dt.strftime("%Y-%m") == month]
    if product and "product" in frame:
        frame = frame[frame["product"] == product]
    if phrase:
        frame = frame[[phrase in result.phrases[i] for i in frame.index]]
        pattern = analysis.phrase_pattern(phrase)
    return analysis.review_list(frame, pattern, max(0, offset), min(max(1, limit), 20))


@app.get("/api/month")
def month_detail(month: str, polar: bool = False, q: str = ""):
    result = current()
    frame = analysis.view(result.frame, polar, q.strip())
    if "date" not in frame:
        raise HTTPException(400, "No date column was mapped.")
    frame = frame[frame["date"].dt.strftime("%Y-%m") == month]
    negative = frame.index[frame["label"] == "negative"]
    return {"reviews": len(frame), "negative": len(negative),
            "complaints": analysis.top_phrases(negative, result.phrases, 6)}


@app.get("/api/compare")
def compare(a: str, b: str, polar: bool = False, q: str = ""):
    result = current()
    if "product" not in result.frame:
        raise HTTPException(400, "No product column was mapped.")
    return analysis.compare(result, [a, b], polar, q.strip())


@app.post("/api/predict")
def predict(body: PredictRequest):
    try:
        return prediction.predict_sentiment([body.text.strip()])[0]
    except Exception as error:  # show model problems in the page
        raise HTTPException(503, str(error)) from error


def _download(filename: str) -> dict:
    return {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}


@app.get("/api/export.csv")
def export_csv(polar: bool = False, q: str = ""):
    content = analysis.export_csv(current(), polar, q.strip())
    return Response(content, media_type="text/csv", headers=_download("samiksha_results.csv"))


@app.get("/api/report.html")
def report(polar: bool = False, q: str = ""):
    return HTMLResponse(build_report(current(), polar, q.strip()),
                        headers=_download("samiksha_report.html"))
