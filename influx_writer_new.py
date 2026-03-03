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
    Versione aggiornata per supportare il dynamic slicing
    """
    
    def __init__(self, url="http://localhost:8086", 
                 token="ntGJqlat8DzP1fK7FaRGX711a--LG5xRqwl8JOnVUs4f7UpufCjMCvrM77PLGb1oRYh8_wgdDktek4KUR8JSbA==", 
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
            logging.info("Connessione InfluxDB stabilita")
            
        except Exception as e:
            logging.error(f"Errore connessione InfluxDB: {e}")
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
            
            # Determina flow type - AGGIUNTO supporto per dynamic
            if stats.get('is_video', False):
                flow_type = "video"
            elif stats.get('is_dynamic', False):
                flow_type = "dynamic"
            elif stats.get('is_dropped', False):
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
                .field("packets_per_second", float(stats.get('pps', 0))) \
                .field("duration_seconds", float(stats['duration'])) \
                .field("priority", int(stats['priority'])) \
                .time(timestamp, WritePrecision.NS)
                
            points.append(point)
        
        # Scrivi batch di points
        if points:
            try:
                self.write_api.write(bucket=self.bucket, org=self.org, record=points)
                logging.info(f"Scritti {len(points)} flow metrics per switch s{dpid}")
            except Exception as e:
                logging.error(f"Errore scrittura InfluxDB: {e}")
    
    def write_switch_summary(self, dpid, total_flows, video_flows, normal_flows, dropped_flows, dynamic_flows=0):
        """Scrive metriche aggregate per switch - AGGIUNTO dynamic_flows"""
        if not self.is_connected():
            return
            
        timestamp = datetime.utcnow()
        
        point = Point("switch_summary") \
            .tag("switch_id", f"s{dpid}") \
            .field("total_flows", int(total_flows)) \
            .field("video_flows", int(video_flows)) \
            .field("normal_flows", int(normal_flows)) \
            .field("dropped_flows", int(dropped_flows)) \
            .field("dynamic_flows", int(dynamic_flows)) \
            .time(timestamp, WritePrecision.NS)
        
        try:
            self.write_api.write(bucket=self.bucket, org=self.org, record=point)
        except Exception as e:
            logging.error(f"Errore scrittura switch summary: {e}")
    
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
            logging.info(f"Evento topologia: {event_type} - {details}")
        except Exception as e:
            logging.error(f"Errore scrittura evento: {e}")
    
    # NUOVE METRICHE per Dynamic Slicing
    def write_premium_link_usage(self, dpid, usage_mbps, capacity_mbps, usage_ratio, available, slice_name):
        """Scrive metriche utilizzo link premium"""
        if not self.is_connected():
            return
            
        point = Point("premium_link_usage") \
            .tag("switch_id", f"s{dpid}") \
            .tag("slice", slice_name) \
            .field("usage_mbps", float(usage_mbps)) \
            .field("capacity_mbps", float(capacity_mbps)) \
            .field("usage_ratio", float(usage_ratio)) \
            .field("available", 1 if available else 0) \
            .time(datetime.utcnow(), WritePrecision.NS)
        
        try:
            self.write_api.write(bucket=self.bucket, org=self.org, record=point)
        except Exception as e:
            logging.error(f"Errore scrittura premium link: {e}")
    
    def write_dynamic_allocation_event(self, dpid, slice_name):
        """Scrive eventi di dynamic allocation"""
        if not self.is_connected():
            return
            
        point = Point("dynamic_allocation_events") \
            .tag("switch_id", f"s{dpid}") \
            .tag("slice", slice_name) \
            .field("allocation_granted", 1) \
            .field("timestamp", time.time()) \
            .time(datetime.utcnow(), WritePrecision.NS)
        
        try:
            self.write_api.write(bucket=self.bucket, org=self.org, record=point)
        except Exception as e:
            logging.error(f"Errore scrittura dynamic allocation: {e}")
    
    def write_preemption_event(self, dpid, slice_name, src_host, dst_host):
        """Scrive eventi di preemption"""
        if not self.is_connected():
            return
            
        point = Point("preemption_events") \
            .tag("switch_id", f"s{dpid}") \
            .tag("slice", slice_name) \
            .tag("src_host", src_host) \
            .tag("dst_host", dst_host) \
            .field("preemption_triggered", 1) \
            .field("timestamp", time.time()) \
            .time(datetime.utcnow(), WritePrecision.NS)
        
        try:
            self.write_api.write(bucket=self.bucket, org=self.org, record=point)
        except Exception as e:
            logging.error(f"Errore scrittura preemption: {e}")
    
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
            logging.info("Connessione InfluxDB chiusa")


class NetworkMetricsCollector:
    """
    Classe per raccogliere metriche dal controller dynamic e inviarle a InfluxDB
    """
    
    def __init__(self, controller_instance):
        self.controller = controller_instance
        self.influx_writer = InfluxDBWriter()
        self.collection_active = True
        
        # Thread per raccolta metriche
        self.metrics_thread = threading.Thread(target=self._metrics_collection_loop, daemon=True)
        self.metrics_thread.start()
        
        logging.info("NetworkMetricsCollector avviato")
    
    def _metrics_collection_loop(self):
        """Loop principale per raccolta metriche"""
        while self.collection_active:
            try:
                self._collect_and_send_metrics()
                time.sleep(10)  # Ogni 10 secondi
            except Exception as e:
                logging.error(f"Errore nel loop metriche: {e}")
                time.sleep(5)
    
    def _collect_and_send_metrics(self):
        """Raccoglie metriche dal controller e le invia a InfluxDB"""
        
        # Per ogni switch con dati
        for dpid, flow_stats in self.controller.flow_stats.items():
            if not flow_stats:
                continue
                
            # Invia statistiche flow dettagliate
            self.influx_writer.write_flow_stats(dpid, flow_stats)
            
            # Calcola e invia statistiche aggregate - AGGIUNTO dynamic flows
            total_flows = len(flow_stats)
            video_flows = sum(1 for stats in flow_stats.values() if stats.get('is_video', False))
            dynamic_flows = sum(1 for stats in flow_stats.values() if stats.get('is_dynamic', False))
            normal_flows = sum(1 for stats in flow_stats.values() 
                             if not stats.get('is_video', False) and not stats.get('is_dropped', False) and not stats.get('is_dynamic', False))
            dropped_flows = sum(1 for stats in flow_stats.values() if stats.get('is_dropped', False))
            
            self.influx_writer.write_switch_summary(dpid, total_flows, video_flows, 
                                                  normal_flows, dropped_flows, dynamic_flows)
        
        # NUOVO: Metriche premium links se controller ha dynamic slicing
        if hasattr(self.controller, 'premium_links'):
            self._collect_premium_link_metrics()
        
        # Metriche globali sui video flows attivi
        self._write_global_metrics()
    
    def _collect_premium_link_metrics(self):
        """Raccoglie metriche link premium"""
        for dpid, link_info in self.controller.premium_links.items():
            slice_name = "upper" if dpid == 2 else "lower"
            usage_ratio = link_info['usage_mbps'] / link_info['capacity_mbps']
            
            self.influx_writer.write_premium_link_usage(
                dpid,
                link_info['usage_mbps'],
                link_info['capacity_mbps'],
                usage_ratio,
                link_info.get('available', True),
                slice_name
            )
    
    def _write_global_metrics(self):
        """Scrive metriche globali sulla rete"""
        active_video_flows = len(self.controller.video_flows)
        total_switches = len(self.controller.datapaths)
        
        # AGGIUNTO: dynamic flows globali se disponibili
        active_dynamic_flows = len(getattr(self.controller, 'dynamic_flows', []))
        
        point = Point("global_metrics") \
            .field("active_video_flows", active_video_flows) \
            .field("active_dynamic_flows", active_dynamic_flows) \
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
            logging.error(f"Errore scrittura metriche globali: {e}")
    
    def stop(self):
        """Ferma la raccolta metriche"""
        self.collection_active = False
        self.influx_writer.close()
        logging.info("NetworkMetricsCollector fermato")

if __name__ == "__main__":
    print("DEBUG: Avvio test InfluxDB...")
    
    try:
        print("DEBUG: Creando writer...")
        writer = InfluxDBWriter()
        print(f"DEBUG: Writer creato, connesso: {writer.is_connected()}")
        
        if writer.is_connected():
            print("DEBUG: Testando scrittura...")
            writer.write_topology_event("test_event", "test_details")
            print("DEBUG: Test completato")
        else:
            print("DEBUG: Connessione fallita")
        
        writer.close()
        
    except Exception as e:
        print(f"DEBUG ERRORE: {e}")
        import traceback
        traceback.print_exc()
