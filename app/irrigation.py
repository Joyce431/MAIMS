from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, abort
from flask_login import login_required, current_user
from datetime import datetime, timezone, timedelta
import secrets
from .extensions import db
from .models import IrrigationDevice, IrrigationLog
from .services.mqtt_client import broker

bp = Blueprint("irrigation", __name__, url_prefix="/irrigation")


@bp.route("/")
@login_required
def index():
    devices = IrrigationDevice.query.filter_by(user_id=current_user.id)\
        .order_by(IrrigationDevice.created_at.desc()).all()
    logs = []
    if devices:
        ids = [d.id for d in devices]
        logs = IrrigationLog.query.filter(IrrigationLog.device_id.in_(ids))\
            .order_by(IrrigationLog.created_at.desc()).limit(20).all()
    return render_template("irrigation/index.html", devices=devices, logs=logs)


@bp.route("/add", methods=["POST"])
@login_required
def add():
    name = request.form.get("device_name", "").strip()
    field = request.form.get("field_name", "").strip()
    
    if not name:
        flash("System name required.", "danger")
        return redirect(url_for("irrigation.index"))

    # We no longer need a moisture threshold, but we'll keep the database
    # column for compatibility. We'll set a default value.
    device = IrrigationDevice(
        user_id=current_user.id,
        device_uid=f"drip-{secrets.token_hex(8)}",
        device_name=name,
        field_name=field or None,
        threshold=35.0,  # Default, unused
    )
    db.session.add(device)
    db.session.commit()

    flash(f"Drip system '{name}' added. UID: {device.device_uid} — configure this in your ESP32.", "success")
    return redirect(url_for("irrigation.index"))


@bp.route("/<int:device_id>/delete", methods=["POST"])
@login_required
def delete(device_id):
    d = db.session.get(IrrigationDevice, device_id)
    if not d or d.user_id != current_user.id:
        abort(404)
    db.session.delete(d)
    db.session.commit()
    flash("Drip system removed.", "info")
    return redirect(url_for("irrigation.index"))


@bp.route("/<int:device_id>/override", methods=["POST"])
@login_required
def toggle_override(device_id):
    d = db.session.get(IrrigationDevice, device_id)
    if not d or d.user_id != current_user.id:
        return jsonify({"error": "not found"}), 404

    d.manual_override = not d.manual_override
    if d.manual_override:
        d.override_until = datetime.now(timezone.utc) + timedelta(hours=4)
    else:
        d.override_until = None

    db.session.add(IrrigationLog(
        device_id=d.id,
        action="override_on" if d.manual_override else "override_off",
        trigger="manual",
    ))
    db.session.commit()

    return jsonify({
        "manual_override": d.manual_override,
        "override_until": d.override_until.isoformat() if d.override_until else None,
    })


@bp.route("/<int:device_id>/valve", methods=["POST"])
@login_required
def valve(device_id):
    d = db.session.get(IrrigationDevice, device_id)
    if not d or d.user_id != current_user.id:
        return jsonify({"error": "not found"}), 404

    data = request.get_json(silent=True) or {}
    open_ = bool(data.get("open", False))
    
    # Optional: Allow farmer to specify how many minutes to run the drip
    duration_minutes = data.get("duration", 60) 

    if not d.manual_override:
        return jsonify({"error": "manual override required for direct drip control"}), 400
    if d.is_offline:
        return jsonify({"error": "device is offline"}), 503

    broker.publish_valve(d.device_uid, open_)
    d.valve_open = open_
    
    action_text = "drip_started" if open_ else "drip_stopped"
    note = f"Run for {duration_minutes} minutes" if open_ else "Manual stop"
    
    db.session.add(IrrigationLog(
        device_id=d.id, 
        action=action_text,
        trigger="manual",
        note=note
    ))
    db.session.commit()
    return jsonify({"valve_open": d.valve_open})


@bp.route("/<int:device_id>/status")
@login_required
def status(device_id):
    d = db.session.get(IrrigationDevice, device_id)
    if not d or d.user_id != current_user.id:
        abort(404)
    return jsonify({
        "id": d.id,
        "device_name": d.device_name,
        "valve_open": d.valve_open,
        "manual_override": d.manual_override,
        "is_offline": d.is_offline,
    })


# ---- API endpoint used by ESP32 via MQTT bridge ----
@bp.route("/api/<device_uid>/reading", methods=["POST"])
def api_reading(device_uid):
    """Fallback for devices that can't use MQTT."""
    return jsonify({"error": "use MQTT — see firmware/esp32_irrigation.ino"}), 501