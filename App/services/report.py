"""One-page executive summary: a single HTML file that also prints to PDF."""
import html
from datetime import datetime

from services.analysis import dashboard

STYLE = """
@page{size:A4;margin:12mm}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;background:#eef2f8;color:#0e1a33;font:14px/1.5 "Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
main{max-width:800px;margin:24px auto;background:#fff;padding:36px 40px;border-radius:18px}
h1,h2,.kpi b{font-family:Bahnschrift,"Segoe UI",system-ui,sans-serif}
h1{font-size:34px;line-height:1.15;margin:18px 0 4px}h2{font-size:17px;margin:22px 0 8px}
p{margin:0}.muted{color:#5b6780}
header{display:flex;justify-content:space-between;gap:16px;border-bottom:1px solid #e3e8f1;padding-bottom:10px}
.bar{display:flex;gap:3px;height:30px;margin:16px 0 12px;border-radius:15px;overflow:hidden}
.bar i{display:flex;align-items:center;justify-content:center;font-style:normal;font-weight:700;color:#fff;min-width:4px;overflow:hidden}
.positive{--tone:#0e9f6e}.neutral{--tone:#8d98ae}.negative{--tone:#e5485a}
.bar i{background:var(--tone)}
.row{display:flex;gap:14px}.row>*{flex:1;min-width:0}
.kpi{border-left:4px solid var(--tone);padding:2px 12px}.kpi b{display:block;font-size:30px;color:var(--tone)}
ol{margin:0;padding:0;list-style:none}li{display:flex;justify-content:space-between;gap:10px;padding:4px 0;border-bottom:1px solid #eef1f6}
li em{font-style:normal;color:#5b6780;white-space:nowrap}
.note{background:#f5f7fb;border-radius:12px;padding:12px 16px}
svg{width:100%;height:80px;display:block}
button{display:block;margin:18px auto;padding:10px 20px;border:0;border-radius:10px;background:#3657f5;color:#fff;font:inherit;font-weight:600;cursor:pointer}
footer{margin-top:20px;font-size:12px;color:#5b6780}
@media print{body{background:#fff}main{margin:0;padding:0;max-width:none}button{display:none}}
"""


def esc(value) -> str:
    return html.escape(str(value))


def _phrases(title, items):
    rows = "".join(f"<li><span>{esc(i['phrase'])}</span><em>{i['count']:,} reviews</em></li>"
                   for i in items[:5])
    body = f"<ol>{rows}</ol>" if rows else '<p class="muted">No phrase is repeated yet.</p>'
    return f"<div><h2>{title}</h2>{body}</div>"


def _sparkline(months):
    solid = [m for m in months if m["reviews"] and not m["thin"]]
    if len(solid) < 2:
        return ""
    points = " ".join(f"{i * 600 / (len(solid) - 1):.1f},{74 - m['positive_pct'] * .68:.1f}"
                      for i, m in enumerate(solid))
    return (f'<svg viewBox="0 0 600 80" preserveAspectRatio="none"><polyline points="{points}" '
            'fill="none" stroke="#3657f5" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>'
            f'<p class="muted">Positive share by month, {solid[0]["label"]} to {solid[-1]["label"]}</p>')


def build_report(analysis, polar: bool, query: str = "") -> str:
    data = dashboard(analysis, polar, query)
    summary = [s for s in data["summary"] if s["count"]]
    bar = "".join(f'<i class="{s["label"]}" style="flex:{s["count"]}">'
                  f'{str(s["percent"]) + "%" if s["percent"] >= 6 else ""}</i>' for s in summary)
    kpis = "".join(f'<div class="kpi {s["label"]}"><b>{s["percent"]}%</b>'
                   f'{s["label"].title()}, {s["count"]:,} reviews</div>' for s in data["summary"])

    scope = f"{data['total']:,} reviews, {'2-class (polar)' if polar else '3-class'} view"
    if query:
        scope += f', only reviews mentioning "{esc(query)}"'

    extra = ""
    worst = data["products"]["worst"] if data["products"] else None
    if worst:
        extra += (f'<h2>Product that needs attention</h2><p class="note"><b>{esc(worst["name"])}</b>: '
                  f'{worst["percent"]}% of its {worst["total"]:,} reviews are negative, '
                  'the highest share of any product with 5 or more reviews.</p>')
    trend = data["trend"]
    if trend and trend["months"]:
        callout = trend["anomaly"]
        extra += "<h2>Trend</h2>"
        if callout:
            extra += f'<p class="note"><b>{esc(callout["headline"])}.</b> {esc(callout["detail"])}.</p>'
        extra += _sparkline(trend["months"])

    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Samiksha executive summary</title><style>{STYLE}</style>
<main><header><b>Samiksha executive summary</b>
<span class="muted">{esc(data["file"])}, {datetime.now():%d %b %Y}</span></header>
<h1>{esc(data["verdict"]["title"])}</h1><p>{esc(data["verdict"]["text"])}</p><p class="muted">{scope}</p>
<div class="bar">{bar}</div><div class="row">{kpis}</div>
<div class="row">{_phrases("What customers praise", data["praise"])}
{_phrases("What customers complain about", data["complaints"])}</div>{extra}
<footer>Generated on this computer by Samiksha. Sentiment comes from a fine-tuned RoBERTa model
and can be wrong for individual reviews.</footer></main>
<button onclick="window.print()">Print or save as PDF</button></html>"""
