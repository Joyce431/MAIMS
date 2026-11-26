import os
import uuid
from flask import (Blueprint, render_template, request, redirect, url_for,
                   flash, abort, current_app)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from PIL import Image, UnidentifiedImageError
from .extensions import db, limiter
from .models import Listing

bp = Blueprint("marketplace", __name__, url_prefix="/marketplace")


@bp.route("/")
@login_required
def index():
    listings = Listing.query.filter_by(is_active=True)\
        .order_by(Listing.created_at.desc()).limit(100).all()
    return render_template("marketplace/index.html", listings=listings)


@bp.route("/new", methods=["POST"])
@login_required
@limiter.limit("10 per hour", methods=["POST"])
def create():
    title = request.form.get("title", "").strip()
    if len(title) < 5:
        flash("Title must be at least 5 characters.", "danger")
        return redirect(url_for("marketplace.index"))

    try:
        quantity = float(request.form.get("quantity", 0))
        price = float(request.form.get("price", 0))
    except ValueError:
        flash("Quantity and price must be numbers.", "danger")
        return redirect(url_for("marketplace.index"))

    if quantity <= 0 or price <= 0:
        flash("Quantity and price must be positive.", "danger")
        return redirect(url_for("marketplace.index"))

    image_path = None
    f = request.files.get("image")
    if f and f.filename:
        ext = f.filename.rsplit(".", 1)[-1].lower()
        if ext in current_app.config["ALLOWED_EXTENSIONS"]:
            fname = f"listing_{uuid.uuid4().hex}.{ext}"
            path = os.path.join(current_app.config["UPLOAD_FOLDER"], fname)
            f.save(path)
            try:
                Image.open(path).verify()
                image_path = fname
            except UnidentifiedImageError:
                os.remove(path)

    listing = Listing(
        user_id=current_user.id,
        title=title,
        description=request.form.get("description", "").strip() or None,
        quantity=quantity,
        unit=request.form.get("unit", "kg"),
        price=price,
        location=request.form.get("location", "").strip() or "Unknown",
        contact_phone=request.form.get("contact_phone", "").strip() or "Not provided",
        image_path=image_path,
    )
    db.session.add(listing)
    db.session.commit()
    flash("Listing posted.", "success")
    return redirect(url_for("marketplace.index"))


@bp.route("/<int:listing_id>")
@login_required
def detail(listing_id):
    listing = db.session.get(Listing, listing_id) or abort(404)
    return render_template("marketplace/detail.html", listing=listing)


@bp.route("/<int:listing_id>/close", methods=["POST"])
@login_required
def close(listing_id):
    listing = db.session.get(Listing, listing_id) or abort(404)
    if listing.user_id != current_user.id and current_user.role != "admin":
        abort(403)
    listing.is_active = False
    db.session.commit()
    flash("Listing closed.", "info")
    return redirect(url_for("marketplace.index"))