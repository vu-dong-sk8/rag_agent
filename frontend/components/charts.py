"""Plotly figures with a consistent dashboard style."""

import plotly.express as px
import plotly.graph_objects as go

def bar_chart(rows: list[dict], label: str, value: str, y_title: str, *, horizontal: bool = False) -> go.Figure:
    """Compare a categorical count or price metric."""
    figure = (
        px.bar(rows, x=value, y=label, orientation="h", labels={label: "", value: y_title})
        if horizontal else px.bar(rows, x=label, y=value, labels={label: "", value: y_title})
    )
    figure.update_traces(marker_line_width=0)
    figure.update_layout(height=310, margin=dict(l=12, r=12, t=18, b=45), showlegend=False)
    if horizontal:
        figure.update_yaxes(autorange="reversed")
    return figure


def order_trend(rows: list[dict]) -> go.Figure:
    """Plot the number of orders received by day."""
    figure = px.line(rows, x="order_date", y="count", markers=True, labels={"order_date": "Ngày đặt", "count": "Số đơn"})
    figure.update_traces(line=dict(width=2.5), hovertemplate="%{x|%d/%m/%Y}<br>%{y} đơn<extra></extra>")
    figure.update_layout(height=310, margin=dict(l=12, r=12, t=18, b=35))
    return figure
