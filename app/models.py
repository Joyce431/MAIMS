from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from .extensions import db, login_manager


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=True)   # <-- ADD
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(32))
    village = db.Column(db.String(120))
    language = db.Column(db.String(4), default="st")
    role = db.Column(db.String(16), default="farmer")
    is_verified = db.Column(db.Boolean, default=False)
    receive_alerts = db.Column(db.Boolean, default=True)           # <-- ADD
    created_at = db.Column(db.DateTime, default=utcnow)
    # ...
    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw, method="scrypt")

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


@login_manager.user_loader
def load_user(uid):
    return db.session.get(User, int(uid))


class DiseaseReport(db.Model):
    __tablename__ = "disease_reports"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    image_path = db.Column(db.String(255), nullable=False)
    crop_type = db.Column(db.String(64))
    top_label = db.Column(db.String(120))
    category = db.Column(db.String(16))       # viral | fungal | bacterial | unknown
    confidence = db.Column(db.Float)
    all_scores = db.Column(db.JSON)
    needs_expert = db.Column(db.Boolean, default=False)
    expert_notes = db.Column(db.Text)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    reviewed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow)

    user = db.relationship("User", foreign_keys=[user_id])
    reviewer = db.relationship("User", foreign_keys=[reviewed_by])


class WeatherAlert(db.Model):
    __tablename__ = "weather_alerts"
    id = db.Column(db.Integer, primary_key=True)
    alert_type = db.Column(db.String(32), nullable=False)
    severity = db.Column(db.String(16))
    description = db.Column(db.Text)
    advice = db.Column(db.Text)
    starts_at = db.Column(db.DateTime)
    ends_at = db.Column(db.DateTime)
    source = db.Column(db.String(120))
    fingerprint = db.Column(db.String(120), unique=True)
    is_active = db.Column(db.Boolean, default=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow)


class IrrigationDevice(db.Model):
    __tablename__ = "irrigation_devices"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    device_uid = db.Column(db.String(64), unique=True, nullable=False)
    device_name = db.Column(db.String(120), nullable=False)
    field_name = db.Column(db.String(120))
    threshold = db.Column(db.Float, default=35.0)
    last_moisture = db.Column(db.Float)
    last_reading_at = db.Column(db.DateTime)
    last_heartbeat_at = db.Column(db.DateTime)
    valve_open = db.Column(db.Boolean, default=False)
    manual_override = db.Column(db.Boolean, default=False)
    override_until = db.Column(db.DateTime)
    water_used_liters = db.Column(db.Float, default=0.0)
    is_offline = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow)


class IrrigationLog(db.Model):
    __tablename__ = "irrigation_logs"
    id = db.Column(db.Integer, primary_key=True)
    device_id = db.Column(db.Integer, db.ForeignKey("irrigation_devices.id"))
    moisture = db.Column(db.Float)
    action = db.Column(db.String(32))
    trigger = db.Column(db.String(16))       # auto | manual | system
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=utcnow, index=True)


class MarketPrice(db.Model):
    __tablename__ = "market_prices"
    id = db.Column(db.Integer, primary_key=True)
    crop_name = db.Column(db.String(64), nullable=False)
    crop_name_st = db.Column(db.String(64))
    price_per_unit = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(16), nullable=False)
    location = db.Column(db.String(120))
    source = db.Column(db.String(255), nullable=False)
    recorded_date = db.Column(db.Date, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow)


class Listing(db.Model):
    __tablename__ = "listings"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    quantity = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(16), nullable=False)
    price = db.Column(db.Float, nullable=False)
    location = db.Column(db.String(120), nullable=False)
    contact_phone = db.Column(db.String(32), nullable=False)
    image_path = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, index=True)


class Question(db.Model):
    __tablename__ = "questions"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    question = db.Column(db.Text, nullable=False)
    answer = db.Column(db.Text)
    answered_by = db.Column(db.Integer, db.ForeignKey("users.id"))
    answered_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, index=True)


class CalculatorRecord(db.Model):
    __tablename__ = "calculator_records"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    field_length = db.Column(db.Float, nullable=False)
    field_width = db.Column(db.Float, nullable=False)
    crop_type = db.Column(db.String(32), nullable=False)
    seed_kg = db.Column(db.Float, nullable=False)
    fertiliser_kg = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    user = db.relationship("User", foreign_keys=[user_id])