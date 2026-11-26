from datetime import datetime, timezone, timedelta
from hashlib import sha1
from ..extensions import db
from ..models import WeatherAlert


# ---------- Thresholds (based on Lesotho climatic norms) ----------
RAIN_WINDOW_MM_24H = 20.0     # ≥ 20 mm in any rolling 24h window
FROST_TEMP_C = 2.0
WIND_HIGH_KMH = 40.0
WIND_VERY_HIGH_KMH = 55.0


def _fp(alert_type: str, day) -> str:
    """Stable fingerprint so the same (type, day) never duplicates."""
    return sha1(f"{alert_type}:{day.isoformat()}".encode()).hexdigest()[:20]


def _advice(alert_type: str) -> str:
    return {
        "heavy_rain": (
            "Clear drainage channels, move seedlings to higher ground, "
            "and avoid applying fertiliser before the rain."
        ),
        "frost": (
            "Cover sensitive crops overnight with cloth or mulch, "
            "and water soil in the afternoon to retain heat."
        ),
        "wind": (
            "Stake tall crops, secure shade nets and greenhouse covers, "
            "and postpone spraying."
        ),
        "drought": (
            "Reduce irrigation to essential crops, mulch to retain moisture, "
            "and plan for supplementary water."
        ),
    }.get(alert_type, "Follow local extension advice.")


def _make(alert_type, severity, description, starts_at):
    return {
        "alert_type": alert_type,
        "severity": severity,
        "description": description,
        "advice": _advice(alert_type),
        "starts_at": starts_at,
        "ends_at": starts_at + timedelta(days=1),
        "source": "Open-Meteo (ECMWF)",
        "fingerprint": _fp(alert_type, starts_at.date()),
        "is_active": True,
    }


def generate_and_persist(hourly: list[dict], lead_hours: int = 48) -> int:
    """
    Detect dangerous conditions within the next `lead_hours` hours.
    Returns the number of alerts processed (created or updated).

    Uses a rolling 24-hour window for rain so storms that straddle
    midnight are not split into two sub-threshold day groups.
    """
    now = datetime.now(timezone.utc)
    max_time = now + timedelta(hours=lead_hours)

    future = [
        h for h in hourly
        if h.get("time") and now <= h["time"] <= max_time
    ]
    if not future:
        # Nothing in the lead window — deactivate stale alerts, return 0
        cutoff = now - timedelta(hours=24)
        WeatherAlert.query.filter(
            WeatherAlert.starts_at < cutoff
        ).update({"is_active": False})
        db.session.commit()
        return 0

    alerts = []

    # ---------- Heavy rain — rolling 24-hour window ----------
    for i, h in enumerate(future):
        window = future[i:i + 24]
        total = sum((x.get("rain_mm") or 0) for x in window)
        if total >= RAIN_WINDOW_MM_24H:
            alerts.append(_make(
                "heavy_rain",
                "high" if total >= 40 else "medium",
                (
                    f"Heavy rainfall expected around "
                    f"{h['time'].strftime('%Y-%m-%d %H:%M')} UTC "
                    f"(~{total:.0f} mm in 24h)."
                ),
                h["time"],
            ))
            break          # one alert per storm

    # ---------- Frost — earliest qualifying hour ----------
    for h in future:
        if h["temp_c"] <= FROST_TEMP_C:
            alerts.append(_make(
                "frost", "high",
                f"Frost risk on {h['time'].date()} "
                f"(min {h['temp_c']:.1f}°C).",
                h["time"],
            ))
            break

    # ---------- Strong wind — earliest qualifying hour ----------
    for h in future:
        w = h.get("wind_kmh") or 0
        if w >= WIND_HIGH_KMH:
            alerts.append(_make(
                "wind",
                "high" if w >= WIND_VERY_HIGH_KMH else "medium",
                f"Strong winds on {h['time'].date()} "
                f"(up to {w:.0f} km/h).",
                h["time"],
            ))
            break

    # ---------- Persist with dedupe by fingerprint ----------
    for a in alerts:
        existing = WeatherAlert.query.filter_by(
            fingerprint=a["fingerprint"]
        ).first()
        if existing:
            existing.severity = a["severity"]
            existing.description = a["description"]
            existing.starts_at = a["starts_at"]
            existing.ends_at = a["ends_at"]
            existing.is_active = True
        else:
            db.session.add(WeatherAlert(**a))

    # ---------- Deactivate alerts older than 24h ----------
    cutoff = now - timedelta(hours=24)
    WeatherAlert.query.filter(
        WeatherAlert.starts_at < cutoff
    ).update({"is_active": False})

    db.session.commit()
    return len(alerts)