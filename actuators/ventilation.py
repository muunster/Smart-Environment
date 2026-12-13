"""
Actionneurs virtuels - Ventilation (une par salle)
- Reçoit les commandes : smart/rooms/{room_id}/ventilation/cmd
  Format : {"command": "ON" | "OFF", "mode": "auto" | "manual", "source": "...", "timestamp": "..."}
- Renvoie son état réel (retained) : smart/rooms/{room_id}/ventilation/state
"""
import json
import os
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()  # lit le fichier .env (identifiants hors du code)

BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
TOPIC_CMD = "smart/rooms/+/ventilation/cmd"

ROOMS = ["ROOM_A", "ROOM_B", "ROOM_C"]

# État de chaque ventilation
ventilations = {room_id: {"state": "OFF", "mode": "auto"} for room_id in ROOMS}


def publish_state(client, room_id, source):
    """Publie l'état réel de la ventilation (retour d'état)."""
    payload = {
        "room_id": room_id,
        "device_id": f"VENT_{room_id}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "state": ventilations[room_id]["state"],
        "mode": ventilations[room_id]["mode"],
        "source": source,
    }
    # retain=True : un nouvel abonné reçoit immédiatement le dernier état connu
    client.publish(
        f"smart/rooms/{room_id}/ventilation/state",
        json.dumps(payload, ensure_ascii=False),
        qos=1,
        retain=True,
    )


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"[ERREUR] Connexion refusée : {reason_code}")
        return
    print(f"[OK] Actionneurs connectés à {BROKER}:{PORT}")
    client.subscribe(TOPIC_CMD, qos=1)
    for room_id in ROOMS:
        publish_state(client, room_id, "startup")
    print(f"[OK] En attente de commandes sur {TOPIC_CMD}")


def on_message(client, userdata, msg):
    try:
        room_id = msg.topic.split("/")[2]
        if room_id not in ventilations:
            print(f"[REJET] Salle inconnue : {room_id}")
            return

        try:
            data = json.loads(msg.payload.decode("utf-8"))
        except json.JSONDecodeError:
            print(f"[REJET] {msg.topic} : commande non JSON")
            return

        command = str(data.get("command", "")).upper()
        if command not in ("ON", "OFF"):
            print(f"[REJET] {room_id} : commande invalide ({command!r})")
            return

        mode = data.get("mode")
        if mode in ("auto", "manual"):
            ventilations[room_id]["mode"] = mode
        ventilations[room_id]["state"] = command

        source = data.get("source", "inconnue")
        print(f"[COMMANDE] {room_id} : ventilation {command} (mode {ventilations[room_id]['mode']}, source {source})")
        publish_state(client, room_id, source)

    except Exception as exc:
        print(f"[ERREUR INATTENDUE] {exc} - les actionneurs continuent")


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="actuators-ventilation")
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)  # authentification MQTT
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=10)

    while True:
        try:
            client.connect(BROKER, PORT)
            break
        except OSError:
            print("[ATTENTION] Broker indisponible, nouvel essai dans 5 secondes...")
            time.sleep(5)

    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print("\nArrêt des actionneurs.")
        client.disconnect()


if __name__ == "__main__":
    main()
