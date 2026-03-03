#!/usr/bin/env python3

import logging
import asyncio
import time
from datetime import datetime, timedelta
from influxdb_client import InfluxDBClient
import requests
import json
import threading
from typing import Dict, List, Optional

# Configurazione logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class TelegramBot:
    """
    Bot Telegram per monitoraggio SDN Network Slicing
    """
    
    def __init__(self, bot_token: str, chat_id: str, influx_config: dict):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        
        # Configurazione InfluxDB (usa gli stessi parametri del tuo progetto)
        self.influx_config = influx_config
        self.influx_client = None
        self.query_api = None
        
        # Stato monitoraggio
        self.monitoring_active = True
        self.last_stats = {}
        self.last_video_flows = 0
        self.last_dynamic_flows = 0
        self.preemption_count = 0
        
        # Thread per monitoraggio
        self.monitor_thread = None
        
        self._setup_influx_connection()
    
    def _setup_influx_connection(self):
        """Inizializza connessione InfluxDB"""
        try:
            self.influx_client = InfluxDBClient(
                url=self.influx_config['url'],
                token=self.influx_config['token'],
                org=self.influx_config['org']
            )
            self.query_api = self.influx_client.query_api()
            
            # Test connessione
            self.influx_client.ping()
            logger.info("✅ Connessione InfluxDB stabilita")
            
        except Exception as e:
            logger.error(f"❌ Errore connessione InfluxDB: {e}")
            self.influx_client = None
    
    def is_connected(self):
        """Verifica se la connessione è attiva"""
        return self.influx_client is not None
    
    def is_telegram_connected(self):
        """Verifica se il bot Telegram è configurato correttamente"""
        if not hasattr(self, 'bot_token') or not hasattr(self, 'chat_id'):
            return False
        return (self.bot_token != "YOUR_BOT_TOKEN_HERE" and 
                self.chat_id != "YOUR_CHAT_ID_HERE")
    
    def send_message(self, message: str, parse_mode: str = "HTML") -> bool:
        """Invia messaggio Telegram"""
        try:
            url = f"{self.base_url}/sendMessage"
            payload = {
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': parse_mode
            }
            
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            
            logger.info("📤 Messaggio Telegram inviato")
            return True
            
        except Exception as e:
            logger.error(f"❌ Errore invio messaggio: {e}")
            return False
    
    def query_network_stats(self) -> Dict:
        """Query statistiche network da InfluxDB con gestione errori robusta"""
        if not self.query_api:
            return {}
        
        stats = {
            'timestamp': datetime.now(),
            'total_switches': 0,
            'active_video_flows': 0,
            'active_dynamic_flows': 0,
            'switch_stats': {},
            'preemption_events': 0,
            'premium_links': {}
        }
        
        try:
            # Query semplificata per statistiche globali
            global_query = f'''
            from(bucket: "{self.influx_config['bucket']}")
              |> range(start: -5m)
              |> filter(fn: (r) => r._measurement == "global_metrics")
              |> filter(fn: (r) => r._field == "active_video_flows" or r._field == "active_dynamic_flows" or r._field == "total_switches")
              |> last()
              |> yield(name: "global")
            '''
            
            global_result = list(self.query_api.query(global_query))
            
            # Processa risultati globali
            if global_result:
                for table in global_result:
                    for record in table.records:
                        field = record.get_field()
                        value = record.get_value() or 0
                        
                        # Converti tutto a int per evitare conflitti
                        try:
                            value = int(float(value))
                        except:
                            value = 0
                        
                        if field == 'active_video_flows':
                            stats['active_video_flows'] = value
                        elif field == 'active_dynamic_flows':
                            stats['active_dynamic_flows'] = value
                        elif field == 'total_switches':
                            stats['total_switches'] = value
            
            logger.debug("✅ Query globali completate")
            
        except Exception as e:
            logger.warning(f"⚠️ Errore query globali: {e}")
            # Continua con valori di default
        
        try:
            # Query semplificata per switch summary
            switch_query = f'''
            from(bucket: "{self.influx_config['bucket']}")
              |> range(start: -2m)
              |> filter(fn: (r) => r._measurement == "switch_summary")
              |> last()
              |> yield(name: "switches")
            '''
            
            flow_result = list(self.query_api.query(switch_query))
            
            # Processa risultati switch
            if flow_result:
                for table in flow_result:
                    for record in table.records:
                        switch_id = record.values.get('switch_id', 'unknown')
                        field_name = record.get_field()
                        value = record.get_value() or 0
                        
                        # Converti a int
                        try:
                            value = int(float(value))
                        except:
                            value = 0
                        
                        if switch_id not in stats['switch_stats']:
                            stats['switch_stats'][switch_id] = {}
                        
                        stats['switch_stats'][switch_id][field_name] = value
            
            logger.debug("✅ Query switch completate")
            
        except Exception as e:
            logger.warning(f"⚠️ Errore query switch: {e}")
        
        try:
            # Query per eventi preemption (più semplice)
            preemption_query = f'''
            from(bucket: "{self.influx_config['bucket']}")
              |> range(start: -10m)
              |> filter(fn: (r) => r._measurement == "preemption_events")
              |> filter(fn: (r) => r._field == "preemption_triggered")
              |> count(column: "_value")
              |> yield(name: "preemption_count")
            '''
            
            preemption_result = list(self.query_api.query(preemption_query))
            
            if preemption_result:
                for table in preemption_result:
                    for record in table.records:
                        count = record.get_value() or 0
                        try:
                            stats['preemption_events'] = int(float(count))
                        except:
                            stats['preemption_events'] = 0
            
            logger.debug("✅ Query preemption completate")
                        
        except Exception as e:
            logger.warning(f"⚠️ Errore query preemption: {e}")
        
        try:
            # Query per link premium (più semplice)
            premium_query = f'''
            from(bucket: "{self.influx_config['bucket']}")
              |> range(start: -2m)
              |> filter(fn: (r) => r._measurement == "premium_link_usage")
              |> filter(fn: (r) => r._field == "usage_mbps" or r._field == "capacity_mbps" or r._field == "usage_ratio")
              |> last()
              |> yield(name: "premium")
            '''
            
            premium_result = list(self.query_api.query(premium_query))
            
            if premium_result:
                for table in premium_result:
                    for record in table.records:
                        switch_id = record.values.get('switch_id', 'unknown')
                        slice_name = record.values.get('slice', 'unknown')
                        key = f"{switch_id}_{slice_name}"
                        field_name = record.get_field()
                        value = record.get_value() or 0.0
                        
                        if key not in stats['premium_links']:
                            stats['premium_links'][key] = {}
                        
                        stats['premium_links'][key][field_name] = float(value)
            
            logger.debug("✅ Query premium links completate")
                        
        except Exception as e:
            logger.warning(f"⚠️ Errore query premium links: {e}")
        
        # Log statistiche ottenute
        if stats['active_video_flows'] > 0 or stats['active_dynamic_flows'] > 0:
            logger.info(f"📊 Stats: Video={stats['active_video_flows']}, Dynamic={stats['active_dynamic_flows']}, Switches={stats['total_switches']}")
        
        return stats
    
    def format_stats_message(self, stats: Dict) -> str:
        """Formatta messaggio con statistiche"""
        if not stats:
            return "❌ <b>Dati non disponibili</b>"
        
        timestamp = stats['timestamp'].strftime("%H:%M:%S")
        
        # Header
        message = f"🔍 <b>SDN Network Status</b> - {timestamp}\n\n"
        
        # Statistiche globali
        message += f"🌐 <b>Network Overview:</b>\n"
        message += f"├ Switch attivi: {stats['total_switches']}\n"
        message += f"├ Video flows: {stats['active_video_flows']}\n"
        message += f"├ Dynamic flows: {stats['active_dynamic_flows']}\n"
        message += f"└ Preemption events (10m): {stats['preemption_events']}\n\n"
        
        # Stato video traffico
        video_status = "🎥 <b>Video Traffic:</b> "
        if stats['active_video_flows'] > 0:
            video_status += f"🟢 ATTIVO ({stats['active_video_flows']} flows)"
        else:
            video_status += "🔴 INATTIVO"
        message += video_status + "\n\n"
        
        # Stato dynamic allocation
        dynamic_status = "⚡ <b>Dynamic Allocation:</b> "
        if stats['active_dynamic_flows'] > 0:
            dynamic_status += f"🟢 ATTIVO ({stats['active_dynamic_flows']} flows)"
        else:
            dynamic_status += "🔴 INATTIVO"
        message += dynamic_status + "\n\n"
        
        # Stato preemption
        preemption_status = "🚨 <b>Preemption Status:</b> "
        if stats['preemption_events'] > 0:
            preemption_status += f"🟡 RILEVATO ({stats['preemption_events']} eventi)"
        else:
            preemption_status += "🟢 NESSUNO"
        message += preemption_status + "\n\n"
        
        # Dettagli switch (se disponibili)
        if stats['switch_stats']:
            message += "🔀 <b>Switch Details:</b>\n"
            for switch_id, switch_stats in stats['switch_stats'].items():
                total = switch_stats.get('total_flows', 0)
                video = switch_stats.get('video_flows', 0)
                dynamic = switch_stats.get('dynamic_flows', 0)
                
                if total > 0:
                    message += f"├ {switch_id}: {total} flows (V:{video}, D:{dynamic})\n"
            message += "\n"
        
        # Link premium (se disponibili)
        if stats['premium_links']:
            message += "🔗 <b>Premium Links:</b>\n"
            for link_key, link_stats in stats['premium_links'].items():
                usage = link_stats.get('usage_mbps', 0)
                capacity = link_stats.get('capacity_mbps', 6)
                ratio = link_stats.get('usage_ratio', 0) * 100
                
                status_emoji = "🟢" if ratio < 30 else "🟡" if ratio < 80 else "🔴"
                message += f"├ {link_key}: {status_emoji} {usage:.1f}/{capacity} Mbps ({ratio:.1f}%)\n"
        
        return message
    
    def detect_events(self, current_stats: Dict) -> List[str]:
        """Rileva eventi significativi da notificare"""
        events = []
        
        if not self.last_stats:
            self.last_stats = current_stats
            return events
        
        # Nuovo traffico video
        current_video = current_stats.get('active_video_flows', 0)
        if current_video > self.last_video_flows:
            events.append(f"🎥 <b>VIDEO TRAFFIC STARTED</b>\n{current_video} video flows attivi")
        elif current_video == 0 and self.last_video_flows > 0:
            events.append("🎥 <b>VIDEO TRAFFIC ENDED</b>\nNessun video flow attivo")
        
        # Nuova dynamic allocation
        current_dynamic = current_stats.get('active_dynamic_flows', 0)
        if current_dynamic > self.last_dynamic_flows:
            events.append(f"⚡ <b>DYNAMIC ALLOCATION</b>\n{current_dynamic} dynamic flows attivi")
        elif current_dynamic == 0 and self.last_dynamic_flows > 0:
            events.append("⚡ <b>DYNAMIC ALLOCATION ENDED</b>\nNessun dynamic flow attivo")
        
        # Preemption events
        current_preemption = current_stats.get('preemption_events', 0)
        if current_preemption > self.preemption_count:
            new_preemptions = current_preemption - self.preemption_count
            events.append(f"🚨 <b>PREEMPTION DETECTED</b>\n{new_preemptions} nuovi eventi preemption")
        
        # Aggiorna stato
        self.last_video_flows = current_video
        self.last_dynamic_flows = current_dynamic
        self.preemption_count = current_preemption
        self.last_stats = current_stats
        
        return events
    
    def monitoring_loop(self):
        """Loop principale di monitoraggio"""
        logger.info("🤖 Bot Telegram monitoring avviato")
        
        # Messaggio di avvio
        self.send_message("🚀 <b>SDN Network Monitor Bot</b>\n\nBot avviato e pronto per il monitoraggio!")
        
        iteration = 0
        
        while self.monitoring_active:
            try:
                iteration += 1
                
                # Query statistiche
                stats = self.query_network_stats()
                
                if stats:
                    # Rileva eventi
                    events = self.detect_events(stats)
                    
                    # Invia notifiche per eventi
                    for event in events:
                        self.send_message(f"🔔 <b>NETWORK EVENT</b>\n\n{event}")
                        time.sleep(1)  # Evita spam
                    
                    # Report periodico ogni 20 iterazioni (circa 10 minuti con sleep 30s)
                    if iteration % 20 == 0:
                        report = self.format_stats_message(stats)
                        self.send_message(f"📊 <b>PERIODIC REPORT</b>\n\n{report}")
                
                time.sleep(30)  # Check ogni 30 secondi
                
            except Exception as e:
                logger.error(f"❌ Errore nel monitoring loop: {e}")
                time.sleep(60)  # Attesa più lunga in caso di errore
    
    def start_monitoring(self):
        """Avvia il monitoraggio in un thread separato"""
        if self.monitor_thread and self.monitor_thread.is_alive():
            logger.warning("⚠️ Monitoring già attivo")
            return
        
        self.monitoring_active = True
        self.monitor_thread = threading.Thread(target=self.monitoring_loop, daemon=True)
        self.monitor_thread.start()
        
        logger.info("✅ Thread monitoring avviato")
    
    def stop_monitoring(self):
        """Ferma il monitoraggio"""
        self.monitoring_active = False
        
        if self.monitor_thread:
            self.monitor_thread.join(timeout=5)
        
        if self.influx_client:
            self.influx_client.close()
        
        self.send_message("🛑 <b>SDN Network Monitor Bot</b>\n\nMonitoraggio fermato.")
        logger.info("✅ Monitoring fermato")
    
    def send_manual_report(self):
        """Invia report manuale su richiesta"""
        stats = self.query_network_stats()
        if stats:
            report = self.format_stats_message(stats)
            self.send_message(f"📋 <b>MANUAL REPORT</b>\n\n{report}")
        else:
            self.send_message("❌ <b>Impossibile generare report</b>\nDati non disponibili")


def main():
    """Funzione principale per test"""
    
    # CONFIGURAZIONE - MODIFICA QUESTI VALORI
    BOT_TOKEN = "YOUR_BOT_TOKEN_HERE"  # Token del tuo bot
    CHAT_ID = "YOUR_CHAT_ID_HERE"      # Il tuo chat ID
    
    # Configurazione InfluxDB (usa gli stessi del tuo progetto)
    INFLUX_CONFIG = {
        'url': 'http://localhost:8086',
        'token': 'ntGJqlat8DzP1fK7FaRGX711a--LG5xRqwl8JOnVUs4f7UpufCjMCvrM77PLGb1oRYh8_wgdDktek4KUR8JSbA==',
        'org': 'sdn_org',
        'bucket': 'network_metrics'
    }
    
    # Verifica configurazione
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE" or CHAT_ID == "YOUR_CHAT_ID_HERE":
        print("❌ Configurazione non completata!")
        print("Modifica i valori BOT_TOKEN e CHAT_ID in questo script")
        return
    
    # Crea e avvia bot
    bot = TelegramBot(BOT_TOKEN, CHAT_ID, INFLUX_CONFIG)
    
    # Verifica connessione InfluxDB
    if not bot.is_connected():
        print("❌ Impossibile connettersi a InfluxDB")
        print("Verifica che Docker sia avviato: docker-compose up -d")
        return
    
    try:
        bot.start_monitoring()
        
        # Mantieni il programma in esecuzione
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        logger.info("🛑 Arresto richiesto dall'utente")
        bot.stop_monitoring()


if __name__ == "__main__":
    main()
