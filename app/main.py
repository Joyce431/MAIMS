from flask import Blueprint, render_template, session
from flask_login import login_required, current_user
from .extensions import db
from .models import WeatherAlert, MarketPrice, Listing, Question, IrrigationDevice

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    return render_template("main/index.html")


@bp.route("/dashboard")
@login_required
def dashboard():
    print("\n" + "=" * 70)
    print("DASHBOARD ROUTE HIT")
    print("session['language'] :", repr(session.get("language")))
    print("session keys        :", list(session.keys()))
    print("=" * 70 + "\n")

    alerts = WeatherAlert.query.filter_by(is_active=True)\
        .order_by(WeatherAlert.starts_at).limit(3).all()
    recent_prices = MarketPrice.query\
        .order_by(MarketPrice.recorded_date.desc()).limit(5).all()
    my_listings = Listing.query.filter_by(user_id=current_user.id, is_active=True)\
        .order_by(Listing.created_at.desc()).limit(3).all()
    recent_questions = Question.query.filter(Question.answer.is_(None))\
        .order_by(Question.created_at.desc()).limit(3).all()
    devices = IrrigationDevice.query.filter_by(user_id=current_user.id).all()

    return render_template(
        "main/dashboard.html",
        alerts=alerts,
        prices=recent_prices,
        listings=my_listings,
        questions=recent_questions,
        devices=devices,
    )


@bp.route("/offline")
def offline():
    return render_template("main/offline.html")