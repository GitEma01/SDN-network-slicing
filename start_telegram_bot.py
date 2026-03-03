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
