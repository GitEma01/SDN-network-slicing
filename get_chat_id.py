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
