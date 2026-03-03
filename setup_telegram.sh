#!/bin/bash

# Script di setup per il Bot Telegram SDN Network Monitor

echo "🤖 Setup Bot Telegram per SDN Network Slicing"
echo "============================================="

# Verifica Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python3 non trovato. Installalo prima di continuare."
    exit 1
fi

# Installa dipendenze
echo "📦 Installando dipendenze Python..."
pip3 install -r telegram_requirements.txt

# Crea directory per configurazione
mkdir -p config
mkdir -p logs

# Template file di configurazione
cat > config/telegram_config.py << 'EOF'
#!/usr/bin/env python3

# CONFIGURAZIONE BOT TELEGRAM
# Modifica questi valori con i tuoi dati

# Token del bot ottenuto da @BotFather
BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"

# Chat ID del tuo account Telegram
CHAT_ID = "YOUR_CHAT_ID_HERE"

# Configurazione InfluxDB (deve corrispondere al tuo setup)
INFLUX_CONFIG = {
    'url': 'http://localhost:8086',
    'token': 'ntGJqlat8DzP1fK7FaRGX711a--LG5xRqwl8JOnVUs4f7UpufCjMCvrM77PLGb1oRYh8_wgdDktek4KUR8JSbA==',
    'org': 'sdn_org',
    'bucket': 'network_metrics'
}

# Configurazione monitoraggio
MONITORING_CONFIG = {
    'check_interval_seconds': 30,
    'report_interval_checks': 20,  # Report ogni 20 check (10 minuti)
    'enable_event_notifications': True,
    'enable_periodic_reports': True
}
EOF

echo "📝 File di configurazione creato in: config/telegram_config.py"
echo "⚠️  IMPORTANTE: Modifica il file con i tuoi dati reali!"

# Script di avvio standalone
cat > start_telegram_bot.py << 'EOF'
#!/usr/bin/env python3

"""
Script di avvio per il bot Telegram standalone
"""

import sys
import os
import logging
from datetime import datetime

# Aggiungi path corrente
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from config.telegram_config import BOT_TOKEN, CHAT_ID, INFLUX_CONFIG
    from telegram_bot import TelegramBot
except ImportError as e:
    print(f"❌ Errore import: {e}")
    print("Assicurati di aver configurato config/telegram_config.py")
    sys.exit(1)

# Setup logging
log_filename = f"logs/telegram_bot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_filename),
        logging.StreamHandler(sys.stdout)
    ]
)

def main():
    print("🚀 Avvio Bot Telegram SDN Network Monitor")
    
    # Verifica configurazione
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE" or CHAT_ID == "YOUR_CHAT_ID_HERE":
        print("❌ Configurazione non completata!")
        print("Modifica config/telegram_config.py con i tuoi dati reali")
        return
    
    # Crea bot
    bot = TelegramBot(BOT_TOKEN, CHAT_ID, INFLUX_CONFIG)
    
    # Verifica connessione InfluxDB (metodo corretto)
    if not bot.is_connected():
        print("❌ Impossibile connettersi a InfluxDB")
        print("Verifica che il database sia avviato e accessibile")
        print("💡 Prova: docker-compose up -d")
        return
    
    try:
        bot.start_monitoring()
        print(f"✅ Bot avviato - Log: {log_filename}")
        print("👆 Controlla Telegram per i messaggi del bot")
        print("🛑 Premi Ctrl+C per fermare")
        
        # Mantieni il programma in esecuzione
        import signal
        signal.pause()
        
    except KeyboardInterrupt:
        print("\n🛑 Arresto richiesto dall'utente")
    except Exception as e:
        print(f"❌ Errore: {e}")
    finally:
        bot.stop_monitoring()
        print("✅ Bot fermato")

if __name__ == "__main__":
    main()
EOF

chmod +x start_telegram_bot.py

# Helper per ottenere Chat ID
cat > get_chat_id.py << 'EOF'
#!/usr/bin/env python3

"""
Helper per ottenere il Chat ID del tuo account Telegram
"""

import requests
import sys

def get_chat_id(bot_token):
    """Ottiene il chat ID inviando un messaggio al bot"""
    
    print("📱 Come ottenere il Chat ID:")
    print("1. Apri Telegram")
    print("2. Cerca il tuo bot e avvia una conversazione")
    print("3. Invia un messaggio qualsiasi al bot")
    print("4. Premi INVIO per continuare...")
    input()
    
    try:
        url = f"https://api.telegram.org/bot{bot_token}/getUpdates"
        response = requests.get(url)
        
        if response.status_code == 200:
            data = response.json()
            
            if data['result']:
                for update in data['result']:
                    if 'message' in update:
                        chat_id = update['message']['chat']['id']
                        username = update['message']['from'].get('username', 'N/A')
                        first_name = update['message']['from'].get('first_name', 'N/A')
                        
                        print(f"✅ Chat ID trovato: {chat_id}")
                        print(f"👤 Username: @{username}")
                        print(f"📝 Nome: {first_name}")
                        
                        return str(chat_id)
                
                print("❌ Nessun messaggio trovato")
                print("Assicurati di aver inviato un messaggio al bot")
            else:
                print("❌ Nessun aggiornamento disponibile")
                
        else:
            print(f"❌ Errore API: {response.status_code}")
            
    except Exception as e:
        print(f"❌ Errore: {e}")
    
    return None

def main():
    if len(sys.argv) != 2:
        print("Uso: python3 get_chat_id.py <BOT_TOKEN>")
        sys.exit(1)
    
    bot_token = sys.argv[1]
    chat_id = get_chat_id(bot_token)
    
    if chat_id:
        print(f"\n📋 Aggiungi questa riga al tuo config/telegram_config.py:")
        print(f'CHAT_ID = "{chat_id}"')

if __name__ == "__main__":
    main()
EOF

chmod +x get_chat_id.py

# Script di test connessione
cat > test_telegram.py << 'EOF'
#!/usr/bin/env python3

"""
Script di test per verificare la configurazione Telegram
"""

import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from config.telegram_config import BOT_TOKEN, CHAT_ID, INFLUX_CONFIG
    from telegram_bot import TelegramBot
except ImportError as e:
    print(f"❌ Errore import: {e}")
    sys.exit(1)

def test_telegram():
    print("🧪 Test configurazione Telegram...")
    
    # Verifica configurazione
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ BOT_TOKEN non configurato")
        return False
        
    if CHAT_ID == "YOUR_CHAT_ID_HERE":
        print("❌ CHAT_ID non configurato")
        return False
    
    # Test bot
    bot = TelegramBot(BOT_TOKEN, CHAT_ID, INFLUX_CONFIG)
    
    # Test messaggio
    success = bot.send_message("🧪 <b>TEST MESSAGE</b>\n\nConfigurazione Telegram OK!")
    
    if success:
        print("✅ Messaggio di test inviato con successo!")
        print("👆 Controlla Telegram per il messaggio")
        return True
    else:
        print("❌ Errore invio messaggio")
        return False

def test_influx():
    print("🧪 Test connessione InfluxDB...")
    
    bot = TelegramBot(BOT_TOKEN, CHAT_ID, INFLUX_CONFIG)
    
    if bot.is_connected():
        print("✅ Connessione InfluxDB OK!")
        
        # Test query
        stats = bot.query_network_stats()
        if stats:
            print(f"✅ Query dati OK! Trovati dati per {len(stats.get('switch_stats', {}))} switch")
        else:
            print("⚠️ Nessun dato trovato (normale se la rete non è attiva)")
        
        return True
    else:
        print("❌ Connessione InfluxDB fallita")
        return False

def main():
    print("🔍 Test completo configurazione SDN Telegram Bot")
    print("=" * 50)
    
    telegram_ok = test_telegram()
    print()
    influx_ok = test_influx()
    
    print("\n📊 RISULTATI TEST:")
    print(f"Telegram: {'✅ OK' if telegram_ok else '❌ ERRORE'}")
    print(f"InfluxDB: {'✅ OK' if influx_ok else '❌ ERRORE'}")
    
    if telegram_ok and influx_ok:
        print("\n🎉 Configurazione completa! Il bot è pronto per l'uso.")
    else:
        print("\n⚠️ Correggi gli errori prima di avviare il bot.")

if __name__ == "__main__":
    main()
EOF

chmod +x test_telegram.py

echo ""
echo "✅ Setup completato!"
echo ""
echo "📋 PROSSIMI PASSI:"
echo "1. Crea il bot su Telegram con @BotFather"
echo "2. Modifica config/telegram_config.py con i tuoi dati"
echo "3. Usa: python3 get_chat_id.py <BOT_TOKEN> per ottenere il Chat ID"
echo "4. Testa: python3 test_telegram.py"
echo "5. Avvia: python3 start_telegram_bot.py"
echo ""
echo "📁 File creati:"
echo "├── config/telegram_config.py (da modificare)"
echo "├── start_telegram_bot.py (avvio bot standalone)"
echo "├── get_chat_id.py (helper Chat ID)"
echo "├── test_telegram.py (test configurazione)"
echo "└── logs/ (directory log)"
