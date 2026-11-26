import json
import os
from flask import Blueprint, render_template, request, current_app
from flask_login import login_required, current_user
from .extensions import db
from .models import CalculatorRecord

bp = Blueprint("calculator", __name__, url_prefix="/calculator")


def _rates():
    path = os.path.join(
        current_app.root_path, "..", "data", "crop_rates.json"
    )
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    rates = _rates()
    result = None
    if request.method == "POST":
        crop = request.form["crop"]
        length = float(request.form["length"])
        width = float(request.form["width"])
        area_ha = (length * width) / 10000
        r = rates[crop]
        seed = round(area_ha * r["seed_kg_ha"], 2)
        fert = round(area_ha * r["fert_kg_ha"], 2)

        db.session.add(CalculatorRecord(
            user_id=current_user.id,
            field_length=length,
            field_width=width,
            crop_type=crop,
            seed_kg=seed,
            fertiliser_kg=fert,
        ))
        db.session.commit()

        result = {
            "area_ha": round(area_ha, 4),
            "seed_kg": seed,
            "fert_kg": fert,
            "crop": r["label"],
        }
    return render_template("calculator/index.html", rates=rates, result=result)