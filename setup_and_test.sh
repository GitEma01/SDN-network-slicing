#!/bin/bash

# Script di automazione per setup e test completo del monitoring
echo "🚀 Setup automatico SDN Monitoring con InfluxDB + Grafana"
echo "=========================================================="

# Colori per output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Funzione per stampare messaggi colorati
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Step 1: Verifica prerequisiti
print_status "Verifica prerequisiti..."

if ! command -v docker &> /dev/null; then
    print_error "Docker non installato. Installa Docker prima di continuare."
    exit 1
fi

if ! command -v docker-compose &> /dev/null; then
    print_error "Docker Compose non installato. Installa Docker Compose prima di continuare."
    exit 1
fi

if ! command -v python3 &> /dev/null; then
    print_error "Python3 non installato."
    exit 1
fi

print_success "Prerequisiti verificati"

# Step 2: Setup directories
print_status "Creazione struttura directory..."
mkdir -p grafana/dashboards
mkdir -p grafana/datasources
print_success "Directory create"

# Step 3: Avvio servizi Docker
print_status "Avvio servizi InfluxDB e Grafana..."
docker-compose down 2>/dev/null
docker-compose up -d

if [ $? -eq 0 ]; then
    print_success "Servizi Docker avviati"
else
    print_error "Errore nell'avvio dei servizi Docker"
    exit 1
fi

# Step 4: Attesa avvio servizi
print_status "Attesa avvio servizi (30 secondi)..."
sleep 30

# Step 5: Test connessioni
print_status "Test connessioni..."
python3 -c "
import requests
import time

# Test InfluxDB
try:
    response = requests.get('http://localhost:8086/health', timeout=10)
    if response.status_code == 200:
        print('✅ InfluxDB OK')
    else:
        print('❌ InfluxDB KO')
except:
    print('❌ InfluxDB non raggiungibile')

# Test Grafana  
try:
    response = requests.get('http://localhost:3000/api/health', timeout=10)
    if response.status_code == 200:
        print('✅ Grafana OK')
    else:
        print('❌ Grafana KO')
except:
    print('❌ Grafana non raggiungibile')
"

# Step 6: Installazione dipendenze Python
print_status "Installazione dipendenze Python..."
pip3 install -r requirements.txt

if [ $? -eq 0 ]; then
    print_success "Dipendenze installate"
else
    print_error "Errore installazione dipendenze"
    exit 1
fi

# Step 7: Informazioni per l'utente
print_success "Setup completato!"
echo ""
echo "📊 INFORMAZIONI ACCESSO:"
echo "  🌐 Grafana:  http://localhost:3000 (admin/admin123)"
echo "  📈 InfluxDB: http://localhost:8086"
echo ""
echo "🚦 PROSSIMI PASSI:"
echo "  1. Avvia Mininet:        sudo python3 topology.py"
echo "  2. Avvia Controller:     ryu-manager controller_with_monitoring.py" 
echo "  3. Genera traffico in Mininet:"
echo "     mininet> CDN1 ping -c 3 H3"
echo "     mininet> CDN1 iperf -c H3 -u -p 9999 -t 10 -b 2M"
echo "  4. Test monitoring:      python3 test_monitoring.py"
echo ""
echo "🎯 COMANDI TRAFFICO VIDEO CONSIGLIATI:"
echo "  # In Mininet CLI:"
echo "  mininet> CDN1 iperf -s -u -p 9999 &"
echo "  mininet> H3 iperf -c CDN1 -u -p 9999 -t 15 -b 3M"
echo "  mininet> CDN2 iperf -s -u -p 9999 &" 
echo "  mininet> H4 iperf -c CDN2 -u -p 9999 -t 15 -b 2M"
echo ""

# Step 8: Verifica finale
print_status "Verifica finale dei servizi..."
sleep 5

if docker-compose ps | grep -q "Up"; then
    print_success "Tutti i servizi sono attivi"
    
    # Mostra status containers
    echo ""
    echo "📋 STATUS CONTAINERS:"
    docker-compose ps
    
    echo ""
    print_success "🎉 Sistema pronto per il testing!"
    
else
    print_error "Alcuni servizi potrebbero non essere attivi"
    docker-compose ps
fi

echo ""
echo "🛑 Per fermare tutto: docker-compose down"
echo "🔄 Per riavviare: docker-compose restart"
