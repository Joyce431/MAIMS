from flask import Blueprint, render_template, jsonify, request
from flask_login import login_required
from sqlalchemy import func
from .models import MarketPrice
from .extensions import db

bp = Blueprint("market", __name__, url_prefix="/market")


@bp.route("/")
@login_required
def index():
    # Latest price per (crop_name, location)
    latest = db.session.query(
        MarketPrice.crop_name,
        MarketPrice.crop_name_st,
        MarketPrice.location,
        func.max(MarketPrice.recorded_date).label("latest_date"),
    ).group_by(
        MarketPrice.crop_name,
        MarketPrice.crop_name_st,
        MarketPrice.location,
    ).all()

    price_rows = []
    for crop, crop_st, loc, latest_date in latest:
        p = MarketPrice.query.filter_by(
            crop_name=crop, location=loc, recorded_date=latest_date
        ).first()
        if p:
            price_rows.append(p)

    # Sort by crop name
    price_rows.sort(key=lambda p: p.crop_name)

    return render_template("market/index.html", prices=price_rows)


@bp.route("/history/<crop>")
@login_required
def history(crop):
    rows = MarketPrice.query.filter_by(crop_name=crop)\
        .order_by(MarketPrice.recorded_date.asc()).all()
    return render_template("market/history.html", crop=crop, rows=rows)


@bp.route("/api/prices")
@login_required
def api_prices():
    crop = request.args.get("crop")
    q = MarketPrice.query
    if crop:
        q = q.filter_by(crop_name=crop)
    rows = q.order_by(MarketPrice.recorded_date.desc()).limit(200).all()
    return jsonify([
        {
            "crop": r.crop_name,
            "crop_st": r.crop_name_st,
            "price": r.price_per_unit,
            "unit": r.unit,
            "location": r.location,
            "source": r.source,
            "date": r.recorded_date.isoformat(),
        }
        for r in rows
    ])