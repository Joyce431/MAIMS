import os
from flask import Flask, send_from_directory
from .config import Config
from .extensions import db, login_manager, csrf, limiter, mail

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    mail.init_app(app)     # <-- EMAIL SETUP ADDED HERE

    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"

   # Register ALL blueprints (including admin) INSIDE create_app
    from . import (auth, main, disease, weather, irrigation,
                   market, marketplace, calculator, questions, api, admin)
    for bp in (auth.bp, main.bp, disease.bp, weather.bp, irrigation.bp,
               market.bp, marketplace.bp, calculator.bp, questions.bp,
               api.bp, admin.bp):
        app.register_blueprint(bp)

    # MQTT broker (no-op when MQTT_HOST is empty)
    from .services.mqtt_client import broker
    broker.init_app(app)

    # Background scheduler (skipped in tests)
    if not app.config.get("TESTING"):
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            scheduler = BackgroundScheduler(daemon=True)
            scheduler.add_job(_weather_job, "interval", minutes=30, args=[app])
            scheduler.add_job(_stale_job, "interval", minutes=2, args=[app])
            scheduler.start()
        except Exception as e:
            app.logger.warning("Scheduler not started: %s", e)

    # --- PWA Routes (Serves manifest and service worker at root) ---
    @app.route('/manifest.json')
    def manifest():
        return send_from_directory('static', 'manifest.json')

    @app.route('/sw.js')
    def service_worker():
        return send_from_directory('static', 'sw.js', mimetype='application/javascript')
    # ---------------------------------------------------------------

    with app.app_context():
        db.create_all()

    return app


def _weather_job(app):
    with app.app_context():
        try:
            from .services.weather_service import fetch_hourly
            from .services.alert_engine import generate_and_persist
            from .services.email_alert import send_weather_alerts_to_users
            from .models import WeatherAlert

            before = WeatherAlert.query.count()

            hourly = fetch_hourly(
                app.config["WEATHER_LAT"], app.config["WEATHER_LON"]
            )
            generate_and_persist(hourly, app.config["ALERT_LEAD_HOURS"])

            new_alerts = WeatherAlert.query.filter_by(is_active=True).all()
            if len(new_alerts) > before:
                send_weather_alerts_to_users(new_alerts)

            app.logger.info("Weather job done — %s alerts active.", len(new_alerts))
        except Exception as e:
            app.logger.exception("Weather job failed: %s", e)


def _stale_job(app):
    try:
        from .services.mqtt_client import broker
        broker.mark_stale_devices_offline()
    except Exception:
        pass