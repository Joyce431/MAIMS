from flask import Blueprint, render_template, jsonify, current_app, make_response
from flask_login import login_required
from .extensions import db
from .models import WeatherAlert
from .services.weather_service import fetch_hourly, fetch_daily
from .services.alert_engine import generate_and_persist

bp = Blueprint("weather", __name__, url_prefix="/weather")


@bp.route("/")
@login_required
def index():
    try:
        hourly = fetch_hourly(
            current_app.config["WEATHER_LAT"],
            current_app.config["WEATHER_LON"],
            hours=48,
        )
        daily = fetch_daily(
            current_app.config["WEATHER_LAT"],
            current_app.config["WEATHER_LON"]
        )
        generate_and_persist(hourly, current_app.config["ALERT_LEAD_HOURS"])
        error = None
    except Exception as e:
        current_app.logger.exception("Weather fetch failed")
        hourly = []
        daily = []
        error = f"Could not fetch live weather: {e}"

    alerts = WeatherAlert.query.filter_by(is_active=True)\
        .order_by(WeatherAlert.starts_at).all()

    # Render the template
    response = make_response(render_template(
        "weather/index.html",
        alerts=alerts,
        hourly=hourly,
        daily=daily,
        error=error,
        lead_hours=current_app.config["ALERT_LEAD_HOURS"],
    ))

    # Force the browser to never cache this page
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"

    return response


@bp.route("/api/alerts")
@login_required
def api_alerts():
    rows = WeatherAlert.query.filter_by(is_active=True)\
        .order_by(WeatherAlert.starts_at).all()
    return jsonify([
        {
            "id": a.id,
            "type": a.alert_type,
            "severity": a.severity,
            "description": a.description,
            "advice": a.advice,
            "starts_at": a.starts_at.isoformat() if a.starts_at else None,
            "source": a.source,
        }
        for a in rows
    ])