# MQTT-Gerätesimulator (Docker) – Energieflusssteuerung im Smarthome

Python-Container, der alle MQTT-Geräte des Labor-Szenarios simuliert, da keine
physischen Geräte verfügbar sind. Geeignet für die Node-RED-Übungsaufgabe
„PV-Überschuss steuert Heizstab" (Schwellwert + Hysterese + Anwesenheit).

## Schnellstart

Mit Docker:

```bash
docker compose up --build
```

Mit Podman (getestet mit podman 6.2 + podman-compose 1.6):

```bash
podman compose up --build -d
podman ps                      # alle drei Dienste müssen "Up" sein
podman logs -f mqtt-simulator  # Live-Messwerte beobachten
```

Startet drei Dienste:

| Dienst      | URL / Port            | Zweck                                   |
|-------------|-----------------------|-----------------------------------------|
| mosquitto   | `localhost:1883`      | MQTT-Broker                             |
| simulator   | –                     | publiziert simulierte Gerätedaten       |
| node-red    | http://localhost:1880 | Dashboard / Steuerungslogik             |

## Publizierte Topics (alle 2 s)

| Topic                  | Payload            | Bedeutung                                        |
|------------------------|--------------------|--------------------------------------------------|
| `pv/leistung`          | Watt (z. B. 5230.5)| Aktuelle PV-Leistung (Glockenkurve 6–20 Uhr)     |
| `pv/ueberschuss`       | Watt               | PV-Leistung minus Haushaltsverbrauch, min. 0     |
| `haus/verbrauch`       | Watt               | Haushaltsgrundlast mit Zufallsschwankungen       |
| `smartmeter/leistung`  | Watt               | >0 = Netzbezug, <0 = Einspeisung                 |
| `anwesenheit`          | `ja` / `nein`      | Anwesenheitssimulation (wechselt zufällig)       |
| `sim/uhrzeit`          | Stunde (z. B. 13.4)| Simulierter Tageszeitpunkt                       |
| `last/heizstab/status` | JSON               | `{"state": "on"\|"off", "power_w": 2000\|0}`     |

## Empfangene Topics

| Topic               | Payload     | Wirkung                              |
|---------------------|-------------|--------------------------------------|
| `last/heizstab/set` | `on`/`off`  | Schaltet den simulierten Heizstab    |

## Konfiguration (Umgebungsvariablen in `docker-compose.yml`)

| Variable           | Default | Bedeutung                                   |
|--------------------|---------|---------------------------------------------|
| `MQTT_BROKER`      | mosquitto | Hostname des Brokers                      |
| `MQTT_PORT`        | 1883    | Port des Brokers                            |
| `PUBLISH_INTERVAL` | 2       | Sekunden zwischen zwei Messwerten           |
| `DAY_DURATION`     | 120     | Dauer eines simulierten Tages in Sekunden   |
| `PV_PEAK_W`        | 6000    | PV-Spitzenleistung in Watt                  |
| `HEIZSTAB_W`       | 2000    | Leistung des Heizstabs in Watt              |
| `BASE_LOAD_W`      | 400     | Grundlast Haushalt in Watt                  |
| `SIM_START_HOUR`   | 6       | Simulierter Tagesbeginn                     |
| `TOPIC_PREFIX`     | –       | Optionales Präfix für alle Topics           |

## Beispiel: Node-RED-Logik testen

1. In Node-RED einen `mqtt in`-Node auf `pv/ueberschuss` konfigurieren (Broker
   `mosquitto:1883` bzw. `localhost:1883` von außen).
2. Debug-Sidebar beobachten – Werte ändern sich im Sekundentakt.
3. `mqtt out` auf `last/heizstab/set` mit `on`/`off` senden – der Simulator
   bestätigt den Schaltzustand auf `last/heizstab/status`.

## Manuell testen (ohne Docker)

```bash
pip install -r requirements.txt
MQTT_BROKER=localhost python mqtt_simulator.py
```

*Disclaimer: Code wurde mit der Hilfe von KI (Mistral Vibe) erstellt und beschriebt ein ausschließlich fiktives Szenario*
