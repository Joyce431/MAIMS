from datetime import datetime, timezone, timedelta
from app.services.alert_engine import generate_and_persist
from app.models import WeatherAlert


def _hourly(start, temps, rains, winds):
    return [
        {
            "time": start + timedelta(hours=i),
            "temp_c": temps[i],
            "rain_mm": rains[i],
            "wind_kmh": winds[i],
            "humidity": 60,
        }
        for i in range(len(temps))
    ]


def test_heavy_rain_alert_generated(app):
    with app.app_context():
        start = datetime.now(timezone.utc)
        hourly = _hourly(
            start,
            temps=[20] * 24,
            rains=[0] * 12 + [5] * 6 + [0] * 6,
            winds=[10] * 24,
        )
        n = generate_and_persist(hourly, lead_hours=48)
        assert n >= 1
        alerts = WeatherAlert.query.all()
        assert any(a.alert_type == "heavy_rain" for a in alerts)


def test_frost_alert_generated(app):
    with app.app_context():
        start = datetime.now(timezone.utc)
        hourly = _hourly(
            start,
            temps=[15, 10, 2, 1, -1, 3] + [15] * 18,
            rains=[0] * 24,
            winds=[5] * 24,
        )
        generate_and_persist(hourly, lead_hours=48)
        assert WeatherAlert.query.filter_by(alert_type="frost").count() >= 1


def test_no_alert_for_benign_weather(app):
    with app.app_context():
        start = datetime.now(timezone.utc)
        hourly = _hourly(
            start,
            temps=[18] * 24,
            rains=[0] * 24,
            winds=[5] * 24,
        )
        generate_and_persist(hourly, lead_hours=48)
        assert WeatherAlert.query.count() == 0


def test_alerts_dedupe(app):
    with app.app_context():
        start = datetime.now(timezone.utc)
        hourly = _hourly(
            start,
            temps=[15] * 24,
            rains=[0] * 12 + [6] * 6 + [0] * 6,
            winds=[5] * 24,
        )
        generate_and_persist(hourly, lead_hours=48)
        generate_and_persist(hourly, lead_hours=48)
        assert WeatherAlert.query.filter_by(alert_type="heavy_rain").count() == 1


def test_alerts_outside_48h_ignored(app):
    with app.app_context():
        start = datetime.now(timezone.utc) + timedelta(hours=80)
        hourly = _hourly(
            start,
            temps=[20] * 24,
            rains=[30] * 24,
            winds=[5] * 24,
        )
        generate_and_persist(hourly, lead_hours=48)
        assert WeatherAlert.query.count() == 0