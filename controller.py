from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER
from ryu.controller.handler import set_ev_cls
from ryu.ofproto import ofproto_v1_3
from ryu.lib.packet import packet
from ryu.lib.packet import ethernet
from ryu.lib.packet import ether_types
from ryu.lib.packet import arp
from ryu.lib.packet import ipv4
from ryu.lib.packet import udp
import threading
import time
from collections import defaultdict

# CDNs MAC Address definitions 
CDNS_MAC = [
    '00:00:00:00:00:01',  # CDN1
    '00:00:00:00:00:02'   # CDN2  
]

# HOSTs MAC Address definitions 
HOSTS_MAC = [
    '00:00:00:00:00:03',  # H3
    '00:00:00:00:00:04'   # H4
]

# SERVICE SLICING - Costanti
VIDEO_PORT = 9999
VIDEO_PRIORITY = 100
NORMAL_PRIORITY = 10
CAPTURE_PRIORITY = 50
MONITOR_INTERVAL = 5

# PORT MAPPING 
OUT_PORT_MAP = {
    1: {
        CDNS_MAC[0]: 1, CDNS_MAC[1]: 2,
        "to_s2": 3, "to_s4": 4,
    },
    2: {"from_s1": 1, "to_s3": 2, "to_s6_premium": 3},
    3: {"from_s2": 1, "to_s6": 2},
    4: {"from_s1": 1, "to_s5": 2, "to_s6_premium": 3},
    5: {"from_s4": 1, "to_s6": 2},
    6: {
        "from_s3": 1, "from_s2_premium": 2, HOSTS_MAC[0]: 3,
        "from_s5": 4, "from_s4_premium": 5, HOSTS_MAC[1]: 6,
    }
}

class SlicingController(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(SlicingController, self).__init__(*args, **kwargs)
        
        self.CDN1 = CDNS_MAC[0]
        self.CDN2 = CDNS_MAC[1]
        self.H3 = HOSTS_MAC[0]
        self.H4 = HOSTS_MAC[1]
        
        # Strutture per monitoring e service slicing
        self.datapaths = {}
        self.flow_stats = defaultdict(dict)
        self.video_flows = set()
        self.monitor_active = True
        
        # Thread monitoring
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        
        self.logger.info("Controller avviato con topology + service slicing end-to-end + monitoring")

    def _monitor_loop(self):
        while self.monitor_active:
            time.sleep(MONITOR_INTERVAL)
            if self.datapaths:
                self._request_all_flow_stats()
                
    def _request_all_flow_stats(self):
        for dp in self.datapaths.values():
            parser = dp.ofproto_parser
            req = parser.OFPFlowStatsRequest(dp)
            dp.send_msg(req)

    def _print_network_status(self):
        print("\n" + "="*70)
        print(f" NETWORK SLICING STATUS - {time.strftime('%H:%M:%S')}")
        print("="*70)
        
        total_video = total_normal = total_dropped = 0
        
        for dpid, flows in self.flow_stats.items():
            if not flows:
                continue
                
            print(f"\nSWITCH s{dpid}:")
            print("-" * 50)
            
            for flow_key, stats in flows.items():
                if stats['packet_count'] == 0:
                    continue
                    
                # Identifica il tipo di flow in base alle azioni
                if stats['is_video']:
                    flow_type = "VIDEO"
                    total_video += 1
                elif stats['is_dropped']:
                    flow_type = "DROPPED"
                    total_dropped += 1
                else:
                    flow_type = "NORMAL"
                    total_normal += 1
                
                print(f"  {flow_type:7} | {flow_key}")
                print(f"    Bitrate: {stats['bitrate_mbps']:.2f} Mbps")
                print(f"    Packets: {stats['packet_count']} ({stats['pps']:.1f} pps)")
                print(f"    Duration: {stats['duration']:.1f}s")
                print(f"    Priority: {stats['priority']}")
                if stats['is_dropped']:
                    print(f"    Status: BLOCKED")
                print()
        
        print(f"\nSUMMARY:")
        print(f"  Video flows: {total_video}")
        print(f"  Normal flows: {total_normal}")
        print(f"  Dropped flows: {total_dropped}")
        print(f"  Video flows tracked: {len(self.video_flows)}")
        print("="*70)

    def _get_host_name(self, mac):
        mapping = {
            self.CDN1: "CDN1", self.CDN2: "CDN2",
            self.H3: "H3(premium)", self.H4: "H4(premium)"
        }
        return mapping.get(mac, f"({mac[-5:]})")

    # METODI CORE - TOPOLOGY SLICING
    def get_out_port(self, dpid, src_mac, dst_mac):
        if dpid in OUT_PORT_MAP:
            port_map = OUT_PORT_MAP[dpid]
            
            if dst_mac in port_map:
                return port_map[dst_mac]
            
            if dpid == 1:
                if src_mac == self.CDN1 or dst_mac == self.CDN1:
                    return port_map["to_s2"] if dst_mac != self.CDN1 else port_map[src_mac]
                elif src_mac == self.CDN2 or dst_mac == self.CDN2:
                    return port_map["to_s4"] if dst_mac != self.CDN2 else port_map[src_mac]
            elif dpid == 2:
                if src_mac == self.CDN1:
                    return port_map["to_s3"]
                elif dst_mac == self.CDN1:
                    return port_map["from_s1"]
            elif dpid == 3:
                if src_mac == self.CDN1:
                    return port_map["to_s6"]
                elif dst_mac == self.CDN1:
                    return port_map["from_s2"]
            elif dpid == 4:
                if src_mac == self.CDN2:
                    return port_map["to_s5"]
                elif dst_mac == self.CDN2:
                    return port_map["from_s1"]
            elif dpid == 5:
                if src_mac == self.CDN2:
                    return port_map["to_s6"]
                elif dst_mac == self.CDN2:
                    return port_map["from_s4"]
            elif dpid == 6:
                if dst_mac == self.H3:
                    return port_map[self.H3]
                elif dst_mac == self.H4:
                    return port_map[self.H4]
                elif src_mac == self.H3:
                    return port_map["from_s3"]
                elif src_mac == self.H4:
                    return port_map["from_s5"]
        return None

    def is_topology_allowed(self, src_mac, dst_mac):
        allowed_pairs = [
            (self.CDN1, self.H3), (self.H3, self.CDN1),
            (self.CDN2, self.H4), (self.H4, self.CDN2)
        ]
        return (src_mac, dst_mac) in allowed_pairs

    def is_video_allowed(self, src_mac, dst_mac):
        # Traffico video bidirezionale tra slice autorizzate
        return (src_mac, dst_mac) in [
            (self.CDN1, self.H3), (self.H3, self.CDN1),  # Slice 1: CDN1 <-> H3
            (self.CDN2, self.H4), (self.H4, self.CDN2)   # Slice 2: CDN2 <-> H4
        ]

    def add_flow(self, datapath, priority, match, actions, buffer_id=None, idle_timeout=0):
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        
        if buffer_id:
            mod = parser.OFPFlowMod(
                datapath=datapath, buffer_id=buffer_id, priority=priority,
                match=match, instructions=inst, idle_timeout=idle_timeout
            )
        else:
            mod = parser.OFPFlowMod(
                datapath=datapath, priority=priority, match=match,
                instructions=inst, idle_timeout=idle_timeout
            )
        datapath.send_msg(mod)

    def add_mac_flow(self, datapath, src_mac, dst_mac, out_port, priority=NORMAL_PRIORITY):
        parser = datapath.ofproto_parser
        match = parser.OFPMatch(eth_src=src_mac, eth_dst=dst_mac)
        actions = [parser.OFPActionOutput(out_port)]
        self.add_flow(datapath, priority, match, actions)
        
    def add_arp_flow(self, datapath, src_mac, out_port, priority=20):
        parser = datapath.ofproto_parser
        match = parser.OFPMatch(
            eth_type=ether_types.ETH_TYPE_ARP,
            eth_src=src_mac,
            eth_dst="ff:ff:ff:ff:ff:ff"
        )
        actions = [parser.OFPActionOutput(out_port)]
        self.add_flow(datapath, priority, match, actions)

    # SERVICE SLICING - APPROCCIO CORRETTO
    def add_udp_capture_rule(self, datapath, src_mac, dst_mac, out_port):
        """Aggiunge regola per catturare traffico UDP e mandarlo al controller con routing STANDARD"""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        dpid = datapath.id
        
        # USA SEMPRE il percorso standard per le regole UDP capture
        actual_out_port = out_port  # Percorso standard
        route_type = "STANDARD"
        
        # Regola per catturare TUTTO il traffico UDP tra CDN e Host
        match = parser.OFPMatch(
            eth_src=src_mac,
            eth_dst=dst_mac,
            eth_type=ether_types.ETH_TYPE_IP,
            ip_proto=17  # UDP
        )
        
        # Azioni: manda al controller E inoltra sul percorso STANDARD
        actions = [
            parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER),
            parser.OFPActionOutput(actual_out_port)
        ]
        self.add_flow(datapath, CAPTURE_PRIORITY, match, actions)
        
        self.logger.info(f"Regola cattura UDP {route_type} installata su s{dpid}: {src_mac} -> {dst_mac} via porta {actual_out_port}")

    def install_video_flow_rule(self, datapath, src_mac, dst_mac, src_port, dst_port, out_port):
        """Installa regola specifica per flusso video identificato"""
        parser = datapath.ofproto_parser
        
        # Regola molto specifica per il flusso video (5-tuple)
        match = parser.OFPMatch(
            eth_src=src_mac,
            eth_dst=dst_mac,
            eth_type=ether_types.ETH_TYPE_IP,
            ip_proto=17,
            udp_src=src_port,
            udp_dst=dst_port
        )
        
        actions = [parser.OFPActionOutput(out_port)]
        # Timeout di 30 secondi per flussi video
        self.add_flow(datapath, VIDEO_PRIORITY, match, actions, idle_timeout=30)
        
        # Traccia il flusso video
        flow_id = (src_mac, dst_mac, src_port, dst_port)
        self.video_flows.add(flow_id)
        
        self.logger.info(f"REGOLA VIDEO installata su s{datapath.id}: {src_mac}->{dst_mac} {src_port}->{dst_port} via porta {out_port}")

    def install_video_rules_on_all_switches(self, src_mac, dst_mac, src_port, dst_port):
        """Installa regole video su tutti gli switch del percorso per garantire priorità end-to-end sui link premium"""
        
        # Determina il percorso premium in base alla coppia src-dst
        if (src_mac, dst_mac) == (self.CDN1, self.H3):
            # Percorso PREMIUM CDN1 -> H3: s1 -> s2 -> s6 (bypassa s3, usa link premium)
            switches_and_ports = [
                (1, OUT_PORT_MAP[1]["to_s2"]),
                (2, OUT_PORT_MAP[2]["to_s6_premium"]),  # Usa link premium!
                (6, OUT_PORT_MAP[6][self.H3])
            ]
        elif (src_mac, dst_mac) == (self.H3, self.CDN1):
            # Percorso PREMIUM H3 -> CDN1: s6 -> s2 -> s1 (percorso inverso premium)
            switches_and_ports = [
                (6, OUT_PORT_MAP[6]["from_s2_premium"]),  # Usa link premium inverso!
                (2, OUT_PORT_MAP[2]["from_s1"]),
                (1, OUT_PORT_MAP[1][self.CDN1])
            ]
        elif (src_mac, dst_mac) == (self.CDN2, self.H4):
            # Percorso PREMIUM CDN2 -> H4: s1 -> s4 -> s6 (bypassa s5, usa link premium)
            switches_and_ports = [
                (1, OUT_PORT_MAP[1]["to_s4"]),
                (4, OUT_PORT_MAP[4]["to_s6_premium"]),  # Usa link premium!
                (6, OUT_PORT_MAP[6][self.H4])
            ]
        elif (src_mac, dst_mac) == (self.H4, self.CDN2):
            # Percorso PREMIUM H4 -> CDN2: s6 -> s4 -> s1 (percorso inverso premium)
            switches_and_ports = [
                (6, OUT_PORT_MAP[6]["from_s4_premium"]),  # Usa link premium inverso!
                (4, OUT_PORT_MAP[4]["from_s1"]),
                (1, OUT_PORT_MAP[1][self.CDN2])
            ]
        else:
            return
        
        # Installa regole video premium su tutti gli switch del percorso
        for dpid, out_port in switches_and_ports:
            if dpid in self.datapaths:
                self.install_video_flow_rule(
                    self.datapaths[dpid], src_mac, dst_mac, 
                    src_port, dst_port, out_port
                )

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        datapath = ev.msg.datapath
        dpid = datapath.id
        
        self.datapaths[dpid] = datapath
    
        # Disabilita default flooding
        parser = datapath.ofproto_parser
        match = parser.OFPMatch()
        actions = []
        self.add_flow(datapath, 0, match, actions)
    
        # TOPOLOGY SLICING - Regole base per ogni switch
        if dpid == 1:
            # Regole MAC normali per traffico non-UDP
            self.add_mac_flow(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s2"])
            self.add_mac_flow(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid][self.CDN1])
            self.add_arp_flow(datapath, self.CDN1, OUT_PORT_MAP[dpid]["to_s2"])
            
            self.add_mac_flow(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s4"])
            self.add_mac_flow(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid][self.CDN2])
            self.add_arp_flow(datapath, self.CDN2, OUT_PORT_MAP[dpid]["to_s4"])
            
            # SERVICE SLICING - Regole cattura UDP con percorsi STANDARD
            self.add_udp_capture_rule(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s2"])
            self.add_udp_capture_rule(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s4"])
            self.add_udp_capture_rule(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid][self.CDN1])
            self.add_udp_capture_rule(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid][self.CDN2])

        elif dpid == 2:
            # Regole MAC normali per traffico non-UDP
            self.add_mac_flow(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s3"])
            self.add_mac_flow(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s1"])
            self.add_arp_flow(datapath, self.CDN1, OUT_PORT_MAP[dpid]["to_s3"])
            
            # SERVICE SLICING - Regole cattura UDP con percorsi STANDARD
            self.add_udp_capture_rule(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s3"])
            self.add_udp_capture_rule(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s1"])

        elif dpid == 3:
            self.add_mac_flow(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s6"])
            self.add_mac_flow(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s2"])
            self.add_arp_flow(datapath, self.CDN1, OUT_PORT_MAP[dpid]["to_s6"])

        elif dpid == 4:
            self.add_mac_flow(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s5"])
            self.add_mac_flow(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid]["from_s1"])
            self.add_arp_flow(datapath, self.CDN2, OUT_PORT_MAP[dpid]["to_s5"])
            
            # SERVICE SLICING - Regole cattura UDP con percorsi STANDARD
            self.add_udp_capture_rule(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s5"])
            self.add_udp_capture_rule(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid]["from_s1"])

        elif dpid == 5:
            self.add_mac_flow(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s6"])
            self.add_mac_flow(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid]["from_s4"])
            self.add_arp_flow(datapath, self.CDN2, OUT_PORT_MAP[dpid]["to_s6"])

        elif dpid == 6:
            self.add_mac_flow(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid][self.H3])
            self.add_mac_flow(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s3"])
            self.add_mac_flow(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid][self.H4])
            self.add_mac_flow(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid]["from_s5"])
            self.add_arp_flow(datapath, self.CDN1, OUT_PORT_MAP[dpid][self.H3])
            self.add_arp_flow(datapath, self.CDN2, OUT_PORT_MAP[dpid][self.H4])
            
            # SERVICE SLICING - Regole cattura UDP con percorsi STANDARD
            self.add_udp_capture_rule(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid][self.H3])
            self.add_udp_capture_rule(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid][self.H4])
            self.add_udp_capture_rule(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s3"])
            self.add_udp_capture_rule(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid]["from_s5"])
    
        self.logger.info(f"Switch {dpid} configurato con topology e service slicing CORRETTO")

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        msg = ev.msg
        datapath = msg.datapath
        dpid = datapath.id
        
        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocols(ethernet.ethernet)[0]
        
        if eth.ethertype == ether_types.ETH_TYPE_LLDP:
            return
        
        src_mac = eth.src
        dst_mac = eth.dst
        
        # DEBUG: Log ogni pacchetto che arriva
        self.logger.info(f"PACKET_IN DEBUG su s{dpid}: {src_mac} -> {dst_mac}")
        
        # Verifica topology slicing
        if not self.is_topology_allowed(src_mac, dst_mac):
            self.logger.warning(f"TRAFFICO BLOCCATO topology: {src_mac} -> {dst_mac}")
            return

        # Analizza se è traffico UDP (potenzialmente video)
        ip_pkt = pkt.get_protocol(ipv4.ipv4)
        if ip_pkt and ip_pkt.proto == 17:  # UDP
            udp_pkt = pkt.get_protocol(udp.udp)
            if udp_pkt:
                # DEBUG: Log dettagliato per tutto il traffico UDP
                self.logger.info(f"UDP DEBUG: {src_mac} -> {dst_mac}, porta {udp_pkt.src_port} -> {udp_pkt.dst_port}")
                self.logger.info(f"VIDEO_PORT check: dst_port={udp_pkt.dst_port}, VIDEO_PORT={VIDEO_PORT}")
                self.logger.info(f"is_video_allowed check: {self.is_video_allowed(src_mac, dst_mac)}")
                
                # Controlla se è traffico video (porta 9999)
                if udp_pkt.dst_port == VIDEO_PORT and self.is_video_allowed(src_mac, dst_mac):
                    self.logger.info(f"TRAFFICO VIDEO RILEVATO su s{dpid}: {src_mac} -> {dst_mac} porta {udp_pkt.dst_port}")
                    
                    # Installa regole video premium su TUTTI gli switch del percorso
                    self.install_video_rules_on_all_switches(
                        src_mac, dst_mac, udp_pkt.src_port, udp_pkt.dst_port
                    )
                    return
                
                elif udp_pkt.dst_port == VIDEO_PORT and not self.is_video_allowed(src_mac, dst_mac):
                    self.logger.warning(f"VIDEO BLOCCATO direzione: {src_mac} -> {dst_mac}")
                    return
                
                # Altri tipi di traffico UDP (non video)
                self.logger.info(f"TRAFFICO UDP non-video: {src_mac} -> {dst_mac} porta {udp_pkt.dst_port}")

        # Per traffico normale non-UDP, installa regola normale se necessario
        out_port = self.get_out_port(dpid, src_mac, dst_mac)
        if out_port:
            parser = datapath.ofproto_parser
            match = parser.OFPMatch(eth_src=src_mac, eth_dst=dst_mac)
            actions = [parser.OFPActionOutput(out_port)]
            
            self.add_flow(datapath, NORMAL_PRIORITY, match, actions, msg.buffer_id)
            self.logger.info(f"Flow normale su s{dpid}: {src_mac} -> {dst_mac} via porta {out_port}")

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats_reply_handler(self, ev):
        dpid = ev.msg.datapath.id
        
        for stat in ev.msg.body:
            if stat.match.get('eth_src') and stat.match.get('eth_dst'):
                src_mac = stat.match['eth_src']
                dst_mac = stat.match['eth_dst']
                
                duration = stat.duration_sec + (stat.duration_nsec / 1000000000.0)
                if duration > 0:
                    bitrate_bps = (stat.byte_count * 8) / duration
                    pps = stat.packet_count / duration
                else:
                    bitrate_bps = pps = 0

                # FIX: Controllo sicuro delle azioni
                try:
                    has_actions = (len(stat.instructions) > 0 and 
                                  hasattr(stat.instructions[0], 'actions') and
                                  len(stat.instructions[0].actions) > 0)
                    is_video = stat.priority == VIDEO_PRIORITY and has_actions
                    is_dropped = stat.priority == VIDEO_PRIORITY and not has_actions
                except (IndexError, AttributeError):
                    is_video = False
                    is_dropped = False
                
                flow_key = f"{self._get_host_name(src_mac)} -> {self._get_host_name(dst_mac)}"
                
                self.flow_stats[dpid][flow_key] = {
                    'packet_count': stat.packet_count,
                    'byte_count': stat.byte_count,
                    'duration': duration,
                    'bitrate_mbps': bitrate_bps / 1000000,
                    'pps': pps,
                    'priority': stat.priority,
                    'is_video': is_video,
                    'is_dropped': is_dropped
                }
        
        self._print_network_status()

    def stop_monitoring(self):
        self.monitor_active = False
