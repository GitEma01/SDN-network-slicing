#!/usr/bin/env python3

"""
Controller with Monitoring che eredita dal controller dynamic
Approccio pulito basato sui file esistenti
"""

import logging
import threading
import time
import influx_writer_new
# Import del controller dynamic funzionante (sostituisci con il nome del tuo file)
from controller_dynamic import SlicingController as DynamicSlicingController
from ryu.controller import ofp_event
from ryu.controller.handler import set_ev_cls, MAIN_DISPATCHER, CONFIG_DISPATCHER

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

class MonitoredDynamicSlicingController(DynamicSlicingController):
    """
    Estende il controller dynamic aggiungendo monitoring InfluxDB
    """
    
    def __init__(self, *args, **kwargs):
        # Inizializza il controller dynamic
        super(MonitoredDynamicSlicingController, self).__init__(*args, **kwargs)
        print("DEBUG: MonitoredDynamicSlicingController __init__ chiamato")
        # Aggiungi componente monitoring
        self.metrics_collector = None
        self.influx_writer = None
        
        try:
            print("DEBUG: Tentando import influx_writer_new")
            from influx_writer_new import NetworkMetricsCollector, InfluxDBWriter
            print("DEBUG: Import riuscito")
            self.influx_writer = InfluxDBWriter()
            print(f"DEBUG: InfluxDBWriter creato, connesso: {self.influx_writer.is_connected()}")
            # Inizializza collector dopo delay
            def delayed_init():
                time.sleep(3)
                try:
                    self.metrics_collector = NetworkMetricsCollector(self)
                    logging.info("Monitoring InfluxDB attivato per DYNAMIC controller!")
                except Exception as e:
                    logging.error(f"Errore inizializzazione metrics collector: {e}")
            
            init_thread = threading.Thread(target=delayed_init, daemon=True)
            init_thread.start()
            
        except ImportError as e:
            print(f"DEBUG: Errore completo: {e}")
            logging.warning(f"InfluxDB non disponibile - monitoring disabilitato: {e}")
        except Exception as e:
            logging.error(f"Errore setup InfluxDB: {e}")
        
        logging.info("MonitoredDynamicSlicingController inizializzato")
    
    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        """Override con logging eventi topologia"""
        # Chiama il metodo del controller dynamic
        super(MonitoredDynamicSlicingController, self).switch_features_handler(ev)
        
        # Aggiungi logging se InfluxDB disponibile
        if self.influx_writer and self.influx_writer.is_connected():
            dpid = ev.msg.datapath.id
            self.influx_writer.write_topology_event(
                "dynamic_switch_connected", 
                f"Dynamic Switch s{dpid} connesso con monitoring"
            )
        
        logging.info(f"Switch s{ev.msg.datapath.id} connesso con monitoring")
    
    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        """Override con logging eventi traffico"""
        msg = ev.msg
        datapath = msg.datapath
        dpid = datapath.id
        
        # Estrai info pacchetto per logging
        from ryu.lib.packet import packet, ethernet, ipv4, udp
        
        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocols(ethernet.ethernet)[0]
        
        src_mac = eth.src
        dst_mac = eth.dst
        
        # Analizza tipo traffico per monitoring
        ip_pkt = pkt.get_protocol(ipv4.ipv4)
        if ip_pkt and ip_pkt.proto == 17:  # UDP
            udp_pkt = pkt.get_protocol(udp.udp)
            if udp_pkt:
                is_video = (udp_pkt.dst_port == 9999)
                is_normal = (udp_pkt.dst_port == 800)
                
                # Log eventi interessanti se InfluxDB disponibile
                if self.influx_writer and self.influx_writer.is_connected():
                    if is_video:
                        self.influx_writer.write_topology_event(
                            "video_traffic_detected",
                            f"s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]} porta {udp_pkt.dst_port}"
                        )
                    elif is_normal:
                        self.influx_writer.write_topology_event(
                            "normal_udp_traffic",
                            f"s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]} porta {udp_pkt.dst_port}"
                        )
        
        # Chiama il metodo del controller dynamic
        super(MonitoredDynamicSlicingController, self).packet_in_handler(ev)
    
    def _trigger_video_preemption(self, src_mac, dst_mac):
        """Override con logging preemption events"""
        # Log evento preemption
        if self.influx_writer and self.influx_writer.is_connected():
            target_switch = 2 if (src_mac == self.CDN1 or dst_mac == self.CDN1) else 4
            slice_name = "upper" if target_switch == 2 else "lower"
            
            src_host = "CDN1" if src_mac == self.CDN1 else "CDN2" if src_mac == self.CDN2 else "H3" if src_mac == self.H3 else "H4"
            dst_host = "CDN1" if dst_mac == self.CDN1 else "CDN2" if dst_mac == self.CDN2 else "H3" if dst_mac == self.H3 else "H4"
            
            self.influx_writer.write_preemption_event(target_switch, slice_name, src_host, dst_host)
        
        logging.warning(f"PREEMPTION: Video {src_mac[-5:]} -> {dst_mac[-5:]} - logged to InfluxDB")
        
        # Chiama il metodo del controller dynamic
        super(MonitoredDynamicSlicingController, self)._trigger_video_preemption(src_mac, dst_mac)
    
    def _force_install_dynamic_rules(self, dpid):
        """Override con logging dynamic allocation"""
        flows_before = len(self.dynamic_flows)
        
        # Chiama metodo del controller dynamic
        super(MonitoredDynamicSlicingController, self)._force_install_dynamic_rules(dpid)
        
        # Se sono stati aggiunti flussi dinamici, logga evento
        flows_after = len(self.dynamic_flows)
        if flows_after > flows_before and self.influx_writer and self.influx_writer.is_connected():
            slice_name = "upper" if dpid == 2 else "lower"
            self.influx_writer.write_dynamic_allocation_event(dpid, slice_name)
            logging.info(f"Dynamic allocation granted on s{dpid} - logged to InfluxDB")
    
    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_reply_handler(self, ev):
        """Override con logging premium link stats"""
        # Chiama il metodo del controller dynamic
        super(MonitoredDynamicSlicingController, self).port_stats_reply_handler(ev)
        
        # Log premium link usage se disponibile
        dpid = ev.msg.datapath.id
        if (dpid in getattr(self, 'premium_links', {}) and 
            self.influx_writer and self.influx_writer.is_connected()):
            
            link_info = self.premium_links[dpid]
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
        
        logging.debug(f"Premium link stats updated for s{dpid}")
    
    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats_reply_handler(self, ev):
        """Override con logging flow stats"""
        # Chiama il metodo del controller dynamic
        super(MonitoredDynamicSlicingController, self).flow_stats_reply_handler(ev)
        
        # Log aggiuntivo per dynamic flows se presenti
        dpid = ev.msg.datapath.id
        if dpid in self.flow_stats:
            dynamic_count = sum(1 for stats in self.flow_stats[dpid].values() 
                               if stats.get('is_dynamic', False))
            video_count = sum(1 for stats in self.flow_stats[dpid].values() 
                             if stats.get('is_video', False))
            
            if dynamic_count > 0 or video_count > 0:
                logging.info(f"s{dpid} Activity: Video={video_count}, Dynamic={dynamic_count}")
    
    def stop_monitoring(self):
        """Estende il metodo per cleanup completo"""
        # Ferma il monitoring del controller dynamic
        super(MonitoredDynamicSlicingController, self).stop_monitoring()
        
        # Ferma il metrics collector se presente
        if self.metrics_collector:
            try:
                self.metrics_collector.stop()
            except Exception as e:
                logging.error(f"Errore stopping metrics collector: {e}")
        
        # Chiudi connessione InfluxDB se presente
        if self.influx_writer:
            try:
                self.influx_writer.close()
            except Exception as e:
                logging.error(f"Errore closing InfluxDB: {e}")
        
        logging.info("Dynamic monitoring completo fermato")


if __name__ == '__main__':
    """
    Script di avvio per il controller dynamic con monitoring
    """
    from ryu.cmd import manager
    import sys
    
    # Configura Ryu per usare il nostro controller
    sys.argv.append('controller_with_monitoring_new')
    sys.argv.append('--verbose')
    
    logging.info("Avvio Controller SDN DYNAMIC con monitoring InfluxDB")
    
    try:
        manager.main()
    except KeyboardInterrupt:
        logging.info("Controller fermato dall'utente")
    except Exception as e:
        logging.error(f"Errore controller: {e}")
        raise
