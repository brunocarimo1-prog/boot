"""Candlestick chart helpers for the Forex scanner."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go


BUY_COLOR = "#1E90FF"
SELL_COLOR = "#FFD700"


def create_candlestick_figure(history: pd.DataFrame, symbol: str, timeframe: str) -> go.Figure:
    """Build a candle chart with colored volume-spike candles and direction markers."""
    figure = go.Figure()
    figure.add_trace(
        go.Candlestick(
            x=history["time"],
            open=history["open"],
            high=history["high"],
            low=history["low"],
            close=history["close"],
            name=symbol,
            increasing_line_color="#26A69A",
            increasing_fillcolor="#26A69A",
            decreasing_line_color="#EF5350",
            decreasing_fillcolor="#EF5350",
        )
    )

    for event, color, label in (
        ("Potential buy pressure", BUY_COLOR, "Buy-volume spike"),
        ("Potential sell pressure", SELL_COLOR, "Sell-volume spike"),
    ):
        candles = history[history["event"] == event]
        if candles.empty:
            continue
        figure.add_trace(
            go.Candlestick(
                x=candles["time"],
                open=candles["open"],
                high=candles["high"],
                low=candles["low"],
                close=candles["close"],
                name=f"{label} candle",
                increasing_line_color=color,
                increasing_fillcolor=color,
                decreasing_line_color=color,
                decreasing_fillcolor=color,
                showlegend=True,
            )
        )

        offsets = [
            max(float(high) - float(low), abs(float(close)) * 0.0005) * 0.2
            for high, low, close in zip(candles["high"], candles["low"], candles["close"])
        ]
        is_buy = event == "Potential buy pressure"
        signal_prices = [
            float(low) - offset if is_buy else float(high) + offset
            for low, high, offset in zip(candles["low"], candles["high"], offsets)
        ]
        signal = "BUY" if is_buy else "SELL"
        figure.add_trace(
            go.Scatter(
                x=candles["time"],
                y=signal_prices,
                mode="markers+text",
                name=f"{signal} signal",
                text=[signal] * len(candles),
                textposition="bottom center" if is_buy else "top center",
                textfont=dict(color=color, size=11),
                marker=dict(
                    symbol="triangle-up" if is_buy else "triangle-down",
                    size=12,
                    color=color,
                    line=dict(color="#FFFFFF", width=1),
                ),
                customdata=candles["volume_ratio"],
                hovertemplate=(
                    f"<b>{signal} · volume spike</b><br>"
                    "Volume / baseline: %{customdata:.2f}×"
                    "<extra></extra>"
                ),
            )
        )

    figure.update_layout(
        title=f"{symbol} · {timeframe} · blue = buy pressure, yellow = sell pressure",
        xaxis_title="UTC time",
        yaxis_title="Price",
        template="plotly_dark",
        height=500,
        xaxis_rangeslider_visible=False,
    )
    return figure
