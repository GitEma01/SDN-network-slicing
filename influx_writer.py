#!/usr/bin/env python3

import threading
import time
from datetime import datetime
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS
import logging

class InfluxDBWriter:
    """
    Classe per scrivere metriche di rete su InfluxDB
    Si integra con il controller esistente senza modificarlo
    """
    
    def __init__(self, url="http://localhost:8086", 
                 token="your-super-secret-admin-token", 
                 org="sdn_org", 
                 bucket="network_metrics"):
        
        self.url = url
        self.token = token
        self.org = org
        self.bucket = bucket
        
        # Client InfluxDB
        try:
            self.client = InfluxDBClient(url=url, token=token, org=org)
            self.write_api = self.client.write_api(write_options=SYNCHRONOUS)
            self.query_api = self.client.query_api()
            
            # Test connessione
            self.client.ping()
            logging.info("✅ Connessione InfluxDB stabilita")
            
        except Exception as e:
            logging.error(f"❌ Errore connessione InfluxDB: {e}")
            self.client = None
    
    def is_connected(self):
        """Verifica se la connessione è attiva"""
        return self.client is not None
    
    def write_flow_stats(self, dpid, flow_stats_dict):
        """
        Scrive statistiche flow su InfluxDB
        Args:
            dpid: Switch datapath ID  
            flow_stats_dict: Dict con statistiche flow dal controller
        """
        if not self.is_connected():
            return
            
        points = []
        timestamp = datetime.utcnow()
        
        for flow_key, stats in flow_stats_dict.items():
            if stats['packet_count'] == 0:
                continue
                
            # Estrai src e dst dal flow_key (formato: "CDN1 -> H3(premium)")
            try:
                src, dst = flow_key.split(" -> ")
                src = src.strip()
                dst = dst.replace("(premium)", "").strip()
            except:
                src = "unknown"
                dst = "unknown"
            
            # Determina slice type basandosi su src/dst
            slice_type = self._determine_slice_type(src, dst)
            
            # Determina flow type
            if stats['is_video']:
                flow_type = "video"
            elif stats['is_dropped']:
                flow_type = "dropped"
            else:
                flow_type = "normal"
            
            # Crea point per InfluxDB
            point = Point("network_flow") \
                .tag("switch_id", f"s{dpid}") \
                .tag("src_host", src) \
                .tag("dst_host", dst) \
                .tag("slice_type", slice_type) \
                .tag("flow_type", flow_type) \
                .field("bitrate_mbps", float(stats['bitrate_mbps'])) \
                .field("packet_count", int(stats['packet_count'])) \
                .field("byte_count", int(stats['byte_count'])) \
                .field("packets_per_second", float(stats['pps'])) \
                .field("duration_seconds", float(stats['duration'])) \
                .field("priority", int(stats['priority'])) \
                .time(timestamp, WritePrecision.NS)
                
            points.append(point)
        
        # Scrivi batch di points
        if points:
            try:
                self.write_api.write(bucket=self.bucket, org=self.org, record=points)
                logging.info(f"📊 Scritti {len(points)} flow metrics per switch s{dpid}")
            except Exception as e:
                logging.error(f"❌ Errore scrittura InfluxDB: {e}")
    
    def write_switch_summary(self, dpid, total_flows, video_flows, normal_flows, dropped_flows):
        """Scrive metriche aggregate per switch"""
        if not self.is_connected():
            return
            
        timestamp = datetime.utcnow()
        
        point = Point("switch_summary") \
            .tag("switch_id", f"s{dpid}") \
            .field("total_flows", int(total_flows)) \
            .field("video_flows", int(video_flows)) \
            .field("normal_flows", int(normal_flows)) \
            .field("dropped_flows", int(dropped_flows)) \
            .time(timestamp, WritePrecision.NS)
        
        try:
            self.write_api.write(bucket=self.bucket, org=self.org, record=point)
        except Exception as e:
            logging.error(f"❌ Errore scrittura switch summary: {e}")
    
    def write_topology_event(self, event_type, details):
        """Scrive eventi di topologia (switch connessi/disconnessi, etc.)"""
        if not self.is_connected():
            return
            
        point = Point("topology_events") \
            .tag("event_type", event_type) \
            .field("details", details) \
            .time(datetime.utcnow(), WritePrecision.NS)
        
        try:
            self.write_api.write(bucket=self.bucket, org=self.org, record=point)
            logging.info(f"📡 Evento topologia: {event_type} - {details}")
        except Exception as e:
            logging.error(f"❌ Errore scrittura evento: {e}")
    
    def _determine_slice_type(self, src, dst):
        """Determina il tipo di slice basandosi su src/dst"""
        if (src == "CDN1" and dst == "H3") or (src == "H3" and dst == "CDN1"):
            return "upper_slice"
        elif (src == "CDN2" and dst == "H4") or (src == "H4" and dst == "CDN2"):
            return "lower_slice"
        else:
            return "unknown_slice"
    
    def close(self):
        """Chiude connessioni InfluxDB"""
        if self.client:
            self.client.close()
            logging.info("🔌 Connessione InfluxDB chiusa")


class NetworkMetricsCollector:
    """
    Classe per raccogliere metriche dal controller e inviarle a InfluxDB
    """
    
    def __init__(self, controller_instance):
        self.controller = controller_instance
        self.influx_writer = InfluxDBWriter()
        self.collection_active = True
        
        # Thread per raccolta metriche
        self.metrics_thread = threading.Thread(target=self._metrics_collection_loop, daemon=True)
        self.metrics_thread.start()
        
        logging.info("📊 NetworkMetricsCollector avviato")
    
    def _metrics_collection_loop(self):
        """Loop principale per raccolta metriche"""
        while self.collection_active:
            try:
                self._collect_and_send_metrics()
                time.sleep(10)  # Ogni 10 secondi
            except Exception as e:
                logging.error(f"❌ Errore nel loop metriche: {e}")
                time.sleep(5)
    
    def _collect_and_send_metrics(self):
        """Raccoglie metriche dal controller e le invia a InfluxDB"""
        
        # Per ogni switch con dati
        for dpid, flow_stats in self.controller.flow_stats.items():
            if not flow_stats:
                continue
                
            # Invia statistiche flow dettagliate
            self.influx_writer.write_flow_stats(dpid, flow_stats)
            
            # Calcola e invia statistiche aggregate
            total_flows = len(flow_stats)
            video_flows = sum(1 for stats in flow_stats.values() if stats['is_video'])
            normal_flows = sum(1 for stats in flow_stats.values() 
                             if not stats['is_video'] and not stats['is_dropped'])
            dropped_flows = sum(1 for stats in flow_stats.values() if stats['is_dropped'])
            
            self.influx_writer.write_switch_summary(dpid, total_flows, video_flows, 
                                                  normal_flows, dropped_flows)
        
        # Metriche globali sui video flows attivi
        self._write_global_metrics()
    
    def _write_global_metrics(self):
        """Scrive metriche globali sulla rete"""
        active_video_flows = len(self.controller.video_flows)
        total_switches = len(self.controller.datapaths)
        
        point = Point("global_metrics") \
            .field("active_video_flows", active_video_flows) \
            .field("total_switches", total_switches) \
            .field("monitor_active", 1 if self.controller.monitor_active else 0) \
            .time(datetime.utcnow(), WritePrecision.NS)
        
        try:
            self.influx_writer.write_api.write(
                bucket=self.influx_writer.bucket, 
                org=self.influx_writer.org, 
                record=point
            )
        except Exception as e:
            logging.error(f"❌ Errore scrittura metriche globali: {e}")
    
    def stop(self):
        """Ferma la raccolta metriche"""
        self.collection_active = False
        self.influx_writer.close()
        logging.info("🛑 NetworkMetricsCollector fermato")
