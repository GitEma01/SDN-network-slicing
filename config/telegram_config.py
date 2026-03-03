#!/usr/bin/env python3

# CONFIGURAZIONE BOT TELEGRAM
# Modifica questi valori con i tuoi dati

# Token del bot ottenuto da @BotFather
BOT_TOKEN = "7985967494:AAGV7CA_YBxWWzd4_sLtXbuFWWalBfYIGng"

# Chat ID del tuo account Telegram
CHAT_ID = "941620784"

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
