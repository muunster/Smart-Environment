# Smart Environment — Surveillance et régulation environnementale

## 1. Présentation du projet

**Smart Environment** est une plateforme IoT de surveillance et de régulation environnementale développée dans le cadre du module **Cloud Computing et Internet des Objets (IoT)** — S5, Informatique Appliquée.

Le projet consiste à concevoir une infrastructure IoT capable de surveiller les conditions environnementales de plusieurs salles à travers des capteurs virtuels, de traiter les données collectées et de commander automatiquement des actionneurs de régulation.

La plateforme repose sur une architecture distribuée composée de plusieurs services conteneurisés avec Docker Compose.

### Objectifs

- Surveiller les conditions environnementales de plusieurs salles.
- Collecter les mesures de température, d'humidité et de CO₂.
- Transmettre les données à travers une passerelle IoT (Edge Gateway).
- Détecter les situations anormales et générer des alertes.
- Commander automatiquement les systèmes de ventilation.
- Permettre le pilotage manuel des actionneurs.
- Stocker les mesures et les événements dans une base de données persistante.
- Visualiser les données et leur historique depuis une interface Web.

## 2. Architecture du système

La plateforme suit une architecture IoT en plusieurs couches :

### 2.1. Couche des objets IoT

Les capteurs virtuels simulent les conditions environnementales de trois salles :

| Identifiant | Salle | Occupation | Exposition |
|---|---|---:|---|
| ROOM_A | Salle de cours | 30 | Sud |
| ROOM_B | Laboratoire | 12 | Est |
| ROOM_C | Bureau administratif | 4 | Nord |

Chaque salle dispose de mesures simulées :
- Température (°C).
- Humidité (%).
- Dioxyde de carbone (CO₂ en ppm).

Les mesures sont générées périodiquement et transmises au système via MQTT.

### 2.2. Couche passerelle Edge

La passerelle développée en Python assure :
- La réception des données des capteurs.
- La validation des messages JSON.
- La vérification des valeurs mesurées.
- Le filtrage et le calcul des moyennes glissantes.
- Le transfert des données traitées vers la plateforme.
- Le relais des commandes destinées aux actionneurs.

### 2.3. Couche de communication

La communication entre les différents composants est assurée par le protocole MQTT à travers **Eclipse Mosquitto**.

Les messages sont organisés selon des topics permettant de distinguer les mesures, les commandes, les états des actionneurs et les événements.

### 2.4. Couche plateforme

Node-RED assure le traitement métier et l'automatisation :
- Analyse des mesures environnementales.
- Évaluation des seuils.
- Détermination des états des salles.
- Déclenchement des alertes.
- Gestion de la régulation automatique.
- Transmission des commandes aux actionneurs.

### 2.5. Couche stockage

PostgreSQL assure la conservation des données :
- Mesures environnementales.
- États des actionneurs.
- Commandes envoyées.
- Alertes et erreurs.

Les données sont conservées grâce aux volumes Docker.

### 2.6. Couche application

Une interface Web permet de consulter :
- Les valeurs courantes des trois salles.
- L'historique des mesures.
- L'état des systèmes de ventilation.
- Les alertes et événements.
- L'historique des commandes.

Une API REST permet également de consulter les données et de commander les actionneurs.

## 3. Technologies utilisées

| Technologie | Rôle |
|---|---|
| Python | Simulation, passerelle, stockage et API |
| MQTT | Communication IoT |
| Eclipse Mosquitto | Broker MQTT |
| Node-RED | Traitement et automatisation |
| PostgreSQL | Base de données relationnelle |
| Docker | Conteneurisation |
| Docker Compose | Orchestration des services |
| HTML / CSS / JavaScript | Interface Web |

## 4. Structure du projet

```text
Smart-Environment/
│
├── actuators/
│   └── ventilation.py
│
├── api/
│   ├── server.py
│   └── static/
│
├── database/
│   ├── init.sql
│   └── storage.py
│
├── gateway/
│   └── gateway.py
│
├── mosquitto/
│   └── config/
│       └── mosquitto.conf
│
├── nodered/
│   └── settings.js
│
├── sensors/
│   └── simulator.py
│
├── tools/
│
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## 5. Installation et configuration

### 5.1. Prérequis

Avant de lancer le projet, installer :

- Docker Desktop.
- Docker Compose.
- Git.

Vérifier les installations :

```bash
docker --version
docker compose version
git --version
```

### 5.2. Cloner le dépôt

```bash
git clone https://github.com/muunster/Smart-Environment.git
```

Accéder au répertoire :

```bash
cd Smart-Environment
```

### 5.3. Configurer les variables d'environnement

Créer le fichier `.env` à partir du fichier d'exemple :

Sous Windows PowerShell :

```powershell
Copy-Item .env.example .env
```

Modifier ensuite le fichier `.env` et remplacer les mots de passe de démonstration par des mots de passe personnels et sécurisés.

Les variables principales concernent :

- PostgreSQL : nom de la base, utilisateur et mot de passe.
- MQTT : utilisateur et mot de passe du broker.
- Node-RED : identifiants d'accès.
- API : identifiants du tableau de bord.

**Important :** le fichier `.env` ne doit jamais être publié sur GitHub.

## 6. Lancement de la plateforme

À la racine du projet, exécuter :

```bash
docker compose up -d --build
```

Cette commande construit les images nécessaires et démarre les différents services.

Vérifier leur état :

```bash
docker compose ps
```

Consulter les journaux :

```bash
docker compose logs -f
```

Consulter les journaux d'un service particulier :

```bash
docker compose logs -f simulator
docker compose logs -f gateway
docker compose logs -f storage
docker compose logs -f nodered
```

## 7. Accès aux interfaces

Une fois les services démarrés :

| Service | Adresse |
|---|---|
| Tableau de bord Web | http://localhost:8000 |
| API REST | http://localhost:8000/api/status |
| Éditeur Node-RED | http://localhost:1880 |
| Broker MQTT | localhost:1883 |
| PostgreSQL | localhost:5432 |

Les interfaces Web sont protégées par authentification.

Les identifiants sont définis dans le fichier `.env`.

## 8. Fonctionnalités principales

### 8.1. Surveillance environnementale

Les capteurs virtuels produisent régulièrement des mesures pour les trois salles.

Les données comprennent :
- L'identifiant de la salle.
- Le nom de la salle.
- L'horodatage UTC.
- La température.
- L'humidité.
- Le CO₂.

### 8.2. Traitement Edge

La passerelle effectue une validation des données reçues et calcule des moyennes glissantes avant leur transmission à la plateforme.

Les messages invalides sont rejetés et enregistrés comme erreurs sans interrompre le fonctionnement de la passerelle.

### 8.3. Régulation automatique

La plateforme analyse les mesures environnementales et applique des règles de régulation.

La ventilation peut être activée lorsque les conditions environnementales dépassent les seuils définis.

Lorsque les conditions redeviennent normales, le système peut désactiver automatiquement la ventilation.

### 8.4. Commande manuelle

L'utilisateur peut commander la ventilation depuis l'interface Web.

Les actions disponibles sont :

- ON : activation de la ventilation.
- OFF : désactivation de la ventilation.
- AUTO : retour au pilotage automatique.

L'actionneur publie ensuite son état réel sur MQTT.

### 8.5. Persistance des données

Les données sont enregistrées dans PostgreSQL.

Les principales tables sont :

| Table | Description |
|---|---|
| rooms | Informations des salles |
| measurements | Mesures environnementales |
| actuator_states | États des actionneurs |
| commands | Historique des commandes |
| events | Alertes et erreurs |

## 9. Sécurité

La plateforme intègre plusieurs mesures de sécurité :

- Authentification MQTT obligatoire.
- Désactivation des connexions MQTT anonymes.
- Authentification HTTP Basic pour l'API et le tableau de bord.
- Authentification de l'interface Node-RED.
- Stockage des identifiants dans `.env`.
- Protection des données PostgreSQL.
- Exposition locale du port PostgreSQL.

## 10. Tests et démonstration

Les tests permettent de vérifier le fonctionnement de chaque composant.

| Test | Objectif |
|---|---|
| Démarrage Docker Compose | Vérifier le lancement des services |
| Simulation des capteurs | Vérifier la génération des mesures |
| Communication MQTT | Vérifier la transmission des messages |
| Passerelle Edge | Vérifier la validation et le traitement |
| Stockage PostgreSQL | Vérifier la persistance des données |
| Régulation automatique | Vérifier les commandes des actionneurs |
| Commande manuelle | Vérifier le pilotage depuis l'interface |
| Gestion des erreurs | Vérifier le rejet des messages invalides |
| Sécurité | Vérifier les accès authentifiés |

### Scénario de démonstration

1. Démarrer tous les services avec Docker Compose.
2. Accéder au tableau de bord.
3. Observer les mesures des trois salles.
4. Provoquer une dégradation simulée dans une salle.
5. Observer la détection de l'anomalie et la génération de l'alerte.
6. Vérifier l'activation automatique de la ventilation.
7. Observer le retour à des conditions normales.
8. Vérifier la désactivation de la ventilation.
9. Consulter l'historique des mesures, commandes et événements.

## 11. Arrêt de la plateforme

Pour arrêter les conteneurs :

```bash
docker compose down
```

Cette commande conserve les volumes de données.

Pour supprimer également les volumes persistants :

```bash
docker compose down -v
```

**Attention :** cette dernière commande supprime les données conservées dans les volumes Docker.

## 12. Conclusion

Smart Environment met en œuvre une architecture IoT complète permettant la surveillance et la régulation environnementale de plusieurs salles.

L'association de Python, MQTT, Node-RED, PostgreSQL et Docker Compose permet de réaliser une chaîne IoT de bout en bout intégrant la simulation des objets connectés, le traitement Edge, la communication bidirectionnelle, le stockage des données et la supervision.

Ce projet constitue une application pratique des concepts étudiés dans le module Cloud Computing et Internet des Objets.
