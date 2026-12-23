import unittest
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from audio_alerts import generate_alert_sound, new_alerts_once
from charting import BUY_COLOR, SELL_COLOR, create_candlestick_figure
from forex_scanner import analyze_closed_candles, classify_candle_history, high_volume_alerts
from mt5_feed import scan_market


def candles_with_latest(open_price, high, low, close, volume):
    rows = [
        {
            "time": pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(minutes=5 * index),
            "open": 1.0,
            "high": 1.01,
            "low": 0.99,
            "close": 1.0,
            "tick_volume": 100,
        }
        for index in range(20)
    ]
    rows.append(
        {
            "time": pd.Timestamp("2026-01-01 01:40", tz="UTC"),
            "open": open_price,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": volume,
        }
    )
    return pd.DataFrame(rows)


class AnalyzeClosedCandlesTests(unittest.TestCase):
    def test_detects_potential_buy_pressure_on_high_volume_close_near_high(self):
        result = analyze_closed_candles(candles_with_latest(1.0, 1.1, 0.9, 1.08, 250))
        self.assertEqual(result["event"], "Potential buy pressure")
        self.assertEqual(result["volume_ratio"], 2.5)

    def test_detects_potential_sell_pressure_on_high_volume_close_near_low(self):
        result = analyze_closed_candles(candles_with_latest(1.0, 1.1, 0.9, 0.92, 250))
        self.assertEqual(result["event"], "Potential sell pressure")

    def test_high_volume_without_direction_is_not_a_buy_or_sell_label(self):
        result = analyze_closed_candles(candles_with_latest(1.0, 1.1, 0.9, 1.0, 250))
        self.assertEqual(result["event"], "High volume, unclear direction")

    def test_normal_volume_is_not_flagged(self):
        result = analyze_closed_candles(candles_with_latest(1.0, 1.1, 0.9, 1.08, 150))
        self.assertEqual(result["event"], "No volume spike")

    def test_requires_enough_history(self):
        with self.assertRaisesRegex(ValueError, "closed candles"):
            analyze_closed_candles(candles_with_latest(1.0, 1.1, 0.9, 1.08, 250).tail(10))

    def test_classifies_historical_buy_and_sell_spikes_for_charting(self):
        buy_history = classify_candle_history(candles_with_latest(1.0, 1.1, 0.9, 1.08, 250))
        sell_history = classify_candle_history(candles_with_latest(1.0, 1.1, 0.9, 0.92, 250))
        self.assertEqual(buy_history.iloc[-1]["event"], "Potential buy pressure")
        self.assertEqual(sell_history.iloc[-1]["event"], "Potential sell pressure")
        self.assertEqual(buy_history.iloc[-1]["volume_ratio"], 2.5)

    def test_high_volume_alerts_only_return_spikes_for_m5(self):
        events = [
            {"symbol": "EURUSD", "event": "Potential buy pressure", "volume_ratio": 2.5},
            {"symbol": "GBPUSD", "event": "High volume, unclear direction", "volume_ratio": 2.1},
            {"symbol": "USDJPY", "event": "No volume spike", "volume_ratio": 1.0},
            {"symbol": "USDCHF", "event": "Potential sell pressure", "volume_ratio": None},
        ]

        self.assertEqual(
            [event["symbol"] for event in high_volume_alerts(events, "M5")],
            ["EURUSD", "GBPUSD"],
        )
        self.assertEqual(high_volume_alerts(events, "M15"), [])

    def test_audio_alert_is_generated_once_per_symbol_candle_and_event(self):
        candle_time = pd.Timestamp("2026-01-01 01:40", tz="UTC")
        alert = {
            "symbol": "EURUSD",
            "event": "Potential buy pressure",
            "volume_ratio": 2.5,
            "time": candle_time,
        }

        fresh_alerts, seen_keys = new_alerts_once([alert], set())
        repeated_alerts, repeated_keys = new_alerts_once([alert], seen_keys)

        self.assertEqual(fresh_alerts, [alert])
        self.assertEqual(repeated_alerts, [])
        self.assertEqual(repeated_keys, seen_keys)

    def test_generated_alert_is_a_valid_wav(self):
        import io
        import wave

        with wave.open(io.BytesIO(generate_alert_sound()), "rb") as wav:
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertGreater(wav.getnframes(), 0)


class CandlestickFigureTests(unittest.TestCase):
    def test_spike_candles_are_blue_or_yellow_and_have_direction_markers(self):
        history = candles_with_latest(1.0, 1.1, 0.9, 1.08, 250)
        history.loc[history.index[-1], "event"] = "Potential buy pressure"
        history.loc[history.index[-2], "event"] = "Potential sell pressure"
        history.loc[history.index[-2], ["open", "high", "low", "close"]] = [1.0, 1.1, 0.9, 0.92]
        history["volume_ratio"] = 2.5

        figure = create_candlestick_figure(history, "EURUSD", "M15")

        buy_candle = next(trace for trace in figure.data if trace.name == "Buy-volume spike candle")
        sell_candle = next(trace for trace in figure.data if trace.name == "Sell-volume spike candle")
        self.assertEqual(buy_candle.increasing.line.color, BUY_COLOR)
        self.assertEqual(sell_candle.increasing.line.color, SELL_COLOR)
        self.assertIn("BUY signal", [trace.name for trace in figure.data])
        self.assertIn("SELL signal", [trace.name for trace in figure.data])


class ScanMarketTests(unittest.TestCase):
    def test_scans_last_closed_bar_and_ignores_forming_bar(self):
        start = pd.Timestamp("2026-01-01", tz="UTC")
        rates = [
            {
                "time": int((start + pd.Timedelta(minutes=15 * index)).timestamp()),
                "open": 1.0,
                "high": 1.01,
                "low": 0.99,
                "close": 1.0,
                "tick_volume": 100,
            }
            for index in range(20)
        ]
        rates.extend(
            [
                {
                    "time": int((start + pd.Timedelta(minutes=15 * 20)).timestamp()),
                    "open": 1.0,
                    "high": 1.1,
                    "low": 0.9,
                    "close": 1.08,
                    "tick_volume": 250,
                },
                {
                    "time": int((start + pd.Timedelta(minutes=15 * 21)).timestamp()),
                    "open": 1.08,
                    "high": 1.2,
                    "low": 1.0,
                    "close": 1.19,
                    "tick_volume": 10000,
                },
            ]
        )

        fake_mt5 = SimpleNamespace(
            TIMEFRAME_M15=15,
            initialize=lambda: True,
            last_error=lambda: (0, "OK"),
            symbol_info=lambda symbol: SimpleNamespace(visible=True, digits=5),
            copy_rates_from_pos=lambda symbol, timeframe, start_pos, count: rates,
            symbol_info_tick=lambda symbol: SimpleNamespace(
                bid=1.1899,
                ask=1.1901,
                time_msc=1767226800000,
            ),
            shutdown=lambda: None,
        )
        with patch.dict(sys.modules, {"MetaTrader5": fake_mt5}):
            results, histories = scan_market(["EURUSD"], "M15", 21, 2.0)

        self.assertEqual(results[0]["event"], "Potential buy pressure")
        self.assertEqual(results[0]["volume_ratio"], 2.5)
        self.assertEqual(results[0]["bid"], 1.1899)
        self.assertEqual(results[0]["ask"], 1.1901)
        self.assertIsNotNone(results[0]["tick_time"])
        self.assertEqual(histories["EURUSD"].iloc[-2]["close"], 1.08)
        self.assertEqual(histories["EURUSD"].iloc[-1]["close"], 1.19)
        self.assertEqual(histories["EURUSD"].iloc[-1]["event"], "Forming candle")

    def test_chart_includes_live_forming_candle_and_price_line(self):
        history = candles_with_latest(1.0, 1.1, 0.9, 1.08, 250)
        history["event"] = "No volume spike"
        live = history.iloc[[-1]].copy()
        live.loc[:, ["open", "high", "low", "close"]] = [1.08, 1.2, 1.0, 1.19]
        live.loc[:, "event"] = "Forming candle"
        history = pd.concat([history, live], ignore_index=True)

        figure = create_candlestick_figure(history, "EURUSD", "M15", live_price=1.1900)

        forming_trace = next(trace for trace in figure.data if trace.name == "Forming candle · live MT5")
        self.assertEqual(forming_trace.close[-1], 1.19)
        live_line = next(shape for shape in figure.layout.shapes if shape.type == "line")
        self.assertEqual(live_line.y0, 1.19)


if __name__ == "__main__":
    unittest.main()
