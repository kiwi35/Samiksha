"""Plotly figures. Each takes the active palette so it matches light or dark."""
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

CONFIG = {"displayModeBar": False}


def _style(figure: go.Figure, colours: dict, height: int) -> go.Figure:
    """Shared look. Render with theme=None so Streamlit does not override it."""
    figure.update_layout(
        template="plotly_dark" if colours["scheme"] == "dark" else "plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": colours["text"]},
        height=height,
        margin={"l": 8, "r": 8, "t": 36, "b": 8},
        legend={"orientation": "h", "x": 1, "xanchor": "right", "y": 1.02,
                "yanchor": "bottom", "traceorder": "normal"},
        # Set explicitly: with a transparent chart the tooltip box would be white
        hoverlabel={"bgcolor": colours["surface"], "bordercolor": colours["border"],
                    "font": {"color": colours["text"]}},
    )
    figure.update_xaxes(gridcolor=colours["grid"], zerolinecolor=colours["grid"])
    figure.update_yaxes(gridcolor=colours["grid"], zerolinecolor=colours["grid"])
    return figure


def monthly_trend(trend: pd.DataFrame, colours: dict) -> go.Figure:
    """Bars: reviews per month (left axis). Line: percent positive (right axis)."""
    figure = make_subplots(specs=[[{"secondary_y": True}]])
    figure.add_trace(go.Bar(
        x=trend["month"], y=trend["reviews"], name="Monthly Review Volume",
        marker_color=colours["volume"], hovertemplate="%{y:,} reviews<extra></extra>",
    ), secondary_y=False)
    figure.add_trace(go.Scatter(
        x=trend["month"], y=trend["positive_pct"], name="Positive Sentiment %",
        mode="lines+markers", line={"color": colours["accent"], "width": 3},
        hovertemplate="%{y:.0f}% positive<extra></extra>",
    ), secondary_y=True)
    _style(figure, colours, 340)
    figure.update_layout(hovermode="x unified")
    figure.update_xaxes(tickformat="%b %Y", hoverformat="%b %Y",
                        dtick="M1" if len(trend) <= 14 else None)
    figure.update_yaxes(title_text="Reviews per month", rangemode="tozero", secondary_y=False)
    figure.update_yaxes(title_text="% Positive", range=[0, 105], tickmode="linear",
                        tick0=0, dtick=20, showgrid=False, secondary_y=True)
    return figure


def product_breakdown(table: pd.DataFrame, colours: dict) -> go.Figure:
    """Stacked bars. 'table' has products as rows and one column per label."""
    names = [str(name) for name in table.index]
    totals = table.sum(axis=1).tolist()
    figure = go.Figure()
    for label in table.columns:
        figure.add_trace(go.Bar(
            y=names, x=table[label], name=label.title(), orientation="h",
            marker_color=colours[label],
            hovertemplate="%{y}<br>" + label.title() + ": %{x:,}<extra></extra>",
        ))
    # Invisible points that print the total at the end of each bar
    figure.add_trace(go.Scatter(
        x=totals, y=names, mode="text", text=[f"  {total:,} reviews" for total in totals],
        textposition="middle right", showlegend=False, hoverinfo="skip", cliponaxis=False,
    ))
    _style(figure, colours, max(170, 34 * len(names) + 60))
    figure.update_layout(barmode="stack", bargap=0.35)
    figure.update_xaxes(visible=False, range=[0, max(totals) * 1.22])
    # Long names are shortened on screen only; the full name shows on hover
    figure.update_yaxes(
        type="category", autorange="reversed", showgrid=False, automargin=True,
        ticklabelstandoff=8,
        tickmode="array", tickvals=names,
        ticktext=[name if len(name) <= 28 else name[:27] + "…" for name in names],
    )
    return figure
