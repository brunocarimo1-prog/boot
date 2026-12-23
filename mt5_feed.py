"""MetaTrader 5 data access for the Forex scanner."""

from __future__ import annotations

import pandas as pd

from forex_scanner import analyze_closed_candles, classify_candle_history


TIMEFRAMES = {
    "M5": "TIMEFRAME_M5",
    "M15": "TIMEFRAME_M15",
    "M30": "TIMEFRAME_M30",
    "H1": "TIMEFRAME_H1",
    "H4": "TIMEFRAME_H4",
}


def scan_market(
    symbols: list[str],
    timeframe: str,
    bars: int,
    volume_threshold: float,
    baseline_bars: int = 20,
) -> tuple[list[dict], dict[str, pd.DataFrame]]:
    """Scan symbols using MT5 and return per-symbol results and candle history."""
    try:
        import MetaTrader5 as mt5
    except ImportError as exc:
        raise RuntimeError(
            "MetaTrader5 is not installed. Run this scanner on Windows with the "
            "MetaTrader 5 Python package and terminal installed."
        ) from exc

    if timeframe not in TIMEFRAMES:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    if bars < baseline_bars + 1:
        raise ValueError(f"Request at least {baseline_bars + 1} closed bars")
    if not mt5.initialize():
        raise RuntimeError(f"Could not initialize MetaTrader 5: {mt5.last_error()}")

    results = []
    histories = {}
    try:
        timeframe_value = getattr(mt5, TIMEFRAMES[timeframe])
        for symbol in symbols:
            try:
                info = mt5.symbol_info(symbol)
                if info is None:
                    raise ValueError("Symbol not found; use the exact broker symbol")
                if not info.visible and not mt5.symbol_select(symbol, True):
                    raise RuntimeError(f"Could not add symbol to Market Watch: {mt5.last_error()}")

                rates = mt5.copy_rates_from_pos(symbol, timeframe_value, 0, bars + 1)
                if rates is None or len(rates) == 0:
                    raise RuntimeError(f"No candles returned: {mt5.last_error()}")

                candles = pd.DataFrame(rates)
                candles["time"] = pd.to_datetime(candles["time"], unit="s", utc=True)
                candles = candles.sort_values("time").drop_duplicates("time").reset_index(drop=True)
                # MT5 position zero is the still-forming candle; exclude it from analysis.
                closed = candles.iloc[:-1].copy().reset_index(drop=True)
                if len(closed) < baseline_bars + 1:
                    raise ValueError(
                        f"Only {len(closed)} closed candles returned; "
                        f"{baseline_bars + 1} are needed"
                    )

                result = analyze_closed_candles(
                    closed,
                    volume_threshold=volume_threshold,
                    baseline_bars=baseline_bars,
                )
                tick = mt5.symbol_info_tick(symbol)
                result.update(
                    {
                        "symbol": symbol,
                        "digits": int(info.digits),
                        "status": "OK",
                        "bid": float(tick.bid) if tick and tick.bid else None,
                        "ask": float(tick.ask) if tick and tick.ask else None,
                        "tick_time": (
                            pd.to_datetime(tick.time_msc, unit="ms", utc=True)
                            if tick and tick.time_msc
                            else None
                        ),
                    }
                )
                if result["bid"] is None or result["ask"] is None:
                    result["status"] = f"No live bid/ask: {mt5.last_error()}"
                results.append(result)
                history = classify_candle_history(
                    closed,
                    volume_threshold=volume_threshold,
                    baseline_bars=baseline_bars,
                ).tail(min(bars, 250))
                forming_candle = candles.iloc[-1].to_dict()
                forming_candle.update(
                    {
                        "event": "Forming candle",
                        "volume_ratio": None,
                        "baseline_volume": None,
                        "close_location": None,
                    }
                )
                histories[symbol] = pd.concat(
                    [history, pd.DataFrame([forming_candle])],
                    ignore_index=True,
                )
            except Exception as exc:
                results.append(
                    {
                        "symbol": symbol,
                        "status": f"Error: {exc}",
                        "event": "Unavailable",
                        "volume_ratio": None,
                    }
                )
    finally:
        mt5.shutdown()

    return results, histories
