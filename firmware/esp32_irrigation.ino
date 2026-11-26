/*
  MAIMS Drip Irrigation Controller for ESP32.
  - Publishes heartbeat every 30s so the web app knows it is online.
  - Subscribes to the valve command. Starts a timer when opened.
  - Automatically closes the valve when the timer expires.
  - Fail-safe: closes valve if no server message for 30 minutes.
  Libraries: PubSubClient by Nick O'Leary.
*/
#include <WiFi.h>
#include <PubSubClient.h>

const char* WIFI_SSID   = "Ntobo";
const char* WIFI_PASS   = "YOUR_PASS";
const char* MQTT_HOST   = "192.168.1.10"; // Your PC's IP address
const int   MQTT_PORT   = 1883;
const char* MQTT_USER   = "esp32-1";
const char* MQTT_PASS   = "change-me";
const char* DEVICE_UID  = "drip-lac-001";

const int VALVE_RELAY   = 26;
const int RELAY_ACTIVE_LOW = 1;        // Set to 0 if your relay is active-high
const uint32_t HEARTBEAT_MS = 30000;   // Heartbeat every 30 seconds
const uint32_t FAILSAFE_MS  = 1800000; // 30 minutes

WiFiClient net;
PubSubClient mqtt(net);
uint32_t lastHeartbeat = 0, lastServerContact = 0;
bool valveOpen = false;

// Variables for the timer
unsigned long dripStartedTime = 0;
unsigned long dripDurationMs = 0;

void setValve(bool open) {
  valveOpen = open;
  digitalWrite(VALVE_RELAY, RELAY_ACTIVE_LOW ? (open ? LOW : HIGH) : (open ? HIGH : LOW));
  Serial.println(open ? "Drip STARTED" : "Drip STOPPED");
}

void onMqtt(char* topic, byte* payload, unsigned int len) {
  lastServerContact = millis();
  String t(topic);
  
  if (t.endsWith("/valve")) {
    String body((char*)payload, len);
    
    // Parse the JSON payload (very simple parsing)
    bool open = body.indexOf("\"open\":true") >= 0;
    
    if (open) {
      // Find the duration_minutes in the JSON string
      int durIndex = body.indexOf("\"duration_minutes\":");
      int durationMins = 60; // Default to 60 minutes if not found
      if (durIndex > 0) {
        int start = durIndex + 19; // Length of "duration_minutes":
        int end = body.indexOf("}", start);
        if (end > start) {
          durationMins = body.substring(start, end).toInt();
        }
      }
      
      // Start the drip and set the timer
      setValve(true);
      dripStartedTime = millis();
      dripDurationMs = durationMins * 60000UL;
      Serial.print("Timer set for "); Serial.print(durationMins); Serial.println(" mins.");
      
    } else {
      // Manual stop from the web app
      setValve(false);
      dripDurationMs = 0;
    }
  }
}

void connectMqtt() {
  while (!mqtt.connected()) {
    if (mqtt.connect(DEVICE_UID, MQTT_USER, MQTT_PASS)) {
      mqtt.subscribe((String("maims/") + DEVICE_UID + "/valve").c_str(), 1);
      Serial.println("MQTT Connected");
    } else {
      delay(2000);
    }
  }
}

void setup() {
  pinMode(VALVE_RELAY, OUTPUT);
  setValve(false); // Ensure valve is closed on boot
  
  Serial.begin(115200);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(500);
  
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onMqtt);
  mqtt.setBufferSize(512);
  connectMqtt();
  lastServerContact = millis();
}

void loop() {
  if (!mqtt.connected()) connectMqtt();
  mqtt.loop();

  uint32_t now = millis();
  
  // Send heartbeat
  if (now - lastHeartbeat > HEARTBEAT_MS) {
    lastHeartbeat = now;
    mqtt.publish((String("maims/") + DEVICE_UID + "/heartbeat").c_str(),
                 "{\"status\":\"ok\"}", false);
  }
  
  // Check if the timer has expired
  if (valveOpen && dripDurationMs > 0) {
    if (now - dripStartedTime >= dripDurationMs) {
      setValve(false);
      dripDurationMs = 0;
      
      // Tell the server that we stopped automatically
      mqtt.publish((String("maims/") + DEVICE_UID + "/valve").c_str(),
                   "{\"open\":false}", false);
    }
  }
  
  // Fail-safe: If we haven't heard from the server in 30 min, close the valve
  if (valveOpen && (now - lastServerContact > FAILSAFE_MS)) {
    Serial.println("FAILSAFE TRIGGERED!");
    setValve(false);
    dripDurationMs = 0;
  }
}