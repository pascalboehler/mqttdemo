#!/usr/bin/env python3
"""
MQTT-Gerätesimulator für das Szenario „Energieflusssteuerung im Smarthome".

Simuliert folgende virtuelle Geräte und publiziert deren Daten zyklisch auf MQTT:
  - PV-Anlage        -> pv/leistung, pv/ueberschuss
  - Smartmeter       -> smartmeter/leistung (Bezug negativ = Einspeisung)
  - Haushalt         -> haus/verbrauch
  - Anwesenheit      -> anwesenheit
  - Heizstab (Last)  -> last/heizstab/status, reagiert auf last/heizstab/set

Konfiguration ausschließlich über Umgebungsvariablen (siehe README.md).
"""

import json
import math
import os
import random
import time

import paho.mqtt.client as mqtt

# ---------------------------------------------------------------------------
# Konfiguration (Umgebungsvariablen)
# ---------------------------------------------------------------------------
MQTT_BROKER = os.getenv("MQTT_BROKER", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER", "")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "")

PUBLISH_INTERVAL = float(os.getenv("PUBLISH_INTERVAL", "2"))      # Sekunden zwischen zwei Messwerten
DAY_DURATION = float(os.getenv("DAY_DURATION", "120"))             # Dauer eines simulierten Tages in Sekunden
PV_PEAK_W = float(os.getenv("PV_PEAK_W", "6000"))                  # PV-Spitzenleistung in Watt
HEIZSTAB_W = float(os.getenv("HEIZSTAB_W", "2000"))                # Leistung des Heizstabs in Watt
BASE_LOAD_W = float(os.getenv("BASE_LOAD_W", "400"))               # Grundlast Haushalt in Watt
SIM_START_HOUR = float(os.getenv("SIM_START_HOUR", "6"))           # Simulierter Tagesbeginn (Uhrzeit)
TOPIC_PREFIX = os.getenv("TOPIC_PREFIX", "").rstrip("/")           # Optionales Präfix für alle Topics


def topic(name: str) -> str:
    return f"{TOPIC_PREFIX}/{name}" if TOPIC_PREFIX else name


# ---------------------------------------------------------------------------
# Zustand der simulierten Geräte
# ---------------------------------------------------------------------------
class SimulatorState:
    def __init__(self):
        self.heizstab_on = False
        self.presence = True
        self._presence_flip_at = time.time() + random.uniform(30, 90)

    def simulated_hour(self) -> float:
        """Aktuelle Stunde des simulierten Tages (0-24)."""
        elapsed = time.monotonic() % DAY_DURATION
        return SIM_START_HOUR + (elapsed / DAY_DURATION) * 24.0 % 24.0

    def pv_power(self) -> float:
        """PV-Leistung als Glockenkurve zwischen 6 und 20 Uhr."""
        hour = self.simulated_hour()
        if 6.0 <= hour <= 20.0:
            # Maximum bei 13 Uhr
            x = (hour - 13.0) / 3.5
            return max(0.0, PV_PEAK_W * math.exp(-0.5 * x * x))
        return 0.0

    def house_load(self) -> float:
        """Grundlast mit Zufallsschwankungen und Morgen-/Abendspitzen."""
        hour = self.simulated_hour()
        morning = 250.0 * math.exp(-0.5 * ((hour - 7.5) / 1.2) ** 2)
        evening = 500.0 * math.exp(-0.5 * ((hour - 19.0) / 1.5) ** 2)
        noise = random.uniform(-50.0, 80.0)
        return max(0.0, BASE_LOAD_W + morning + evening + noise)

    def update_presence(self):
        now = time.time()
        if now >= self._presence_flip_at:
            self.presence = not self.presence
            self._presence_flip_at = now + random.uniform(30, 90)

    def surplus(self) -> float:
        return max(0.0, self.pv_power() - self.house_load())

    def grid_power(self) -> float:
        """Smartmeter: >0 = Netzbezug, <0 = Einspeisung."""
        load = self.house_load() + (HEIZSTAB_W if self.heizstab_on else 0.0)
        return self.pv_power() - load

    def set_heizstab(self, on: bool):
        self.heizstab_on = on


STATE = SimulatorState()


# ---------------------------------------------------------------------------
# MQTT-Callbacks
# ---------------------------------------------------------------------------
def on_connect(client, userdata, flags, reason_code, properties=None):
    if reason_code == 0:
        print(f"[sim] Verbunden mit Broker {MQTT_BROKER}:{MQTT_PORT}, abonniere '{topic('last/heizstab/set')}'")
        client.subscribe(topic("last/heizstab/set"))
    else:
        print(f"[sim] Verbindungsfehler, Reason Code: {reason_code}")


def on_message(client, userdata, msg):
    payload = msg.payload.decode("utf-8").strip().lower()
    if msg.topic == topic("last/heizstab/set"):
        if payload in ("on", "1", "true", "ein"):
            STATE.set_heizstab(True)
            print(f"[sim] Heizstab eingeschaltet (empfangen auf {msg.topic}: {payload})")
        elif payload in ("off", "0", "false", "aus"):
            STATE.set_heizstab(False)
            print(f"[sim] Heizstab ausgeschaltet (empfangen auf {msg.topic}: {payload})")
        publish_status(client)


def publish_status(client):
    status = {
        "state": "on" if STATE.heizstab_on else "off",
        "power_w": HEIZSTAB_W if STATE.heizstab_on else 0,
    }
    client.publish(topic("last/heizstab/status"), json.dumps(status))


def publish_measurements(client):
    STATE.update_presence()
    values = {
        "pv/leistung": round(STATE.pv_power(), 1),
        "pv/ueberschuss": round(STATE.surplus(), 1),
        "haus/verbrauch": round(STATE.house_load(), 1),
        "smartmeter/leistung": round(STATE.grid_power(), 1),
        "anwesenheit": "ja" if STATE.presence else "nein",
        "sim/uhrzeit": round(STATE.simulated_hour(), 2),
    }
    for name, value in values.items():
        client.publish(topic(name), str(value))
    print(f"[sim] {values}")


# ---------------------------------------------------------------------------
# Hauptprogramm
# ---------------------------------------------------------------------------
def main():
    try:
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="mqtt-gerätesimulator")
    except AttributeError:
        client = mqtt.Client(client_id="mqtt-gerätesimulator")

    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASSWORD)

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    client.loop_start()

    print(f"[sim] Simulator gestartet – Broker {MQTT_BROKER}:{MQTT_PORT}, "
          f"Intervall {PUBLISH_INTERVAL}s, simulierter Tag = {DAY_DURATION}s, "
          f"PV-Spitze {PV_PEAK_W} W, Heizstab {HEIZSTAB_W} W")

    try:
        while True:
            publish_measurements(client)
            publish_status(client)
            time.sleep(PUBLISH_INTERVAL)
    except KeyboardInterrupt:
        print("[sim] Beendet.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
