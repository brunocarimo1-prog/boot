from __future__ import annotations

from datetime import datetime, timedelta, timezone

import streamlit as st

from audio_alerts import generate_alert_sound, new_alerts_once
from charting import create_candlestick_figure
from forex_scanner import high_volume_alerts
from mt5_feed import scan_market


DEFAULT_SYMBOLS = "XAUUSD, EURUSD, GBPUSD, USDJPY, USDCHF, USDCAD, AUDUSD, NZDUSD"
REFRESH_INTERVALS = {
    "1 second (live)": 1,
    "30 seconds": 30,
    "1 minute": 60,
    "2 minutes": 120,
    "3 minutes": 180,
    "5 minutes": 300,
    "10 minutes": 600,
    "15 minutes": 900,
    "30 minutes": 1800,
}

st.set_page_config(
    page_title="Forex Big-Player Activity Scanner",
    page_icon="📊",
    layout="wide",
)
st.title("Forex Big-Player Activity Scanner")
st.caption(
    "Highlights unusual broker-reported tick volume and candle direction. "
    "This is an activity proxy, not a view of institutional orders or trader identity."
)

with st.sidebar:
    st.header("Scan settings")
    symbols_text = st.text_area(
        "Broker symbols (comma-separated)",
        value=DEFAULT_SYMBOLS,
        help="Use exact names from your MT5 Market Watch, including any broker suffix.",
    )
    timeframe = st.selectbox("Timeframe", ["M5", "M15", "M30", "H1", "H4"], index=1)
    bars = st.number_input("Closed candles to request", min_value=21, max_value=1000, value=150, step=10)
    volume_threshold = st.slider(
        "Tick-volume spike threshold (× prior median)",
        min_value=1.5,
        max_value=5.0,
        value=2.0,
        step=0.1,
    )
    refresh_label = st.selectbox(
        "Automatic refresh interval",
        options=list(REFRESH_INTERVALS),
        index=0,
        help="1-second polling refreshes MT5 quotes and the currently forming candle.",
    )
    refresh_seconds = REFRESH_INTERVALS[refresh_label]
    sound_enabled = st.checkbox("Sound for M5 volume alerts", value=True)
    test_sound = st.button("Test sound")
    if test_sound:
        st.audio(generate_alert_sound(), format="audio/wav", autoplay=True)


def render_market_scan(
    symbols_text: str,
    timeframe: str,
    bars: int,
    volume_threshold: float,
    refresh_label: str,
) -> None:
    symbols = list(dict.fromkeys(symbol.strip().upper() for symbol in symbols_text.split(",") if symbol.strip()))
    if not symbols:
        st.error("Enter at least one broker symbol.")
        return

    st.caption(f"MT5 quote and candle refresh: {refresh_label} while this dashboard is open.")
    st.button("Scan market now", type="primary")

    try:
        with st.spinner("Connecting to MT5 and scanning symbols..."):
            results, histories = scan_market(
                symbols,
                timeframe,
                int(bars),
                float(volume_threshold),
            )
        st.session_state["scan_results"] = results
        st.session_state["scan_histories"] = histories
        st.session_state["scan_settings"] = {
            "timeframe": timeframe,
            "threshold": volume_threshold,
            "symbols": symbols,
        }
        st.session_state["last_scan_time"] = datetime.now(timezone.utc)
        st.session_state.pop("scan_error", None)
    except Exception as exc:
        st.session_state["scan_error"] = str(exc)

    if error := st.session_state.get("scan_error"):
        st.error(f"Market scan failed: {error}")

    results = st.session_state.get("scan_results", [])
    histories = st.session_state.get("scan_histories", {})
    settings = st.session_state.get("scan_settings")

    if not results:
        st.info("Waiting for the first successful scan.")
        return

    last_scan = st.session_state.get("last_scan_time")
    scan_time = last_scan.strftime("%Y-%m-%d %H:%M:%S UTC") if last_scan else "unknown"
    st.caption(
        f"Last successful scan: {scan_time} · {', '.join(settings['symbols'])} · "
        f"{settings['timeframe']} · threshold {settings['threshold']:.1f}×"
    )
    alerts = high_volume_alerts(results, settings["timeframe"])
    if alerts:
        alert_details = []
        for alert in alerts:
            candle_time = alert.get("time")
            candle_time_text = (
                candle_time.strftime("%H:%M UTC")
                if hasattr(candle_time, "strftime")
                else str(candle_time)
            )
            alert_details.append(
                f"{alert['symbol']}: {alert['event']} "
                f"({alert['volume_ratio']:.2f}× baseline, candle {candle_time_text})"
            )
        st.warning(
            "High tick-volume event on the M5 closed candle — " + " · ".join(alert_details),
            icon="🚨",
        )
        new_alerts, seen_alert_keys = new_alerts_once(
            alerts,
            st.session_state.get("seen_m5_alert_keys", set()),
        )
        st.session_state["seen_m5_alert_keys"] = seen_alert_keys
        if new_alerts and sound_enabled:
            st.audio(generate_alert_sound(), format="audio/wav", autoplay=True)

    columns = [
        "symbol",
        "status",
        "event",
        "volume_ratio",
        "tick_volume",
        "baseline_volume",
        "bid",
        "ask",
        "tick_time",
        "time",
        "close",
    ]
    table = [{key: result.get(key) for key in columns} for result in results]
    st.dataframe(
        table,
        width="stretch",
        hide_index=True,
        column_config={
            "volume_ratio": st.column_config.NumberColumn("Volume / baseline", format="%.2f×"),
            "baseline_volume": st.column_config.NumberColumn("Prior median volume", format="%.1f"),
            "bid": st.column_config.NumberColumn("Bid", format="%.5f"),
            "ask": st.column_config.NumberColumn("Ask", format="%.5f"),
            "tick_time": st.column_config.DatetimeColumn("MT5 tick time (UTC)", format="YYYY-MM-DD HH:mm:ss"),
            "close": st.column_config.NumberColumn("Last close", format="%.5f"),
            "time": st.column_config.DatetimeColumn("Closed candle time", format="YYYY-MM-DD HH:mm"),
        },
    )

    available_symbols = [symbol for symbol in histories]
    if available_symbols:
        selected = st.selectbox("Inspect symbol", available_symbols)
        history = histories[selected]
        selected_result = next(result for result in results if result["symbol"] == selected)
        bid, ask = st.columns(2)
        digits = selected_result.get("digits", 5)
        bid.metric(
            "MT5 Bid",
            f"{selected_result['bid']:.{digits}f}" if selected_result.get("bid") is not None else "Unavailable",
        )
        ask.metric(
            "MT5 Ask",
            f"{selected_result['ask']:.{digits}f}" if selected_result.get("ask") is not None else "Unavailable",
        )
        tick_time = selected_result.get("tick_time")
        if tick_time is not None:
            st.caption(f"Timestamp of selected symbol's latest MT5 tick: {tick_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        bid_value = selected_result.get("bid")
        ask_value = selected_result.get("ask")
        live_price = (bid_value + ask_value) / 2 if bid_value is not None and ask_value is not None else None
        figure = create_candlestick_figure(
            history,
            selected,
            settings["timeframe"],
            live_price=live_price,
        )
        st.plotly_chart(figure, width="stretch")


refresh_market_scan = st.fragment(
    run_every=timedelta(seconds=refresh_seconds)
)(render_market_scan)
refresh_market_scan(
    symbols_text,
    timeframe,
    int(bars),
    float(volume_threshold),
    refresh_label,
)

st.divider()
st.caption(
    "Forex has no single centralized volume tape. MT5 tick volume counts price updates "
    "from your broker; a spike may reflect activity, but does not identify a big player."
)
