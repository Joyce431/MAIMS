from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from datetime import datetime, timezone
from .extensions import db
from .models import Question

bp = Blueprint("questions", __name__, url_prefix="/questions")


@bp.route("/")
@login_required
def index():
    filter_type = request.args.get("filter", "all")
    q = Question.query
    if filter_type == "unanswered":
        q = q.filter(Question.answer.is_(None))
    elif filter_type == "mine":
        q = q.filter(Question.user_id == current_user.id)
    questions = q.order_by(Question.created_at.desc()).limit(100).all()
    return render_template("questions/index.html", questions=questions, filter=filter_type)


@bp.route("/ask", methods=["POST"])
@login_required
def ask():
    text = request.form.get("question", "").strip()
    if len(text) < 10:
        flash("Question must be at least 10 characters.", "danger")
        return redirect(url_for("questions.index"))
    q = Question(user_id=current_user.id, question=text)
    db.session.add(q)
    db.session.commit()
    flash("Question submitted.", "success")
    return redirect(url_for("questions.index"))


@bp.route("/<int:qid>/answer", methods=["POST"])
@login_required
def answer(qid):
    if current_user.role not in ("expert", "admin"):
        abort(403)
    q = db.session.get(Question, qid) or abort(404)
    answer_text = request.form.get("answer", "").strip()
    if len(answer_text) < 5:
        flash("Answer too short.", "danger")
        return redirect(url_for("questions.index"))
    q.answer = answer_text
    q.answered_by = current_user.id
    q.answered_at = datetime.now(timezone.utc)
    db.session.commit()
    flash("Answer posted.", "success")
    return redirect(url_for("questions.index"))