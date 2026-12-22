import unittest
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from forex_scanner import analyze_closed_candles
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
            symbol_info=lambda symbol: SimpleNamespace(visible=True),
            copy_rates_from_pos=lambda symbol, timeframe, start_pos, count: rates,
            shutdown=lambda: None,
        )
        with patch.dict(sys.modules, {"MetaTrader5": fake_mt5}):
            results, histories = scan_market(["EURUSD"], "M15", 21, 2.0)

        self.assertEqual(results[0]["event"], "Potential buy pressure")
        self.assertEqual(results[0]["volume_ratio"], 2.5)
        self.assertEqual(histories["EURUSD"].iloc[-1]["close"], 1.08)


if __name__ == "__main__":
    unittest.main()
