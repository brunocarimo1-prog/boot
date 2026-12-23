"""Sound generation and one-time handling for market alerts."""

from __future__ import annotations

import io
import math
import struct
import wave


def new_alerts_once(alerts: list[dict], seen_keys: set[str]) -> tuple[list[dict], set[str]]:
    """Return alert events not previously seen and the updated key set."""
    updated_keys = set(seen_keys)
    new_alerts = []
    for alert in alerts:
        candle_time = alert.get("time")
        time_key = candle_time.isoformat() if hasattr(candle_time, "isoformat") else str(candle_time)
        key = f"{alert.get('symbol', '')}|{time_key}|{alert.get('event', '')}"
        if key not in updated_keys:
            new_alerts.append(alert)
            updated_keys.add(key)
    return new_alerts, updated_keys


def generate_alert_sound(sample_rate: int = 22050) -> bytes:
    """Generate a short two-tone WAV alert without external audio assets."""
    tones = ((740, 0.13), (988, 0.18))
    samples = []
    for frequency, duration in tones:
        count = int(sample_rate * duration)
        for index in range(count):
            envelope = min(1.0, index / (sample_rate * 0.01), (count - index) / (sample_rate * 0.02))
            sample = int(11000 * max(0.0, envelope) * math.sin(2 * math.pi * frequency * index / sample_rate))
            samples.append(struct.pack("<h", sample))
        samples.extend([b"\x00\x00"] * int(sample_rate * 0.06))

    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"".join(samples))
    return output.getvalue()
