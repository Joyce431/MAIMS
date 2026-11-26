import requests
from datetime import datetime, timezone

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"

def fetch_hourly(lat: float, lon: float, hours: int = 48) -> list[dict]:
    """Return real hourly forecast (used for alerts)."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,precipitation,wind_speed_10m,relative_humidity_2m",
        "forecast_days": 3,
        "timezone": "Africa/Maseru",
    }
    r = requests.get(OPEN_METEO, params=params, timeout=15)
    r.raise_for_status()
    data = r.json()["hourly"]

    out = []
    for t, temp, rain, wind, rh in zip(
        data["time"], data["temperature_2m"], data["precipitation"],
        data["wind_speed_10m"], data["relative_humidity_2m"],
    ):
        # Attach UTC so it compares correctly with datetime.now(timezone.utc) in alert_engine
        dt = datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
        out.append({
            "time": dt,
            "temp_c": temp if temp is not None else 0,
            "rain_mm": rain if rain is not None else 0,
            "wind_kmh": wind if wind is not None else 0,
            "humidity": rh if rh is not None else 0,
        })
    return out[:hours]

def fetch_daily(lat: float, lon: float) -> list[dict]:
    """Return daily forecast for the UI (Today, Tomorrow, etc)."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
        "timezone": "Africa/Maseru",
        "forecast_days": 4,
    }
    r = requests.get(OPEN_METEO, params=params, timeout=15)
    r.raise_for_status()
    data = r.json()["daily"]

    out = []
    for i in range(len(data["time"])):
        out.append({
            "date": datetime.fromisoformat(data["time"][i]).date(),
            "code": data["weather_code"][i],
            "temp_max": data["temperature_2m_max"][i],
            "temp_min": data["temperature_2m_min"][i],
            "rain_mm": data["precipitation_sum"][i],
            "wind_kmh": data["wind_speed_10m_max"][i],
        })
    return out