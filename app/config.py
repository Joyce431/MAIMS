import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()   # loads D:\MAIMS\.env if present


class Config:
    # --- Core ---
    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "dev-insecure-key-change-in-production"
    )
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///maims.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # --- Sessions / cookies ---
    SESSION_COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "0") == "1"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    # --- Uploads ---
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024        # 8 MB
    UPLOAD_FOLDER = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "uploads"
    )
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # --- Location defaults (Maseru) ---
    DEFAULT_LAT = -29.3151
    DEFAULT_LON = 27.4869

    # --- Irrigation ---
    IRRIGATION_MIN_THRESHOLD = 20.0
    IRRIGATION_MAX_THRESHOLD = 80.0
    IRRIGATION_HEARTBEAT_TIMEOUT_SECONDS = 300

    # --- MQTT (empty host = disabled) ---
    MQTT_HOST = os.environ.get("MQTT_HOST", "")
    MQTT_PORT = int(os.environ.get("MQTT_PORT", 1883))
    MQTT_USER = os.environ.get("MQTT_USER", "")
    MQTT_PASSWORD = os.environ.get("MQTT_PASSWORD", "")
    MQTT_TLS = os.environ.get("MQTT_TLS", "0") == "1"

    # --- Disease model ---
    DISEASE_MODEL_PATH = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "ml", "plant_disease.tflite",
    )
    DISEASE_CONFIDENCE_THRESHOLD = 0.55

    # --- Weather ---
    WEATHER_LAT = float(os.environ.get("WEATHER_LAT", DEFAULT_LAT))
    WEATHER_LON = float(os.environ.get("WEATHER_LON", DEFAULT_LON))
    ALERT_LEAD_HOURS = 48

    # --- Rate limits ---
    LOGIN_LIMIT = "10 per minute"
    DISEASE_LIMIT = "20 per hour"

    # --- Email (Gmail SMTP) ---
    MAIL_SERVER = "smtp.gmail.com"
    MAIL_PORT = 587
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_USERNAME", "noreply@maims.ls")
    
        # --- Africa's Talking (SMS) ---
    AT_USERNAME = os.environ.get("AT_USERNAME", "")
    AT_API_KEY = os.environ.get("AT_API_KEY", "")
    AT_SENDER_ID = os.environ.get("AT_SENDER_ID", "")
    AT_SMS_ENABLED = os.environ.get("AT_SMS_ENABLED", "0") == "1"
    AT_WHATSAPP_ENABLED = os.environ.get("AT_WHATSAPP_ENABLED", "0") == "1"
    AT_WHATSAPP_NUMBER = os.environ.get("AT_WHATSAPP_NUMBER", "")