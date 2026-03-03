#!/bin/bash

echo "🔄 Reset completo InfluxDB..."

# 1. Ferma tutti i container
echo "🛑 Fermando container..."
docker-compose down

# 2. Rimuovi TUTTI i volumi (questo cancella i dati esistenti)
echo "🗑️ Rimuovendo volumi InfluxDB..."
docker volume rm $(docker volume ls -q | grep influx) 2>/dev/null || echo "Nessun volume InfluxDB trovato"
docker volume rm $(docker volume ls -q | grep grafana) 2>/dev/null || echo "Nessun volume Grafana trovato"

# 3. Rimuovi eventuali container orfani
echo "🧹 Pulizia container..."
docker container prune -f
docker system prune -f

# 4. Riavvia tutto
echo "🚀 Riavvio container con setup pulito..."
docker-compose up -d

# 5. Aspetta inizializzazione
echo "⏳ Aspettando inizializzazione InfluxDB (30 secondi)..."
sleep 30

# 6. Verifica stato
echo "🔍 Verifica stato:"
docker-compose ps

echo "✅ Reset completato!"
echo "📊 Test: http://localhost:8086 (admin/password123)"
echo "📈 Grafana: http://localhost:3000 (admin/admin123)"
