from flask import Blueprint, jsonify, request, current_app
from flask_login import login_required, current_user
from .models import WeatherAlert, MarketPrice, Listing, IrrigationDevice
from .extensions import db


bp = Blueprint("api", __name__, url_prefix="/api")

# ... existing code ...

@bp.route("/set-language", methods=["POST"])
@login_required
def set_language():
    data = request.get_json(silent=True) or {}
    lang = data.get("language")
    if lang in ("st", "en"):
        session["language"] = lang
        return jsonify({"status": "ok", "language": lang})
    return jsonify({"error": "invalid language"}), 400


@bp.route("/health")
def health():
    return jsonify({"status": "ok", "service": "maims"})


@bp.route("/me")
@login_required
def me():
    return jsonify({
        "id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "role": current_user.role,
        "language": current_user.language,
        "village": current_user.village,
    })


@bp.route("/summary")
@login_required
def summary():
    """Single endpoint for dashboard PWA to fetch everything at once."""
    alerts = WeatherAlert.query.filter_by(is_active=True)\
        .order_by(WeatherAlert.starts_at).all()
    prices = MarketPrice.query\
        .order_by(MarketPrice.recorded_date.desc()).limit(5).all()
    listings = Listing.query.filter_by(user_id=current_user.id, is_active=True)\
        .order_by(Listing.created_at.desc()).limit(3).all()
    devices = IrrigationDevice.query.filter_by(user_id=current_user.id).all()

    return jsonify({
        "alerts": [
            {"type": a.alert_type, "severity": a.severity,
             "description": a.description, "starts_at": a.starts_at.isoformat()}
            for a in alerts
        ],
        "prices": [
            {"crop": p.crop_name, "price": p.price_per_unit, "unit": p.unit,
             "location": p.location, "date": p.recorded_date.isoformat()}
            for p in prices
        ],
        "my_listings": [
            {"id": l.id, "title": l.title, "price": l.price}
            for l in listings
        ],
        "devices": [
            {"id": d.id, "name": d.device_name, "moisture": d.last_moisture,
             "threshold": d.threshold, "valve_open": d.valve_open,
             "is_offline": d.is_offline}
            for d in devices
        ],
    })