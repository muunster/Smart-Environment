"""
Simulateur de capteurs - Smart Environment
- 3 salles avec des caractéristiques propres (occupation, exposition)
- Évolution réaliste : le CO2 monte avec l'occupation et baisse avec la ventilation
- Écoute l'état réel des ventilations (smart/rooms/+/ventilation/state)
- Permet de provoquer une dégradation (smart/sim/+/degrade)
"""
import json
import os
import random
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()  # lit le fichier .env (identifiants hors du code)

# --- Configuration (lue dans .env / variables d'environnement) ---
BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
INTERVAL = 5  # secondes entre deux mesures

rooms = {
    "ROOM_A": {"name": "Salle de cours", "occupation": 30, "exposition": "sud"},
    "ROOM_B": {"name": "Laboratoire", "occupation": 12, "exposition": "est"},
    "ROOM_C": {"name": "Bureau administratif", "occupation": 4, "exposition": "nord"},
}

# Température de base selon l'exposition au soleil
BASE_TEMP = {"sud": 25.0, "est": 23.0, "nord": 21.0}

# État physique courant de chaque salle
state = {
    room_id: {
        "temperature": BASE_TEMP[room["exposition"]],
        "humidity": 50.0,
        "co2": 800.0,
        "ventilation": "OFF",
    }
    for room_id, room in rooms.items()
}


def simulate_step(room_id):
    """Fait évoluer les grandeurs physiques d'une salle pendant un intervalle."""
    room = rooms[room_id]
    s = state[room_id]
    vent_on = s["ventilation"] == "ON"

    # CO2 : produit par les occupants, évacué lentement, et fortement par la ventilation
    s["co2"] += room["occupation"] * 1.0
    s["co2"] -= (s["co2"] - 400) * 0.03
    if vent_on:
        s["co2"] -= (s["co2"] - 400) * 0.25
    s["co2"] = max(400, s["co2"] + random.uniform(-15, 15))

    # Température : tend vers une valeur cible (exposition + occupants - ventilation)
    target_temp = BASE_TEMP[room["exposition"]] + room["occupation"] * 0.05 - (2 if vent_on else 0)
    s["temperature"] += (target_temp - s["temperature"]) * 0.1 + random.uniform(-0.2, 0.2)

    # Humidité : la ventilation assèche un peu l'air
    target_hum = 50 - (8 if vent_on else 0)
    s["humidity"] += (target_hum - s["humidity"]) * 0.1 + random.uniform(-1, 1)
    s["humidity"] = min(95, max(20, s["humidity"]))


def build_message(room_id):
    room = rooms[room_id]
    s = state[room_id]
    return {
        "room_id": room_id,
        "room_name": room["name"],
        "occupation": room["occupation"],
        "exposition": room["exposition"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "temperature": round(s["temperature"], 2),
        "humidity": round(s["humidity"], 2),
        "co2": int(s["co2"]),
    }


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"[ERREUR] Connexion refusée : {reason_code}")
        return
    print(f"[OK] Simulateur connecté à {BROKER}:{PORT}")
    client.subscribe("smart/rooms/+/ventilation/state", qos=1)
    client.subscribe("smart/sim/+/degrade", qos=1)


def on_message(client, userdata, msg):
    try:
        room_id = msg.topic.split("/")[2]
        if room_id not in state:
            return
        if msg.topic.endswith("/ventilation/state"):
            data = json.loads(msg.payload.decode("utf-8"))
            state[room_id]["ventilation"] = data.get("state", "OFF")
            print(f"[VENTILATION] {room_id} -> {state[room_id]['ventilation']}")
        elif msg.topic.endswith("/degrade"):
            state[room_id]["co2"] += 900
            state[room_id]["temperature"] += 5
            print(f"[DÉGRADATION] {room_id} : CO2 +900 ppm, température +5 °C")
    except Exception as exc:
        print(f"[ERREUR] Message ignoré sur {msg.topic} : {exc}")


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sensors-simulator")
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)  # authentification MQTT
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=10)

    # Réessaie si le broker n'est pas encore disponible
    while True:
        try:
            client.connect(BROKER, PORT)
            break
        except OSError:
            print("[ATTENTION] Broker indisponible, nouvel essai dans 5 secondes...")
            time.sleep(5)

    client.loop_start()
    try:
        while True:
            for room_id in rooms:
                simulate_step(room_id)
                data = build_message(room_id)
                topic = f"smart/rooms/{room_id}/telemetry"
                client.publish(topic, json.dumps(data, ensure_ascii=False), qos=1)
                print(
                    f"-> {room_id} | T={data['temperature']}°C  H={data['humidity']}%  "
                    f"CO2={data['co2']}ppm  VENT={state[room_id]['ventilation']}"
                )
            print("-" * 70)
            time.sleep(INTERVAL)
    except KeyboardInterrupt:
        print("\nArrêt du simulateur.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
