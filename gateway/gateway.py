"""
Passerelle Edge - Smart Environment
Sens montant (capteurs -> plateforme) :
- smart/rooms/+/telemetry          -> validation + moyenne glissante -> smart/gateway/{room}/data
- smart/rooms/+/ventilation/state  -> relais                         -> smart/gateway/{room}/ventilation/state
Sens descendant (plateforme -> actionneurs) :
- smart/platform/+/ventilation/cmd -> validation + relais            -> smart/rooms/{room}/ventilation/cmd
Erreurs : smart/gateway/errors (la passerelle ne s'arrête jamais)
"""
import json
import os
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

load_dotenv()  # lit le fichier .env (identifiants hors du code)

# --- Configuration ---
BROKER = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
TOPIC_TELEMETRY = "smart/rooms/+/telemetry"
TOPIC_DEVICE_STATE = "smart/rooms/+/ventilation/state"
TOPIC_PLATFORM_CMD = "smart/platform/+/ventilation/cmd"
TOPIC_ERRORS = "smart/gateway/errors"
WINDOW = 3  # nombre de mesures pour la moyenne glissante

REQUIRED_FIELDS = ["room_id", "timestamp", "temperature", "humidity", "co2"]
LIMITS = {
    "temperature": (-10, 60),
    "humidity": (0, 100),
    "co2": (300, 5000),
}

history = defaultdict(lambda: {key: deque(maxlen=WINDOW) for key in LIMITS})


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def reject(client, topic, reason, payload):
    """Signale un message rejeté sans arrêter la passerelle."""
    print(f"[REJET] {topic} : {reason}")
    error = {
        "source": "gateway",
        "timestamp": now_iso(),
        "topic": topic,
        "reason": reason,
        "payload": payload[:200],
    }
    client.publish(TOPIC_ERRORS, json.dumps(error, ensure_ascii=False), qos=1)


def parse_json(client, msg):
    """Décode le JSON ; retourne (data, raw) ou (None, raw) si invalide."""
    raw = msg.payload.decode("utf-8", errors="replace")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        reject(client, msg.topic, "JSON invalide", raw)
        return None, raw
    if not isinstance(data, dict):
        reject(client, msg.topic, "le message n'est pas un objet JSON", raw)
        return None, raw
    return data, raw


# ---------- Sens montant : mesures ----------
def validate_telemetry(data, topic):
    for field in REQUIRED_FIELDS:
        if field not in data:
            return f"champ manquant : {field}"
    topic_room = topic.split("/")[2]
    if data["room_id"] != topic_room:
        return f"room_id ({data['room_id']}) différent du topic ({topic_room})"
    for key, (low, high) in LIMITS.items():
        value = data[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return f"{key} n'est pas un nombre"
        if not low <= value <= high:
            return f"{key} hors limites : {value}"
    return None


def handle_telemetry(client, msg):
    data, raw = parse_json(client, msg)
    if data is None:
        return
    reason = validate_telemetry(data, msg.topic)
    if reason:
        reject(client, msg.topic, reason, raw)
        return

    room_id = data["room_id"]
    room_history = history[room_id]
    for key in LIMITS:
        room_history[key].append(data[key])
    averages = {
        f"{key}_avg": round(sum(values) / len(values), 2)
        for key, values in room_history.items()
    }

    processed = {
        "room_id": room_id,
        "room_name": data.get("room_name"),
        "occupation": data.get("occupation"),
        "exposition": data.get("exposition"),
        "timestamp": data["timestamp"],
        "gateway_timestamp": now_iso(),
        "temperature": data["temperature"],
        "humidity": data["humidity"],
        "co2": data["co2"],
        **averages,
    }
    topic_out = f"smart/gateway/{room_id}/data"
    client.publish(topic_out, json.dumps(processed, ensure_ascii=False), qos=1)
    print(f"[RELAIS] {topic_out} | CO2={data['co2']} (moy. {averages['co2_avg']})")


# ---------- Sens montant : état des actionneurs ----------
def handle_device_state(client, msg):
    data, _ = parse_json(client, msg)
    if data is None:
        return
    room_id = msg.topic.split("/")[2]
    topic_out = f"smart/gateway/{room_id}/ventilation/state"
    client.publish(topic_out, json.dumps(data, ensure_ascii=False), qos=1, retain=True)
    print(f"[ÉTAT] {room_id} : ventilation {data.get('state')} ({data.get('mode')})")


# ---------- Sens descendant : commandes ----------
def handle_platform_command(client, msg):
    data, raw = parse_json(client, msg)
    if data is None:
        return
    room_id = msg.topic.split("/")[2]
    command = str(data.get("command", "")).upper()
    if command not in ("ON", "OFF"):
        reject(client, msg.topic, f"commande invalide : {command!r}", raw)
        return
    data["room_id"] = room_id
    data["command"] = command
    data["gateway_timestamp"] = now_iso()
    topic_out = f"smart/rooms/{room_id}/ventilation/cmd"
    client.publish(topic_out, json.dumps(data, ensure_ascii=False), qos=1)
    print(f"[COMMANDE] {room_id} : {command} relayée vers l'actionneur ({data.get('reason', '')})")


# ---------- Callbacks MQTT ----------
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"[ERREUR] Connexion refusée : {reason_code}")
        return
    print(f"[OK] Passerelle connectée à {BROKER}:{PORT}")
    for topic in (TOPIC_TELEMETRY, TOPIC_DEVICE_STATE, TOPIC_PLATFORM_CMD):
        client.subscribe(topic, qos=1)
        print(f"[OK] Abonnée à {topic}")


def on_disconnect(client, userdata, flags, reason_code, properties):
    print(f"[ATTENTION] Déconnectée du broker ({reason_code}). Reconnexion automatique...")


def on_message(client, userdata, msg):
    try:
        if msg.topic.startswith("smart/platform/"):
            handle_platform_command(client, msg)
        elif msg.topic.endswith("/ventilation/state"):
            handle_device_state(client, msg)
        elif msg.topic.endswith("/telemetry"):
            handle_telemetry(client, msg)
    except Exception as exc:
        print(f"[ERREUR INATTENDUE] {exc} - la passerelle continue")


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="edge-gateway")
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)  # authentification MQTT
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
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
        print("\nArrêt de la passerelle.")
        client.disconnect()


if __name__ == "__main__":
    main()
