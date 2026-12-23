# Forex Big-Player Activity Scanner

A Streamlit dashboard that scans multiple broker symbols from MetaTrader 5 and highlights unusual tick-volume candles. It classifies high-volume bars as potential buy pressure, potential sell pressure, or high volume with unclear direction based on where the candle closes in its range.

## What it does (and does not do)

- Polls MT5 bid/ask quotes and displays the forming candle at a selectable interval (1 second to 30 minutes, defaulting to 1 second) while the dashboard is open. Closed-candle volume analysis and signals remain separate from the live, unfinished candle.
- Compares the latest **closed** candle's tick volume with the median of the previous 20 closed candles.
- Displays an on-screen alert for high tick-volume events on the latest closed M5 candle, including pair, event direction, and volume ratio.
- Plays a short sound once per newly detected M5 event; sound can be disabled or tested in the sidebar. Browser autoplay settings may require clicking **Test sound** once.
- Shows the scan results and a candlestick chart for a selected successfully scanned symbol. Potential buy-pressure spike candles are blue and marked BUY; potential sell-pressure spikes are yellow and marked SELL.
- Does not place trades or claim to identify specific institutions or orders.

The 1-second setting is polling through the MT5 Python API, not a broker push stream. Actual update speed depends on MT5, the broker's incoming ticks, and scan duration across the selected symbols.

Spot Forex has no single centralized volume tape. MT5 tick volume counts price updates from the connected broker and is only an activity proxy. A volume spike is not proof of institutional buying or selling.

## Requirements

- Windows with the MetaTrader 5 desktop terminal installed and logged into a broker account.
- Python 3.10 or later.

Install the Python dependencies:

```shell
python -m pip install -r requirements.txt
```

Open the MT5 terminal, ensure the desired symbols are available in Market Watch, then run:

```shell
streamlit run app.py
```

Use the exact broker symbol names in the sidebar. Some brokers append a suffix, such as `EURUSD.a`.

## Analysis

The scanner uses a configurable tick-volume ratio:

```text
latest closed candle tick volume / median tick volume of previous 20 closed candles
```

A spike is classified as potential buy pressure only if the candle closes higher and in the top 30% of its range, or potential sell pressure if it closes lower and in the bottom 30%. Other spikes are marked as directionally unclear. These are observations, not trading recommendations.

## Tests

The signal-analysis helpers are independent of MT5 and can be tested with:

```shell
python -m unittest discover -s tests
```
