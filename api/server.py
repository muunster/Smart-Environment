"""
API REST + tableau de bord Web - Smart Environment

Endpoints (tous protégés par authentification HTTP Basic, identifiants dans .env) :
  GET  /                    -> tableau de bord (static/index.html)
  GET  /api/status          -> état courant des 3 salles (mesures, état, ventilation)
  GET  /api/history?minutes=30 -> historique des mesures (PostgreSQL)
  GET  /api/events?limit=20 -> dernières alertes et erreurs
  GET  /api/commands?limit=15 -> dernières commandes envoyées
  POST /api/command         -> commande manuelle {"room_id": "ROOM_A", "action": "ON" | "OFF" | "AUTO"}
"""
import base64
import hmac
import json
import os
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import paho.mqtt.client as mqtt
import pg8000.native
from dotenv import load_dotenv

load_dotenv()  # lit le fichier .env à la racine du projet

# --- Configuration (lue dans .env) ---
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USER = os.getenv("MQTT_USER")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("POSTGRES_DB")
DB_USER = os.getenv("POSTGRES_USER")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD")
API_PORT = int(os.getenv("API_PORT", "8000"))
DASHBOARD_USER = os.getenv("DASHBOARD_USER")
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD")

ROOMS = ["ROOM_A", "ROOM_B", "ROOM_C"]
STATIC_DIR = Path(__file__).parent / "static"

# Dernier état de chaque salle publié par Node-RED (smart/platform/{room}/status)
room_status = {}
status_lock = threading.Lock()
mqtt_client = None


# ---------- Base de données ----------
def db_query(sql, **params):
    """Exécute une requête SELECT et retourne une liste de dictionnaires."""
    conn = pg8000.native.Connection(
        user=DB_USER, password=DB_PASSWORD, host=DB_HOST, port=DB_PORT, database=DB_NAME,
        timeout=5,
    )
    try:
        rows = conn.run(sql, **params)
        columns = [c["name"] for c in (conn.columns or [])]
        return [dict(zip(columns, row)) for row in rows]
    finally:
        conn.close()


def get_status():
    """Assemble l'état courant de chaque salle (base de données + état calculé par Node-RED)."""
    measures = db_query(
        """SELECT DISTINCT ON (m.room_id)
                  m.room_id, r.name, r.occupation, r.exposition, m.ts,
                  m.temperature, m.humidity, m.co2, m.co2_avg
           FROM measurements m JOIN rooms r USING (room_id)
           ORDER BY m.room_id, m.ts DESC"""
    )
    states = db_query(
        """SELECT DISTINCT ON (room_id) room_id, state, mode, ts
           FROM actuator_states ORDER BY room_id, id DESC"""
    )
    by_room = {m["room_id"]: m for m in measures}
    vent_by_room = {s["room_id"]: s for s in states}

    result = []
    for room_id in ROOMS:
        item = dict(by_room.get(room_id, {"room_id": room_id}))
        vent = vent_by_room.get(room_id, {})
        item["ventilation"] = vent.get("state", "INCONNU")
        item["ventilation_mode"] = vent.get("mode", "auto")
        with status_lock:
            platform = room_status.get(room_id, {})
        item["state"] = platform.get("state", "inconnu")
        item["levels"] = platform.get("levels", {})
        result.append(item)
    return result


def get_history(minutes):
    return db_query(
        """SELECT room_id, ts, temperature, humidity, co2
           FROM measurements
           WHERE ts >= now() - (:minutes * interval '1 minute')
           ORDER BY ts""",
        minutes=minutes,
    )


def get_events(limit):
    return db_query(
        "SELECT ts, room_id, type, state, message FROM events ORDER BY id DESC LIMIT :limit",
        limit=limit,
    )


def get_commands(limit):
    return db_query(
        """SELECT ts, room_id, command, mode, source, reason
           FROM commands ORDER BY id DESC LIMIT :limit""",
        limit=limit,
    )


# ---------- MQTT ----------
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"[ERREUR] Connexion MQTT refusée : {reason_code}")
        return
    print(f"[OK] Connecté à Mosquitto ({MQTT_HOST}:{MQTT_PORT})")
    client.subscribe("smart/platform/+/status", qos=1)


def on_message(client, userdata, msg):
    try:
        data = json.loads(msg.payload.decode("utf-8"))
        room_id = msg.topic.split("/")[2]
        with status_lock:
            room_status[room_id] = data
    except Exception as exc:
        print(f"[IGNORÉ] {msg.topic} : {exc}")


def send_command(room_id, action):
    """Publie une commande manuelle vers la passerelle (même chemin que Node-RED)."""
    if action == "AUTO":
        # Retour au mode automatique : on garde l'état actuel, les règles décident ensuite
        rows = db_query(
            "SELECT state FROM actuator_states WHERE room_id = :room_id ORDER BY id DESC LIMIT 1",
            room_id=room_id,
        )
        command = rows[0]["state"] if rows else "OFF"
        mode = "auto"
    else:
        command, mode = action, "manual"

    payload = {
        "room_id": room_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "command": command,
        "mode": mode,
        "source": "dashboard",
        "reason": f"action utilisateur : {action}",
    }
    info = mqtt_client.publish(
        f"smart/platform/{room_id}/ventilation/cmd", json.dumps(payload), qos=1
    )
    info.wait_for_publish(timeout=3)
    if not info.is_published():
        raise ConnectionError("Mosquitto n'a pas confirmé la commande")
    print(f"[COMMANDE] {room_id} : {action} (command={command}, mode={mode})")
    return payload


# ---------- Serveur HTTP ----------
def to_json(data):
    return json.dumps(
        data, ensure_ascii=False,
        default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o),
    ).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # pas de log pour chaque requête (trop verbeux)

    def send_json(self, data, status=200):
        body = to_json(data)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def is_authorized(self):
        """Vérifie l'authentification HTTP Basic."""
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            user, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except Exception:
            return False
        return hmac.compare_digest(user, DASHBOARD_USER) and hmac.compare_digest(
            password, DASHBOARD_PASSWORD
        )

    def require_auth(self):
        if self.is_authorized():
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Smart Environment"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def do_GET(self):
        if not self.require_auth():
            return
        url = urlparse(self.path)
        params = parse_qs(url.query)
        try:
            if url.path in ("/", "/index.html"):
                body = (STATIC_DIR / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif url.path == "/api/status":
                self.send_json(get_status())
            elif url.path == "/api/history":
                minutes = max(1, min(int(params.get("minutes", ["30"])[0]), 1440))
                self.send_json(get_history(minutes))
            elif url.path == "/api/events":
                limit = max(1, min(int(params.get("limit", ["20"])[0]), 200))
                self.send_json(get_events(limit))
            elif url.path == "/api/commands":
                limit = max(1, min(int(params.get("limit", ["15"])[0]), 200))
                self.send_json(get_commands(limit))
            else:
                self.send_json({"error": "introuvable"}, 404)
        except ValueError:
            self.send_json({"error": "paramètre invalide"}, 400)
        except Exception as exc:
            # Base indisponible, etc. : on répond une erreur sans arrêter le serveur
            print(f"[ERREUR] {url.path} : {exc}")
            self.send_json({"error": "service indisponible", "detail": str(exc)}, 503)

    def do_POST(self):
        if not self.require_auth():
            return
        if self.path != "/api/command":
            self.send_json({"error": "introuvable"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            room_id = str(data.get("room_id", "")).upper()
            action = str(data.get("action", "")).upper()
        except (ValueError, json.JSONDecodeError):
            self.send_json({"error": "JSON invalide"}, 400)
            return
        if room_id not in ROOMS or action not in ("ON", "OFF", "AUTO"):
            self.send_json({"error": "room_id ou action invalide"}, 400)
            return
        try:
            self.send_json({"ok": True, "command": send_command(room_id, action)})
        except Exception as exc:
            print(f"[ERREUR] Commande {room_id} {action} : {exc}")
            self.send_json({"error": "commande non envoyée", "detail": str(exc)}, 503)


def main():
    global mqtt_client
    if not DASHBOARD_USER or not DASHBOARD_PASSWORD:
        print("[ERREUR] DASHBOARD_USER et DASHBOARD_PASSWORD doivent être définis dans .env")
        sys.exit(1)

    mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="api-dashboard")
    mqtt_client.username_pw_set(MQTT_USER, MQTT_PASSWORD)  # authentification MQTT
    mqtt_client.on_connect = on_connect
    mqtt_client.on_message = on_message
    mqtt_client.reconnect_delay_set(min_delay=1, max_delay=10)
    mqtt_client.connect_async(MQTT_HOST, MQTT_PORT)  # se reconnecte tout seul si besoin
    mqtt_client.loop_start()

    server = ThreadingHTTPServer(("0.0.0.0", API_PORT), Handler)
    print(f"[OK] Tableau de bord disponible sur http://localhost:{API_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt de l'API.")
        server.shutdown()
        mqtt_client.loop_stop()


if __name__ == "__main__":
    main()
