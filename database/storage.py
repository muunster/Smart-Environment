"""
Service de stockage - Smart Environment
Écoute les messages MQTT et les enregistre dans PostgreSQL :
- smart/gateway/+/data                -> table measurements
- smart/gateway/+/ventilation/state   -> table actuator_states
- smart/platform/+/ventilation/cmd    -> table commands
- smart/platform/alerts               -> table events (type 'alert')
- smart/gateway/errors                -> table events (type 'error')
Les identifiants de la base sont lus dans le fichier .env (jamais dans le code).
"""
import json
import os
import time

import paho.mqtt.client as mqtt
import pg8000.native
from dotenv import load_dotenv

load_dotenv()  # lit le fichier .env à la racine du projet

# --- Configuration (lue dans .env, avec valeurs par défaut) ---
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("POSTGRES_DB")
DB_USER = os.getenv("POSTGRES_USER")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD")

TOPICS = [
    "smart/gateway/+/data",
    "smart/gateway/+/ventilation/state",
    "smart/platform/+/ventilation/cmd",
    "smart/platform/alerts",
    "smart/gateway/errors",
]

db = None  # connexion PostgreSQL


# ---------- Base de données ----------
def connect_db():
    """Se connecte à PostgreSQL, en réessayant tant que la base est indisponible."""
    global db
    while True:
        try:
            db = pg8000.native.Connection(
                user=DB_USER, password=DB_PASSWORD, host=DB_HOST,
                port=DB_PORT, database=DB_NAME,
            )
            print(f"[OK] Connecté à PostgreSQL ({DB_HOST}:{DB_PORT}/{DB_NAME})")
            return
        except Exception as exc:
            print(f"[ATTENTION] PostgreSQL indisponible ({exc}). Nouvel essai dans 5 s...")
            time.sleep(5)


def execute(sql, **params):
    """Exécute une requête ; en cas de perte de connexion, se reconnecte et réessaie une fois."""
    try:
        db.run(sql, **params)
    except (pg8000.exceptions.InterfaceError, OSError):
        print("[ATTENTION] Connexion PostgreSQL perdue, reconnexion...")
        connect_db()
        db.run(sql, **params)


def save_measurement(d):
    execute(
        """INSERT INTO measurements
           (room_id, ts, temperature, humidity, co2, temperature_avg, humidity_avg, co2_avg)
           VALUES (:room_id, CAST(:ts AS timestamptz), :temperature, :humidity, :co2,
                   :temperature_avg, :humidity_avg, :co2_avg)""",
        room_id=d["room_id"], ts=d["timestamp"],
        temperature=d["temperature"], humidity=d["humidity"], co2=d["co2"],
        temperature_avg=d.get("temperature_avg"), humidity_avg=d.get("humidity_avg"),
        co2_avg=d.get("co2_avg"),
    )


def save_state(d):
    execute(
        """INSERT INTO actuator_states (room_id, device_id, ts, state, mode, source)
           VALUES (:room_id, :device_id, CAST(:ts AS timestamptz), :state, :mode, :source)""",
        room_id=d.get("room_id"), device_id=d.get("device_id"), ts=d.get("timestamp"),
        state=d.get("state"), mode=d.get("mode"), source=d.get("source"),
    )
    print(f"[BD] État : {d.get('room_id')} ventilation {d.get('state')} ({d.get('mode')})")


def save_command(d):
    execute(
        """INSERT INTO commands (room_id, ts, command, mode, source, reason)
           VALUES (:room_id, CAST(:ts AS timestamptz), :command, :mode, :source, :reason)""",
        room_id=d.get("room_id"), ts=d.get("timestamp"), command=d.get("command"),
        mode=d.get("mode"), source=d.get("source"), reason=d.get("reason"),
    )
    print(f"[BD] Commande : {d.get('room_id')} {d.get('command')} ({d.get('reason')})")


def save_alert(d):
    execute(
        """INSERT INTO events (ts, room_id, type, state, message, details)
           VALUES (CAST(:ts AS timestamptz), :room_id, 'alert', :state, :message,
                   CAST(:details AS jsonb))""",
        ts=d.get("timestamp"), room_id=d.get("room_id"), state=d.get("state"),
        message=d.get("message"), details=json.dumps(d, ensure_ascii=False),
    )
    print(f"[BD] Alerte : {d.get('message')}")


def save_error(d):
    execute(
        """INSERT INTO events (ts, room_id, type, state, message, details)
           VALUES (CAST(:ts AS timestamptz), NULL, 'error', NULL, :message,
                   CAST(:details AS jsonb))""",
        ts=d.get("timestamp"), message=d.get("reason"),
        details=json.dumps(d, ensure_ascii=False),
    )
    print(f"[BD] Erreur enregistrée : {d.get('reason')}")


# ---------- MQTT ----------
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"[ERREUR] Connexion MQTT refusée : {reason_code}")
        return
    print(f"[OK] Connecté à Mosquitto ({MQTT_HOST}:{MQTT_PORT})")
    for topic in TOPICS:
        client.subscribe(topic, qos=1)


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        print(f"[IGNORÉ] {msg.topic} : JSON invalide")
        return
    if not isinstance(data, dict):
        return

    topic = msg.topic
    try:
        if topic.startswith("smart/gateway/") and topic.endswith("/data"):
            save_measurement(data)
        elif topic.endswith("/ventilation/state"):
            save_state(data)
        elif topic.startswith("smart/platform/") and topic.endswith("/ventilation/cmd"):
            save_command(data)
        elif topic == "smart/platform/alerts":
            save_alert(data)
        elif topic == "smart/gateway/errors":
            save_error(data)
    except Exception as exc:
        # Une erreur d'enregistrement ne doit jamais arrêter le service
        print(f"[ERREUR] Enregistrement impossible ({topic}) : {exc}")


def main():
    connect_db()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="storage-service")
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)  # authentification MQTT
    client.on_connect = on_connect
    client.on_message = on_message
    client.reconnect_delay_set(min_delay=1, max_delay=10)

    while True:
        try:
            client.connect(MQTT_HOST, MQTT_PORT)
            break
        except OSError:
            print("[ATTENTION] Mosquitto indisponible, nouvel essai dans 5 secondes...")
            time.sleep(5)

    print("[OK] Service de stockage démarré")
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print("\nArrêt du service de stockage.")
        client.disconnect()
        db.close()


if __name__ == "__main__":
    main()
