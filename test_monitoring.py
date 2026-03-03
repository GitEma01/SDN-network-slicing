#!/usr/bin/env python3

"""
Script di test per verificare il funzionamento del monitoring
"""

import time
import subprocess
import requests
import logging
from influxdb_client import InfluxDBClient

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_influxdb_connection():
    """Test connessione InfluxDB"""
    try:
        client = InfluxDBClient(
            url="http://localhost:8086",
            token="your-super-secret-admin-token",
            org="sdn_org"
        )
        
        health = client.health()
        if health.status == "pass":
            logger.info("✅ InfluxDB connessione OK")
            return True
        else:
            logger.error("❌ InfluxDB health check failed")
            return False
            
    except Exception as e:
        logger.error(f"❌ Errore connessione InfluxDB: {e}")
        return False

def test_grafana_connection():
    """Test connessione Grafana"""
    try:
        response = requests.get("http://localhost:3000/api/health", timeout=10)
        if response.status_code == 200:
            logger.info("✅ Grafana connessione OK")
            return True
        else:
            logger.error(f"❌ Grafana status code: {response.status_code}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Errore connessione Grafana: {e}")
        return False

def check_data_in_influxdb():
    """Verifica presenza dati in InfluxDB"""
    try:
        client = InfluxDBClient(
            url="http://localhost:8086",
            token="your-super-secret-admin-token",
            org="sdn_org"
        )
        
        query_api = client.query_api()
        
        # Query per contare i record degli ultimi 5 minuti
        query = '''
        from(bucket: "network_metrics")
            |> range(start: -5m)
            |> group()
            |> count()
        '''
        
        result = query_api.query(query)
        
        total_points = 0
        for table in result:
            for record in table:
                total_points += record.get_value()
        
        if total_points > 0:
            logger.info(f"✅ Trovati {total_points} data points in InfluxDB")
            return True
        else:
            logger.warning("⚠️  Nessun dato trovato in InfluxDB negli ultimi 5 minuti")
            return False
            
    except Exception as e:
        logger.error(f"❌ Errore query InfluxDB: {e}")
        return False

def generate_test_traffic():
    """Genera traffico di test usando Mininet"""
    logger.info("🚦 Generando traffico di test...")
    
    test_commands = [
        "CDN1 ping -c 3 H3",  # Traffico ICMP normale
        "H3 ping -c 3 CDN1",  # Traffico ICMP di ritorno
        "CDN2 ping -c 2 H4",  # Lower slice
        # Traffico UDP normale
        "CDN1 timeout 5 iperf -c H3 -u -t 3 -b 1M &",
        # Traffico video (porta 9999)
        "CDN1 timeout 5 iperf -c H3 -u -p 9999 -t 5 -b 2M &",
    ]
    
    logger.info("💡 Per testare, esegui questi comandi nella CLI di Mininet:")
    for cmd in test_commands:
        logger.info(f"   mininet> {cmd}")
    
    logger.info("⏳ Aspetta 30 secondi dopo aver eseguito i comandi, poi riesegui questo test")

def main():
    """Test completo del sistema di monitoring"""
    logger.info("🧪 Avvio test sistema di monitoring SDN")
    logger.info("="*60)
    
    # Test 1: InfluxDB
    logger.info("1️⃣ Test connessione InfluxDB...")
    influx_ok = test_influxdb_connection()
    
    # Test 2: Grafana
    logger.info("2️⃣ Test connessione Grafana...")
    grafana_ok = test_grafana_connection()
    
    # Test 3: Presenza dati
    logger.info("3️⃣ Test presenza dati...")
    data_ok = check_data_in_influxdb()
    
    # Risultato finale
    logger.info("="*60)
    
    if influx_ok and grafana_ok:
        logger.info("✅ Sistema di monitoring configurato correttamente!")
        logger.info("🌐 Grafana disponibile su: http://localhost:3000")
        logger.info("   Username: admin | Password: admin123")
        logger.info("📊 InfluxDB disponibile su: http://localhost:8086")
        
        if not data_ok:
            generate_test_traffic()
    else:
        logger.error("❌ Problemi nella configurazione del monitoring")
        logger.info("💡 Verifica che Docker Compose sia avviato: docker-compose up -d")
    
    return influx_ok and grafana_ok

if __name__ == "__main__":
    main()
