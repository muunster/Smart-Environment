"""
Outil de test et de démonstration.
Utilisation :
  py tools/mqtt_tool.py cmd ROOM_A ON        -> allume la ventilation de ROOM_A
  py tools/mqtt_tool.py cmd ROOM_A OFF       -> éteint la ventilation de ROOM_A
  py tools/mqtt_tool.py degrade ROOM_A       -> provoque une dégradation dans ROOM_A
  py tools/mqtt_tool.py invalid ROOM_A       -> envoie un message invalide (test d'erreur)
"""
import json
import os
import sys
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()  # lit le fichier .env (identifiants hors du code)

BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")


def send(topic, payload):
    """Publie un message et attend la confirmation du broker (QoS 1)."""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="mqtt-tool")
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)  # authentification MQTT
    try:
        client.connect(BROKER, PORT)
    except OSError:
        print("[ERREUR] Impossible de joindre Mosquitto. Est-il démarré ? (docker compose ps)")
        sys.exit(1)

    client.loop_start()
    body = payload if isinstance(payload, str) else json.dumps(payload)
    info = client.publish(topic, body, qos=1)
    try:
        info.wait_for_publish(timeout=5)
    except Exception:
        pass
    client.loop_stop()
    client.disconnect()

    if info.is_published():
        print(f"[OK] Envoyé sur {topic} : {payload}")
    else:
        print("[ERREUR] Message non confirmé (identifiants MQTT incorrects ?)")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    action = sys.argv[1].lower()
    room_id = sys.argv[2].upper()
    now = datetime.now(timezone.utc).isoformat()

    if action == "cmd" and len(sys.argv) >= 4:
        topic = f"smart/platform/{room_id}/ventilation/cmd"
        payload = {
            "room_id": room_id,
            "timestamp": now,
            "command": sys.argv[3].upper(),
            "mode": "manual",
            "source": "mqtt_tool",
        }
    elif action == "degrade":
        topic = f"smart/sim/{room_id}/degrade"
        payload = {"room_id": room_id, "timestamp": now, "type": "co2"}
    elif action == "invalid":
        topic = f"smart/rooms/{room_id}/telemetry"
        payload = "ceci n'est pas du JSON"
    else:
        print(__doc__)
        sys.exit(1)

    send(topic, payload)


if __name__ == "__main__":
    main()
