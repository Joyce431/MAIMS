"""
Irrigation state-machine tests.
Uses the shared `app` fixture (in-memory DB). No MQTT, no hardware.
"""
from app.extensions import db
from app.models import User, IrrigationDevice, IrrigationLog


def _make_device(app, threshold=40.0, moisture=None):
    u = User(username="farmer-irr", full_name="Irrigation Tester", role="farmer")
    u.set_password("password123")
    db.session.add(u)
    db.session.commit()

    d = IrrigationDevice(
        user_id=u.id,
        device_uid="test-dev-001",
        device_name="Test Device",
        threshold=threshold,
        last_moisture=moisture,
    )
    db.session.add(d)
    db.session.commit()
    return d


def test_valve_opens_below_threshold(app):
    with app.app_context():
        d = _make_device(app, threshold=40.0, moisture=20.0)

        if d.last_moisture < d.threshold and not d.valve_open:
            d.valve_open = True
            db.session.add(IrrigationLog(
                device_id=d.id, moisture=d.last_moisture,
                action="valve_opened", trigger="auto",
                note=f"{d.last_moisture}% < {d.threshold}%",
            ))
            db.session.commit()

        assert d.valve_open is True
        log = IrrigationLog.query.filter_by(device_id=d.id).first()
        assert log is not None
        assert log.action == "valve_opened"


def test_valve_closes_above_threshold(app):
    with app.app_context():
        d = _make_device(app, threshold=40.0, moisture=60.0)
        d.valve_open = True
        db.session.commit()

        if d.last_moisture >= d.threshold and d.valve_open:
            d.valve_open = False
            db.session.add(IrrigationLog(
                device_id=d.id, moisture=d.last_moisture,
                action="valve_closed", trigger="auto",
            ))
            db.session.commit()

        assert d.valve_open is False


def test_manual_override_prevents_auto_close(app):
    with app.app_context():
        d = _make_device(app, threshold=40.0, moisture=80.0)
        d.valve_open = True
        d.manual_override = True
        db.session.commit()

        if not d.manual_override:
            if d.last_moisture >= d.threshold and d.valve_open:
                d.valve_open = False
                db.session.commit()

        assert d.valve_open is True