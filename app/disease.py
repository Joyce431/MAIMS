import os
import uuid
from datetime import datetime, timezone
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    current_app, abort, send_from_directory, flash
)
from flask_login import login_required, current_user
from PIL import Image, UnidentifiedImageError
from .extensions import db, limiter
from .models import DiseaseReport
from .config import Config

bp = Blueprint("disease", __name__, url_prefix="/disease")

_predictor_instance = None


def predictor():
    global _predictor_instance
    if _predictor_instance is None:
        from .ml.predictor import DiseasePredictor
        _predictor_instance = DiseasePredictor(
            current_app.config["DISEASE_MODEL_PATH"],
            os.path.join(
                current_app.root_path, "..", "data", "disease_classes.json"
            ),
        )
    return _predictor_instance


@bp.route("/", methods=["GET", "POST"])
@login_required
@limiter.limit(Config.DISEASE_LIMIT, methods=["POST"])
def index():
    if request.method == "POST":
        f = request.files.get("crop_image")
        if not f or not f.filename:
            flash("Please select a photo to upload.", "warning")
            return redirect(url_for("disease.index"))

        ext = f.filename.rsplit(".", 1)[-1].lower()
        if ext not in current_app.config["ALLOWED_EXTENSIONS"]:
            flash("Invalid file type. Please upload a JPG or PNG.", "danger")
            return redirect(url_for("disease.index"))

        filename = f"{uuid.uuid4().hex}.{ext}"
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
        f.save(path)

        try:
            img = Image.open(path)
            img.load()
        except UnidentifiedImageError:
            os.remove(path)
            flash("Invalid image file.", "danger")
            return redirect(url_for("disease.index"))

        results = predictor().predict(img, top_k=5)
        
        # --- THE FIX: Catch the Gatekeeper rejection ---
        if results[0].get("error"):
            os.remove(path) # Delete the non-plant photo
            flash(results[0]["error"], "danger")
            return redirect(url_for("disease.index"))

        # If it passed the gatekeeper, save the report
        top = results[0]
        conf = top["score"]
        needs_expert = conf < current_app.config["DISEASE_CONFIDENCE_THRESHOLD"]

        report = DiseaseReport(
            user_id=current_user.id,
            image_path=filename,
            crop_type=request.form.get("crop_type", "").strip() or None,
            top_label=top["label"],
            category=top["category"],
            confidence=round(conf, 3),
            all_scores=results,
            needs_expert=needs_expert,
        )
        db.session.add(report)
        db.session.commit()
        return redirect(url_for("disease.result", report_id=report.id))

    return render_template("disease/upload.html")


@bp.route("/<int:report_id>")
@login_required
def result(report_id):
    report = db.session.get(DiseaseReport, report_id) or abort(404)
    if report.user_id != current_user.id and current_user.role not in ("expert", "admin"):
        abort(403)
    return render_template("disease/result.html", report=report)


@bp.route("/<int:report_id>/review", methods=["POST"])
@login_required
def review(report_id):
    if current_user.role not in ("expert", "admin"):
        abort(403)
    report = db.session.get(DiseaseReport, report_id) or abort(404)
    report.expert_notes = request.form.get("notes", "").strip()
    report.reviewed_by = current_user.id
    report.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()
    return redirect(url_for("disease.result", report_id=report_id))


@bp.route("/uploads/<filename>")
@login_required
def uploaded_file(filename):
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)