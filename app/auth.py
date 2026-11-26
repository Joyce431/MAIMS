from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, login_required
from .extensions import db, limiter
from .models import User
from .config import Config

bp = Blueprint("auth", __name__, url_prefix="/auth")


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("10 per hour", methods=["POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip().lower()
        password = request.form["password"]

        if User.query.filter_by(username=username).first():
            flash("Username already taken.", "danger")
            return redirect(url_for("auth.register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
            return redirect(url_for("auth.register"))

        u = User(
            username=username,
            email=request.form.get("email", "").strip() or None,
            full_name=request.form["full_name"].strip(),
            phone=request.form.get("phone", "").strip() or None,
            village=request.form.get("village", "").strip() or None,
            language=request.form.get("language", "st"),
        )
        u.set_password(password)
        db.session.add(u)
        db.session.commit()

        # Save the language they chose at registration so it persists on first login
        session["language"] = u.language

        flash("Account created. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html")


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit(Config.LOGIN_LIMIT, methods=["POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(
            username=request.form["username"].strip().lower()
        ).first()

        if u and u.check_password(request.form["password"]):
            login_user(u, remember=False)
            session.permanent = True

            # FIX: read the language the user picked on the login form
            chosen_lang = request.form.get("language")
            if chosen_lang in ("st", "en"):
                session["language"] = chosen_lang
                # Optionally persist the choice so it survives logout
                if u.language != chosen_lang:
                    u.language = chosen_lang
                    db.session.commit()
            else:
                # Fallback to their saved preference
                session["language"] = u.language or "st"

            return redirect(request.args.get("next") or url_for("main.dashboard"))

        flash("Invalid credentials.", "danger")
    return render_template("auth/login.html")


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.index"))