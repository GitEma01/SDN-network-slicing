#!/usr/bin/env python3

"""
Script per debug dei token InfluxDB
"""

import requests
import logging
from influxdb_client import InfluxDBClient

# Configurazione
URL = "http://localhost:8086"
ORG = "sdn_org"
BUCKET = "network_metrics"

# Token da testare
TOKENS_TO_TEST = [
    "your-super-secret-admin-token",
    "ntGJqlat8DzP1fK7FaRGX711a--LG5xRqwl8JOnVUs4f7UpufCjMCvrM77PLGb1oRYh8_wgdDktek4KUR8JSbA=="
]

def test_token_with_requests(token):
    """Test token con requests diretti"""
    print(f"\n🧪 Test token: {token[:20]}...")
    
    headers = {
        'Authorization': f'Token {token}',
        'Content-Type': 'application/json'
    }
    
    try:
        # Test health
        response = requests.get(f'{URL}/health', headers=headers, timeout=10)
        print(f"  Health: {response.status_code}")
        
        # Test buckets
        response = requests.get(f'{URL}/api/v2/buckets?org={ORG}', headers=headers, timeout=10)
        print(f"  Buckets: {response.status_code}")
        
        if response.status_code == 200:
            buckets = response.json().get('buckets', [])
            print(f"  ✅ Token valido - {len(buckets)} bucket trovati")
            return True
        else:
            print(f"  ❌ Token non valido: {response.text[:100]}")
            return False
            
    except Exception as e:
        print(f"  ❌ Errore connessione: {e}")
        return False

def test_token_with_client(token):
    """Test token con InfluxDB client"""
    print(f"\n📡 Test client per token: {token[:20]}...")
    
    try:
        client = InfluxDBClient(url=URL, token=token, org=ORG)
        
        # Test ping
        health = client.ping()
        print(f"  ✅ Client ping OK: {health}")
        
        # Test organizations
        orgs_api = client.organizations_api()
        orgs = orgs_api.find_organizations()
        print(f"  ✅ Organizzazioni: {[org.name for org in orgs]}")
        
        client.close()
        return True
        
    except Exception as e:
        print(f"  ❌ Errore client: {e}")
        return False

def check_influxdb_status():
    """Verifica stato generale InfluxDB"""
    print("🔍 Verifica stato InfluxDB...")
    
    try:
        # Test connessione base
        response = requests.get(f'{URL}/ping', timeout=10)
        print(f"Ping status: {response.status_code}")
        
        # Test API health
        response = requests.get(f'{URL}/health', timeout=10)
        if response.status_code == 200:
            health = response.json()
            print(f"✅ InfluxDB status: {health.get('status', 'unknown')}")
        else:
            print(f"❌ Health check fallito: {response.status_code}")
            
        # Test setup status
        response = requests.get(f'{URL}/api/v2/setup', timeout=10)
        if response.status_code == 200:
            setup = response.json()
            print(f"Setup completato: {not setup.get('allowed', True)}")
        
        return True
        
    except Exception as e:
        print(f"❌ InfluxDB non raggiungibile: {e}")
        return False

def main():
    print("🔧 DEBUG INFLUXDB TOKENS")
    print("=" * 50)
    
    # 1. Verifica stato InfluxDB
    if not check_influxdb_status():
        print("\n❌ InfluxDB non è raggiungibile!")
        print("💡 Soluzione: docker-compose up -d")
        return
    
    # 2. Test entrambi i token
    valid_tokens = []
    
    for token in TOKENS_TO_TEST:
        print(f"\n{'='*50}")
        print(f"🧪 TESTING TOKEN: {token}")
        
        # Test con requests
        requests_ok = test_token_with_requests(token)
        
        # Test con client
        client_ok = test_token_with_client(token)
        
        if requests_ok and client_ok:
            valid_tokens.append(token)
            print(f"✅ TOKEN VALIDO: {token}")
    
    # 3. Risultati
    print(f"\n{'='*50}")
    print("📊 RISULTATI:")
    print(f"Token validi trovati: {len(valid_tokens)}")
    
    if valid_tokens:
        recommended_token = valid_tokens[0]
        print(f"\n💡 RACCOMANDAZIONE:")
        print(f"Usa questo token in influx_writer_new.py:")
        print(f'token="{recommended_token}"')
    else:
        print(f"\n❌ NESSUN TOKEN VALIDO!")
        print(f"💡 Soluzione: Reset database completo")

if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)  # Riduci log noise
    main()
