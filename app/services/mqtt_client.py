import json
import threading
from datetime import datetime, timezone, timedelta
import paho.mqtt.client as mqtt
from ..extensions import db
from ..models import IrrigationDevice, IrrigationLog


class IrrigationBroker:
    def __init__(self):
        self.client = mqtt.Client(
            client_id="maims-server",
            protocol=mqtt.MQTTv5,
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        )
        self.lock = threading.Lock()
        self.app = None
        self.enabled = False

    def init_app(self, app):
        self.app = app
        if not app.config.get("MQTT_HOST"):
            app.logger.info("MQTT disabled (MQTT_HOST empty).")
            self.enabled = False
            return

        self.enabled = True
        if app.config.get("MQTT_USER"):
            self.client.username_pw_set(
                app.config["MQTT_USER"], app.config["MQTT_PASSWORD"]
            )
        if app.config.get("MQTT_TLS"):
            self.client.tls_set()

        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=2, max_delay=30)

        threading.Thread(
            target=self.client.connect_async,
            args=(app.config["MQTT_HOST"], app.config["MQTT_PORT"]),
            daemon=True,
        ).start()
        threading.Thread(target=self.client.loop_forever, daemon=True).start()

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        client.subscribe("maims/+/heartbeat", qos=1)
        client.subscribe("maims/+/valve", qos=1)

    def _on_message(self, client, userdata, msg):
        if not self.app:
            return
        with self.app.app_context():
            try:
                parts = msg.topic.split("/")
                device_uid = parts[1]
                kind = parts[2]
                payload = json.loads(msg.payload.decode())
            except Exception as e:
                self.app.logger.warning("Bad MQTT message %s: %s", msg.topic, e)
                return

            with self.lock:
                device = IrrigationDevice.query.filter_by(
                    device_uid=device_uid
                ).first()
                if not device:
                    return
                now = datetime.now(timezone.utc)

                if kind == "heartbeat":
                    device.last_heartbeat_at = now
                    device.is_offline = False
                    db.session.commit()
                    return

                if kind == "valve":
                    # The ESP32 has confirmed the valve opened or closed
                    device.valve_open = payload.get("open", False)
                    db.session.commit()

    def _publish_valve(self, device_uid, open_, duration_minutes=60):
        if not self.enabled:
            return
        try:
            # We send the open state and the duration to the ESP32
            self.client.publish(
                f"maims/{device_uid}/valve",
                json.dumps({"open": open_, "duration_minutes": duration_minutes}),
                qos=1, retain=True,
            )
        except Exception as e:
            if self.app:
                self.app.logger.warning("MQTT publish failed: %s", e)

    def publish_valve(self, device_uid, open_, duration_minutes=60):
        self._publish_valve(device_uid, open_, duration_minutes)

    def mark_stale_devices_offline(self):
        if not self.app:
            return
        with self.app.app_context():
            cutoff = datetime.now(timezone.utc) - timedelta(
                seconds=self.app.config["IRRIGATION_HEARTBEAT_TIMEOUT_SECONDS"]
            )
            IrrigationDevice.query.filter(
                (IrrigationDevice.last_heartbeat_at < cutoff)
                | (IrrigationDevice.last_heartbeat_at.is_(None))
            ).update({"is_offline": True, "valve_open": False})
            db.session.commit()


broker = IrrigationBroker()