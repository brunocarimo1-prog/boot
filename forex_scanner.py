"""Pure analysis helpers for the Forex tick-volume scanner."""

from __future__ import annotations

import pandas as pd


def analyze_closed_candles(
    candles: pd.DataFrame,
    volume_threshold: float = 2.0,
    baseline_bars: int = 20,
) -> dict:
    """Classify the latest closed candle against prior tick-volume history."""
    required = {"time", "open", "high", "low", "close", "tick_volume"}
    missing = required.difference(candles.columns)
    if missing:
        raise ValueError(f"Missing candle columns: {', '.join(sorted(missing))}")
    if baseline_bars < 1:
        raise ValueError("baseline_bars must be at least 1")
    if volume_threshold <= 0:
        raise ValueError("volume_threshold must be greater than 0")
    if len(candles) < baseline_bars + 1:
        raise ValueError(f"At least {baseline_bars + 1} closed candles are required")

    previous = candles.iloc[-(baseline_bars + 1) : -1]
    latest = candles.iloc[-1]
    baseline_volume = float(previous["tick_volume"].median())
    volume = float(latest["tick_volume"])
    volume_ratio = volume / baseline_volume if baseline_volume > 0 else None
    candle_range = float(latest["high"]) - float(latest["low"])
    close_location = (
        (float(latest["close"]) - float(latest["low"])) / candle_range
        if candle_range > 0
        else None
    )

    if volume_ratio is None:
        event = "No volume baseline"
    elif volume_ratio < volume_threshold:
        event = "No volume spike"
    elif (
        close_location is not None
        and float(latest["close"]) > float(latest["open"])
        and close_location >= 0.7
    ):
        event = "Potential buy pressure"
    elif (
        close_location is not None
        and float(latest["close"]) < float(latest["open"])
        and close_location <= 0.3
    ):
        event = "Potential sell pressure"
    else:
        event = "High volume, unclear direction"

    return {
        "time": latest["time"],
        "open": float(latest["open"]),
        "high": float(latest["high"]),
        "low": float(latest["low"]),
        "close": float(latest["close"]),
        "tick_volume": int(volume),
        "baseline_volume": baseline_volume,
        "volume_ratio": volume_ratio,
        "close_location": close_location,
        "event": event,
    }
