from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from mt5_feed import scan_market


DEFAULT_SYMBOLS = "EURUSD, GBPUSD, USDJPY, USDCHF, USDCAD, AUDUSD, NZDUSD"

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
    scan_clicked = st.button("Scan market", type="primary", use_container_width=True)

if scan_clicked:
    symbols = list(dict.fromkeys(symbol.strip().upper() for symbol in symbols_text.split(",") if symbol.strip()))
    if not symbols:
        st.error("Enter at least one broker symbol.")
    else:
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
        except Exception as exc:
            st.error(str(exc))

results = st.session_state.get("scan_results", [])
histories = st.session_state.get("scan_histories", {})
settings = st.session_state.get("scan_settings")

if not results:
    st.info("Configure your symbols and scan to see activity.")
else:
    st.caption(
        f"Last scan: {', '.join(settings['symbols'])} · {settings['timeframe']} · "
        f"threshold {settings['threshold']:.1f}×"
    )
    columns = [
        "symbol",
        "status",
        "event",
        "volume_ratio",
        "tick_volume",
        "baseline_volume",
        "time",
        "close",
    ]
    table = [{key: result.get(key) for key in columns} for result in results]
    st.dataframe(
        table,
        use_container_width=True,
        hide_index=True,
        column_config={
            "volume_ratio": st.column_config.NumberColumn("Volume / baseline", format="%.2f×"),
            "baseline_volume": st.column_config.NumberColumn("Prior median volume", format="%.1f"),
            "close": st.column_config.NumberColumn("Last close", format="%.5f"),
            "time": st.column_config.DatetimeColumn("Closed candle time", format="YYYY-MM-DD HH:mm"),
        },
    )

    available_symbols = [symbol for symbol in histories]
    if available_symbols:
        selected = st.selectbox("Inspect symbol", available_symbols)
        history = histories[selected]
        figure = go.Figure(
            data=[
                go.Candlestick(
                    x=history["time"],
                    open=history["open"],
                    high=history["high"],
                    low=history["low"],
                    close=history["close"],
                    name=selected,
                )
            ]
        )
        figure.update_layout(
            title=f"{selected} · {settings['timeframe']} · closed candles",
            xaxis_title="UTC time",
            yaxis_title="Price",
            template="plotly_dark",
            height=500,
            xaxis_rangeslider_visible=False,
        )
        st.plotly_chart(figure, use_container_width=True)

st.divider()
st.caption(
    "Forex has no single centralized volume tape. MT5 tick volume counts price updates "
    "from your broker; a spike may reflect activity, but does not identify a big player."
)
