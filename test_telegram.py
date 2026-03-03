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
