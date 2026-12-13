# Image commune à tous les services Python du projet
FROM python:3.12-slim

# Affiche les print() immédiatement dans "docker compose logs"
ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY sensors/ sensors/
COPY gateway/ gateway/
COPY actuators/ actuators/
COPY database/ database/
COPY api/ api/
