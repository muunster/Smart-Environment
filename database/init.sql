-- Schéma de la base Smart Environment
-- Exécuté automatiquement par PostgreSQL au premier démarrage du conteneur

CREATE TABLE IF NOT EXISTS rooms (
    room_id     VARCHAR(20) PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    occupation  INTEGER,
    exposition  VARCHAR(20)
);

INSERT INTO rooms (room_id, name, occupation, exposition) VALUES
    ('ROOM_A', 'Salle de cours', 30, 'sud'),
    ('ROOM_B', 'Laboratoire', 12, 'est'),
    ('ROOM_C', 'Bureau administratif', 4, 'nord')
ON CONFLICT (room_id) DO NOTHING;

-- Mesures traitées par la passerelle
CREATE TABLE IF NOT EXISTS measurements (
    id               BIGSERIAL PRIMARY KEY,
    room_id          VARCHAR(20) NOT NULL REFERENCES rooms(room_id),
    ts               TIMESTAMPTZ NOT NULL,
    temperature      REAL,
    humidity         REAL,
    co2              INTEGER,
    temperature_avg  REAL,
    humidity_avg     REAL,
    co2_avg          REAL
);
CREATE INDEX IF NOT EXISTS idx_measurements_room_ts ON measurements (room_id, ts DESC);

-- Commandes envoyées aux actionneurs
CREATE TABLE IF NOT EXISTS commands (
    id        BIGSERIAL PRIMARY KEY,
    room_id   VARCHAR(20) NOT NULL,
    ts        TIMESTAMPTZ NOT NULL DEFAULT now(),
    command   VARCHAR(5)  NOT NULL,
    mode      VARCHAR(10),
    source    VARCHAR(50),
    reason    TEXT
);

-- États réels renvoyés par les actionneurs
CREATE TABLE IF NOT EXISTS actuator_states (
    id         BIGSERIAL PRIMARY KEY,
    room_id    VARCHAR(20) NOT NULL,
    device_id  VARCHAR(50),
    ts         TIMESTAMPTZ NOT NULL DEFAULT now(),
    state      VARCHAR(5) NOT NULL,
    mode       VARCHAR(10),
    source     VARCHAR(50)
);

-- Événements : alertes (changement d'état) et erreurs
CREATE TABLE IF NOT EXISTS events (
    id       BIGSERIAL PRIMARY KEY,
    ts       TIMESTAMPTZ NOT NULL DEFAULT now(),
    room_id  VARCHAR(20),
    type     VARCHAR(20) NOT NULL,
    state    VARCHAR(10),
    message  TEXT,
    details  JSONB
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events (ts DESC);
