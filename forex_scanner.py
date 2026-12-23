"""Pure analysis helpers for the Forex tick-volume scanner."""

from __future__ import annotations

import pandas as pd


HIGH_VOLUME_EVENTS = {
    "Potential buy pressure",
    "Potential sell pressure",
    "High volume, unclear direction",
}


def high_volume_alerts(results: list[dict], timeframe: str) -> list[dict]:
    """Return high-volume candle events for the M5 dashboard alert."""
    if timeframe != "M5":
        return []
    return [
        result
        for result in results
        if result.get("event") in HIGH_VOLUME_EVENTS
        and result.get("volume_ratio") is not None
    ]


def _validate_candles(candles: pd.DataFrame, volume_threshold: float, baseline_bars: int) -> None:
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


def classify_candle_history(
    candles: pd.DataFrame,
    volume_threshold: float = 2.0,
    baseline_bars: int = 20,
) -> pd.DataFrame:
    """Classify each candle against the preceding tick-volume baseline."""
    _validate_candles(candles, volume_threshold, baseline_bars)
    classified = candles.copy()
    baseline = classified["tick_volume"].shift(1).rolling(
        window=baseline_bars,
        min_periods=baseline_bars,
    ).median()
    volume_ratio = classified["tick_volume"].div(baseline.where(baseline > 0))
    candle_range = classified["high"] - classified["low"]
    close_location = (classified["close"] - classified["low"]).div(candle_range.where(candle_range > 0))

    events = []
    for ratio, location, open_price, close_price in zip(
        volume_ratio,
        close_location,
        classified["open"],
        classified["close"],
    ):
        if pd.isna(ratio):
            event = "No volume baseline"
        elif ratio < volume_threshold:
            event = "No volume spike"
        elif (
            pd.notna(location)
            and close_price > open_price
            and location >= 0.7
        ):
            event = "Potential buy pressure"
        elif (
            pd.notna(location)
            and close_price < open_price
            and location <= 0.3
        ):
            event = "Potential sell pressure"
        else:
            event = "High volume, unclear direction"
        events.append(event)

    classified["baseline_volume"] = baseline
    classified["volume_ratio"] = volume_ratio
    classified["close_location"] = close_location
    classified["event"] = events
    return classified


def analyze_closed_candles(
    candles: pd.DataFrame,
    volume_threshold: float = 2.0,
    baseline_bars: int = 20,
) -> dict:
    """Classify the latest closed candle against prior tick-volume history."""
    latest = classify_candle_history(candles, volume_threshold, baseline_bars).iloc[-1]
    return {
        "time": latest["time"],
        "open": float(latest["open"]),
        "high": float(latest["high"]),
        "low": float(latest["low"]),
        "close": float(latest["close"]),
        "tick_volume": int(latest["tick_volume"]),
        "baseline_volume": float(latest["baseline_volume"]),
        "volume_ratio": (
            float(latest["volume_ratio"])
            if pd.notna(latest["volume_ratio"])
            else None
        ),
        "close_location": (
            float(latest["close_location"])
            if pd.notna(latest["close_location"])
            else None
        ),
        "event": latest["event"],
    }
