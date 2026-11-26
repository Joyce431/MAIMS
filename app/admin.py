from functools import wraps
from datetime import datetime, timezone, date
from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, abort)
from flask_login import login_required, current_user
from .extensions import db
from .models import (User, DiseaseReport, MarketPrice, Listing,
                     Question, WeatherAlert, IrrigationDevice)

bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(f):
    @wraps(f)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return f(*args, **kwargs)
    return wrapper


# =========================================================
# Dashboard
# =========================================================
@bp.route("/")
@admin_required
def dashboard():
    stats = {
        "users":         User.query.count(),
        "farmers":       User.query.filter_by(role="farmer").count(),
        "experts":       User.query.filter_by(role="expert").count(),
        "disease_reports": DiseaseReport.query.count(),
        "needs_expert":  DiseaseReport.query.filter_by(needs_expert=True, reviewed_at=None).count(),
        "market_prices": MarketPrice.query.count(),
        "listings":      Listing.query.filter_by(is_active=True).count(),
        "questions":     Question.query.count(),
        "open_questions": Question.query.filter(Question.answer.is_(None)).count(),
        "devices":       IrrigationDevice.query.count(),
        "active_alerts": WeatherAlert.query.filter_by(is_active=True).count(),
    }
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    pending_reviews = DiseaseReport.query.filter_by(needs_expert=True, reviewed_at=None)\
        .order_by(DiseaseReport.created_at.desc()).limit(5).all()
    open_questions = Question.query.filter(Question.answer.is_(None))\
        .order_by(Question.created_at.desc()).limit(5).all()
    return render_template("admin/dashboard.html",
                           stats=stats,
                           recent_users=recent_users,
                           pending_reviews=pending_reviews,
                           open_questions=open_questions)


# =========================================================
# Users
# =========================================================
@bp.route("/users")
@admin_required
def users():
    role = request.args.get("role")
    q = User.query
    if role in ("farmer", "expert", "admin"):
        q = q.filter_by(role=role)
    all_users = q.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=all_users, filter_role=role)


@bp.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def change_role(user_id):
    u = db.session.get(User, user_id) or abort(404)
    if u.id == current_user.id:
        flash("You cannot change your own role.", "danger")
        return redirect(url_for("admin.users"))
    new_role = request.form.get("role")
    if new_role not in ("farmer", "expert", "admin"):
        flash("Invalid role.", "danger")
        return redirect(url_for("admin.users"))
    u.role = new_role
    u.is_verified = (new_role in ("expert", "admin"))
    db.session.commit()
    flash(f"{u.full_name} is now {new_role}.", "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    u = db.session.get(User, user_id) or abort(404)
    if u.id == current_user.id:
        flash("You cannot delete your own account.", "danger")
        return redirect(url_for("admin.users"))
    db.session.delete(u)
    db.session.commit()
    flash(f"User {u.username} deleted.", "info")
    return redirect(url_for("admin.users"))


# =========================================================
# Market Prices
# =========================================================
@bp.route("/prices", methods=["GET", "POST"])
@admin_required
def prices():
    if request.method == "POST":
        try:
            price = MarketPrice(
                crop_name=request.form["crop_name"].strip(),
                crop_name_st=request.form.get("crop_name_st", "").strip() or None,
                price_per_unit=float(request.form["price_per_unit"]),
                unit=request.form["unit"],
                location=request.form["location"].strip(),
                source=request.form["source"].strip(),
                recorded_date=date.today(),
            )
            db.session.add(price)
            db.session.commit()
            flash("Price record added.", "success")
        except (KeyError, ValueError) as e:
            flash(f"Invalid input: {e}", "danger")
        return redirect(url_for("admin.prices"))

    recent = MarketPrice.query.order_by(MarketPrice.recorded_date.desc())\
        .limit(50).all()
    return render_template("admin/prices.html", prices=recent)


@bp.route("/prices/<int:price_id>/delete", methods=["POST"])
@admin_required
def delete_price(price_id):
    p = db.session.get(MarketPrice, price_id) or abort(404)
    db.session.delete(p)
    db.session.commit()
    flash("Price deleted.", "info")
    return redirect(url_for("admin.prices"))


# =========================================================
# Disease Reports — Expert queue
# =========================================================
@bp.route("/disease")
@admin_required
def disease_reports():
    filter_type = request.args.get("filter", "all")
    q = DiseaseReport.query
    if filter_type == "pending":
        q = q.filter_by(needs_expert=True, reviewed_at=None)
    elif filter_type == "reviewed":
        q = q.filter(DiseaseReport.reviewed_at.isnot(None))
    reports = q.order_by(DiseaseReport.created_at.desc()).limit(100).all()
    return render_template("admin/disease.html",
                           reports=reports,
                           filter=filter_type)


@bp.route("/disease/<int:report_id>/review", methods=["POST"])
@admin_required
def review_disease(report_id):
    r = db.session.get(DiseaseReport, report_id) or abort(404)
    r.expert_notes = request.form.get("notes", "").strip()
    r.reviewed_by = current_user.id
    r.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()
    flash("Report reviewed.", "success")
    return redirect(url_for("admin.disease_reports"))


# =========================================================
# Questions — Expert queue
# =========================================================
@bp.route("/questions")
@admin_required
def questions():
    open_only = request.args.get("filter") == "open"
    q = Question.query
    if open_only:
        q = q.filter(Question.answer.is_(None))
    all_questions = q.order_by(Question.created_at.desc()).limit(100).all()
    return render_template("admin/questions.html",
                           questions=all_questions,
                           filter=("open" if open_only else "all"))


# =========================================================
# Weather Alerts — deactivate manually
# =========================================================
@bp.route("/alerts")
@admin_required
def alerts():
    all_alerts = WeatherAlert.query.order_by(WeatherAlert.starts_at.desc())\
        .limit(100).all()
    return render_template("admin/alerts.html", alerts=all_alerts)


@bp.route("/alerts/<int:alert_id>/deactivate", methods=["POST"])
@admin_required
def deactivate_alert(alert_id):
    a = db.session.get(WeatherAlert, alert_id) or abort(404)
    a.is_active = False
    db.session.commit()
    flash("Alert deactivated.", "info")
    return redirect(url_for("admin.alerts"))

# =========================================================
# SMS Test (admin only)
# =========================================================
@bp.route("/sms-test", methods=["GET", "POST"])
@admin_required
def sms_test():
    from .services.sms_alert import send_sms
    result = None
    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        message = request.form.get("message", "").strip()
        if phone and message:
            result = send_sms(phone, message)
    return render_template("admin/sms_test.html", result=result)