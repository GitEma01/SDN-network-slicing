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
DYNAMIC_PRIORITY = 90    # AUMENTATA per prevalere su tutto
CAPTURE_PRIORITY = 60
ARP_PRIORITY = 20
MONITOR_INTERVAL = 3
DYNAMIC_CHECK_INTERVAL = 2  # Ogni 2 secondi

# DYNAMIC SLICING - Parametri
BANDWIDTH_THRESHOLD = 0.3  # 30% - MOLTO BASSA per attivazione facile
PREEMPTION_THRESHOLD = 0.8
PREMIUM_LINK_CAPACITY_MBPS = 6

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
        
        print("🚀 AVVIO CONTROLLER DYNAMIC DEBUG VERSION")
        
        self.CDN1 = CDNS_MAC[0]
        self.CDN2 = CDNS_MAC[1]
        self.H3 = HOSTS_MAC[0]
        self.H4 = HOSTS_MAC[1]
        
        # Strutture per monitoring
        self.datapaths = {}
        self.flow_stats = defaultdict(dict)
        self.video_flows = set()
        self.monitor_active = True
        self.dynamic_flows = set()
        self.pending_preemptions = set()
        
        # DEBUG: Contatori per verificare chiamate
        self.dynamic_check_count = 0
        self.manual_rules_installed = False
        
        # DYNAMIC SLICING - Strutture dati
        self.premium_links = {
            2: {
                'port': 3, 
                'usage_mbps': 0.0, 
                'capacity_mbps': PREMIUM_LINK_CAPACITY_MBPS,
                'last_bytes': 0, 
                'last_time': time.time(),
                'available': True,
                'force_active': True  # DEBUG: Forza sempre attivo
            },
            4: {
                'port': 3, 
                'usage_mbps': 0.0, 
                'capacity_mbps': PREMIUM_LINK_CAPACITY_MBPS,
                'last_bytes': 0, 
                'last_time': time.time(),
                'available': True,
                'force_active': True
            },
        }
        
        print("📊 Strutture dati inizializzate")
        
        # AVVIO THREAD CON DELAY E DEBUG
        self._start_threads_delayed()
        
        print("✅ Controller inizializzato - in attesa thread startup")

    def _start_threads_delayed(self):
        """Avvia thread con delay per debug"""
        def thread_startup():
            print("⏳ Thread startup - attesa 3 secondi...")
            time.sleep(3)
            
            print("🧵 Avvio thread monitoring...")
            self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
            self.monitor_thread.start()
            
            print("🧵 Avvio thread dynamic slicing...")
            self.dynamic_thread = threading.Thread(target=self._dynamic_slicing_loop, daemon=True)
            self.dynamic_thread.start()
            
            print("🧵 Avvio thread port stats...")
            self.port_stats_thread = threading.Thread(target=self._port_stats_loop, daemon=True)
            self.port_stats_thread.start()
            
            # Verifica thread dopo 2 secondi
            time.sleep(2)
            print(f"🔍 THREAD STATUS:")
            print(f"  Monitor alive: {self.monitor_thread.is_alive()}")
            print(f"  Dynamic alive: {self.dynamic_thread.is_alive()}")
            print(f"  Port stats alive: {self.port_stats_thread.is_alive()}")
            
            # FORZA chiamata manuale per test
            time.sleep(1)
            print("🔧 FORCING manual dynamic check...")
            try:
                self._manage_dynamic_flows()
            except Exception as e:
                print(f"❌ Errore in manual dynamic check: {e}")
        
        startup_thread = threading.Thread(target=thread_startup, daemon=True)
        startup_thread.start()

    def _monitor_loop(self):
        """Loop monitoring con debug"""
        print("🔄 Monitor loop AVVIATO")
        loop_count = 0
        while self.monitor_active:
            loop_count += 1
            print(f"🔄 Monitor loop #{loop_count}")
            
            time.sleep(MONITOR_INTERVAL)
            if self.datapaths:
                self._request_all_flow_stats()
                
        print("🔄 Monitor loop TERMINATO")
                
    def _port_stats_loop(self):
        """Loop port stats con debug"""
        print("📊 Port stats loop AVVIATO")
        loop_count = 0
        while self.monitor_active:
            loop_count += 1
            if loop_count % 10 == 0:  # Log ogni 10 iterazioni
                print(f"📊 Port stats loop #{loop_count}")
                
            time.sleep(2)
            if self.datapaths:
                self._request_premium_port_stats()
                
        print("📊 Port stats loop TERMINATO")
                
    def _dynamic_slicing_loop(self):
        """Loop dynamic slicing CON DEBUG INTENSIVO"""
        print("⚡ Dynamic slicing loop AVVIATO")
        loop_count = 0
        
        while self.monitor_active:
            loop_count += 1
            print(f"⚡ === DYNAMIC LOOP #{loop_count} ===")
            
            try:
                self._manage_dynamic_flows()
            except Exception as e:
                print(f"❌ ERRORE in dynamic loop: {e}")
                import traceback
                traceback.print_exc()
            
            time.sleep(DYNAMIC_CHECK_INTERVAL)
                
        print("⚡ Dynamic slicing loop TERMINATO")
            
    def _manage_dynamic_flows(self):
        """VERSIONE DEBUG INTENSIVO + FORCED ACTIVATION"""
        self.dynamic_check_count += 1
        print(f"\n🔥 === DYNAMIC SLICING CHECK #{self.dynamic_check_count} - {time.strftime('%H:%M:%S')} ===")
        print(f"🔍 Datapaths disponibili: {list(self.datapaths.keys())}")
        print(f"🔍 Premium links configurati: {list(self.premium_links.keys())}")
        
        for dpid, link_info in self.premium_links.items():
            print(f"\n🔗 ANALISI LINK s{dpid}:")
            print(f"  Usage: {link_info['usage_mbps']:.2f}/{link_info['capacity_mbps']} Mbps")
            print(f"  Available: {link_info['available']}")
            print(f"  Force active: {link_info.get('force_active', False)}")
            
            usage_ratio = link_info['usage_mbps'] / link_info['capacity_mbps']
            print(f"  Usage ratio: {usage_ratio:.1%} (threshold: {BANDWIDTH_THRESHOLD:.1%})")
            
            # LOGICA FORZATA: Attiva SEMPRE se usage < 50% O se force_active = True
            should_activate = usage_ratio < 0.5 or link_info.get('force_active', False)
            
            if should_activate:
                print(f"✅ s{dpid}: ATTIVAZIONE dynamic allocation")
                self._force_install_dynamic_rules(dpid)
            else:
                print(f"❌ s{dpid}: Condizioni non soddisfatte per dynamic allocation")
                
        print(f"🔍 Dynamic flows attivi: {len(self.dynamic_flows)}")
        print(f"🔍 Pending preemptions: {len(self.pending_preemptions)}")
        print("🔥 === DYNAMIC CHECK COMPLETATO ===\n")

    def _force_install_dynamic_rules(self, dpid):
        """INSTALLA FORZATAMENTE regole dinamiche"""
        print(f"🔧 FORCE INSTALL dynamic rules su s{dpid}")
        
        if dpid not in self.datapaths:
            print(f"❌ s{dpid} non disponibile in datapaths")
            return
            
        datapath = self.datapaths[dpid]
        parser = datapath.ofproto_parser
        
        if dpid == 2:  # CDN1-H3 slice
            src_mac, dst_mac = self.CDN1, self.H3
            premium_port = 3
            flow_id = f"CDN1->H3_dynamic_FORCED"
            
            # REGOLA 1: Traffico UDP porta 800 (specifico)
            match_udp = parser.OFPMatch(
                eth_src=src_mac,
                eth_dst=dst_mac,
                eth_type=ether_types.ETH_TYPE_IP,
                ip_proto=17,
                udp_dst=800
            )
            actions = [parser.OFPActionOutput(premium_port)]
            self.add_flow(datapath, DYNAMIC_PRIORITY, match_udp, actions, idle_timeout=300)
            print(f"✅ INSTALLATA: UDP:800 {src_mac[-5:]} -> {dst_mac[-5:]} via porta {premium_port} priorità {DYNAMIC_PRIORITY}")
            
            # REGOLA 2: Traffico IP generico (fallback)
            match_ip = parser.OFPMatch(
                eth_src=src_mac,
                eth_dst=dst_mac,
                eth_type=ether_types.ETH_TYPE_IP
            )
            self.add_flow(datapath, DYNAMIC_PRIORITY-5, match_ip, actions, idle_timeout=300)
            print(f"✅ INSTALLATA: IP generico {src_mac[-5:]} -> {dst_mac[-5:]} via porta {premium_port} priorità {DYNAMIC_PRIORITY-5}")
            
            # Traccia flussi installati
            self.dynamic_flows.add((dpid, src_mac, dst_mac, flow_id + "_UDP"))
            self.dynamic_flows.add((dpid, src_mac, dst_mac, flow_id + "_IP"))
            
        elif dpid == 4:  # CDN2-H4 slice
            src_mac, dst_mac = self.CDN2, self.H4
            premium_port = 3
            flow_id = f"CDN2->H4_dynamic_FORCED"
            
            match_udp = parser.OFPMatch(
                eth_src=src_mac,
                eth_dst=dst_mac,
                eth_type=ether_types.ETH_TYPE_IP,
                ip_proto=17,
                udp_dst=800
            )
            actions = [parser.OFPActionOutput(premium_port)]
            self.add_flow(datapath, DYNAMIC_PRIORITY, match_udp, actions, idle_timeout=300)
            print(f"✅ INSTALLATA: UDP:800 {src_mac[-5:]} -> {dst_mac[-5:]} via porta {premium_port}")
            
            self.dynamic_flows.add((dpid, src_mac, dst_mac, flow_id))

    def _request_premium_port_stats(self):
        """Richiede statistiche porte premium con debug"""
        for dpid, link_info in self.premium_links.items():
            if dpid in self.datapaths:
                parser = self.datapaths[dpid].ofproto_parser
                req = parser.OFPPortStatsRequest(self.datapaths[dpid], 0, link_info['port'])
                self.datapaths[dpid].send_msg(req)

    def _request_all_flow_stats(self):
        for dp in self.datapaths.values():
            parser = dp.ofproto_parser
            req = parser.OFPFlowStatsRequest(dp)
            dp.send_msg(req)

    def _print_network_status(self):
        print("\n" + "="*90)
        print(f" 🌐 DYNAMIC NETWORK SLICING STATUS - {time.strftime('%H:%M:%S')}")
        print(f" Dynamic checks eseguiti: {self.dynamic_check_count}")
        print("="*90)
        
        # Stato link premium
        print("\n🔗 PREMIUM LINKS STATUS:")
        for dpid, link_info in self.premium_links.items():
            usage_ratio = link_info['usage_mbps'] / link_info['capacity_mbps']
            status = "🟢 AVAILABLE" if usage_ratio < BANDWIDTH_THRESHOLD else "🔴 CONGESTED" if usage_ratio > PREEMPTION_THRESHOLD else "🟡 BUSY"
            print(f"  s{dpid} premium: {link_info['usage_mbps']:.1f}/{link_info['capacity_mbps']} Mbps ({usage_ratio:.1%}) - {status}")
        
        # Flussi dinamici
        print(f"\n⚡ DYNAMIC FLOWS: {len(self.dynamic_flows)} active")
        for flow in self.dynamic_flows:
            print(f"  s{flow[0]}: {flow[3] if len(flow) > 3 else 'Unknown'}")
            
        # Flow stats
        total_video = total_normal = total_dynamic = 0
        for dpid, flows in self.flow_stats.items():
            if flows:
                print(f"\n🔀 SWITCH s{dpid}:")
                for flow_key, stats in flows.items():
                    if stats['packet_count'] > 0:
                        if stats['priority'] == VIDEO_PRIORITY:
                            flow_type = "🎥 VIDEO"
                            total_video += 1
                        elif stats['priority'] == DYNAMIC_PRIORITY:
                            flow_type = "⚡ DYNAMIC"
                            total_dynamic += 1
                        else:
                            flow_type = "📦 NORMAL"
                            total_normal += 1
                        
                        print(f"  {flow_type:12} | {flow_key} | {stats['bitrate_mbps']:.2f} Mbps | Prio:{stats['priority']}")
        
        print(f"\n📈 SUMMARY: Video:{total_video}, Normal:{total_normal}, Dynamic:{total_dynamic}")
        print("="*90)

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
        return (src_mac, dst_mac) in [
            (self.CDN1, self.H3), (self.H3, self.CDN1),
            (self.CDN2, self.H4), (self.H4, self.CDN2)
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
        
    def add_arp_flow(self, datapath, src_mac, out_port, priority=ARP_PRIORITY):
        parser = datapath.ofproto_parser
        match = parser.OFPMatch(
            eth_type=ether_types.ETH_TYPE_ARP,
            eth_src=src_mac,
            eth_dst="ff:ff:ff:ff:ff:ff"
        )
        actions = [parser.OFPActionOutput(out_port)]
        self.add_flow(datapath, priority, match, actions)

    def add_udp_capture_rule(self, datapath, src_mac, dst_mac, out_port):
        """Regola per catturare traffico UDP"""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        dpid = datapath.id
        
        match = parser.OFPMatch(
            eth_src=src_mac,
            eth_dst=dst_mac,
            eth_type=ether_types.ETH_TYPE_IP,
            ip_proto=17
        )
        
        actions = [
            parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER),
            parser.OFPActionOutput(out_port)
        ]
        self.add_flow(datapath, CAPTURE_PRIORITY, match, actions)
        
        print(f"📨 UDP capture s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]} via porta {out_port}")

    def install_video_flow_rule(self, datapath, src_mac, dst_mac, src_port, dst_port, out_port):
        """Installa regola video"""
        parser = datapath.ofproto_parser
        
        match = parser.OFPMatch(
            eth_src=src_mac,
            eth_dst=dst_mac,
            eth_type=ether_types.ETH_TYPE_IP,
            ip_proto=17,
            udp_src=src_port,
            udp_dst=dst_port
        )
        
        actions = [parser.OFPActionOutput(out_port)]
        self.add_flow(datapath, VIDEO_PRIORITY, match, actions, idle_timeout=30)
        
        flow_id = (src_mac, dst_mac, src_port, dst_port)
        self.video_flows.add(flow_id)
        
        print(f"🎥 VIDEO RULE s{datapath.id}: {src_mac[-5:]}->{dst_mac[-5:]} {src_port}->{dst_port} porta {out_port}")

    def install_video_rules_on_all_switches(self, src_mac, dst_mac, src_port, dst_port):
        """Installa regole video su percorso premium"""
        print(f"🎬 Installing video rules: {src_mac[-5:]} -> {dst_mac[-5:]}")
        
        if (src_mac, dst_mac) == (self.CDN1, self.H3):
            switches_and_ports = [
                (1, OUT_PORT_MAP[1]["to_s2"]),
                (2, OUT_PORT_MAP[2]["to_s6_premium"]),
                (6, OUT_PORT_MAP[6][self.H3])
            ]
        elif (src_mac, dst_mac) == (self.H3, self.CDN1):
            switches_and_ports = [
                (6, OUT_PORT_MAP[6]["from_s2_premium"]),
                (2, OUT_PORT_MAP[2]["from_s1"]),
                (1, OUT_PORT_MAP[1][self.CDN1])
            ]
        elif (src_mac, dst_mac) == (self.CDN2, self.H4):
            switches_and_ports = [
                (1, OUT_PORT_MAP[1]["to_s4"]),
                (4, OUT_PORT_MAP[4]["to_s6_premium"]),
                (6, OUT_PORT_MAP[6][self.H4])
            ]
        elif (src_mac, dst_mac) == (self.H4, self.CDN2):
            switches_and_ports = [
                (6, OUT_PORT_MAP[6]["from_s4_premium"]),
                (4, OUT_PORT_MAP[4]["from_s1"]),
                (1, OUT_PORT_MAP[1][self.CDN2])
            ]
        else:
            return
        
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
        
        print(f"🔌 Switch s{dpid} connesso")
        self.datapaths[dpid] = datapath
        
        # Default drop rule
        parser = datapath.ofproto_parser
        match = parser.OFPMatch()
        actions = []
        self.add_flow(datapath, 0, match, actions)
    
        # TOPOLOGY SLICING - Regole base
        if dpid == 1:
            self.add_mac_flow(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s2"])
            self.add_mac_flow(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid][self.CDN1])
            self.add_arp_flow(datapath, self.CDN1, OUT_PORT_MAP[dpid]["to_s2"])
            
            self.add_mac_flow(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s4"])
            self.add_mac_flow(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid][self.CDN2])
            self.add_arp_flow(datapath, self.CDN2, OUT_PORT_MAP[dpid]["to_s4"])
            
            self.add_udp_capture_rule(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s2"])
            self.add_udp_capture_rule(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s4"])
            self.add_udp_capture_rule(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid][self.CDN1])
            self.add_udp_capture_rule(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid][self.CDN2])

        elif dpid == 2:
            self.add_mac_flow(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s3"])
            self.add_mac_flow(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s1"])
            self.add_arp_flow(datapath, self.CDN1, OUT_PORT_MAP[dpid]["to_s3"])
            
            self.add_udp_capture_rule(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s3"])
            self.add_udp_capture_rule(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s1"])
            
            # MANUAL TRIGGER per s2 quando si connette
            print(f"🚀 s2 connesso - triggering manual dynamic allocation dopo 5 secondi...")
            def delayed_trigger():
                time.sleep(5)
                print("🔧 MANUAL TRIGGER per s2...")
                try:
                    self._force_install_dynamic_rules(2)
                except Exception as e:
                    print(f"❌ Errore manual trigger s2: {e}")
                    
            trigger_thread = threading.Thread(target=delayed_trigger, daemon=True)
            trigger_thread.start()

        elif dpid == 3:
            self.add_mac_flow(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid]["to_s6"])
            self.add_mac_flow(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s2"])
            self.add_arp_flow(datapath, self.CDN1, OUT_PORT_MAP[dpid]["to_s6"])

        elif dpid == 4:
            self.add_mac_flow(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid]["to_s5"])
            self.add_mac_flow(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid]["from_s1"])
            self.add_arp_flow(datapath, self.CDN2, OUT_PORT_MAP[dpid]["to_s5"])
            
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
            
            self.add_udp_capture_rule(datapath, self.CDN1, self.H3, OUT_PORT_MAP[dpid][self.H3])
            self.add_udp_capture_rule(datapath, self.CDN2, self.H4, OUT_PORT_MAP[dpid][self.H4])
            self.add_udp_capture_rule(datapath, self.H3, self.CDN1, OUT_PORT_MAP[dpid]["from_s3"])
            self.add_udp_capture_rule(datapath, self.H4, self.CDN2, OUT_PORT_MAP[dpid]["from_s5"])
    
        print(f"✅ Switch s{dpid} configurato completamente")
        
        # DEBUG: Se tutti gli switch critici sono connessi, forza dynamic allocation
        if len(self.datapaths) >= 3 and 2 in self.datapaths:
            print("🔥 Switch critici connessi - forcing global dynamic check...")
            
            def global_trigger():
                time.sleep(3)
                print("🌍 GLOBAL DYNAMIC TRIGGER...")
                try:
                    self._manage_dynamic_flows()
                except Exception as e:
                    print(f"❌ Errore global trigger: {e}")
                    
            global_thread = threading.Thread(target=global_trigger, daemon=True)
            global_thread.start()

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
        
        print(f"📨 PACKET_IN s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]}")
        
        # Verifica topology slicing
        if not self.is_topology_allowed(src_mac, dst_mac):
            print(f"🚫 TRAFFICO BLOCCATO topology: {src_mac[-5:]} -> {dst_mac[-5:]}")
            return

        # Analizza traffico UDP
        ip_pkt = pkt.get_protocol(ipv4.ipv4)
        if ip_pkt and ip_pkt.proto == 17:  # UDP
            udp_pkt = pkt.get_protocol(udp.udp)
            if udp_pkt:
                print(f"🔹 UDP s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]} porta {udp_pkt.src_port} -> {udp_pkt.dst_port}")
                
                # Traffico video
                if udp_pkt.dst_port == VIDEO_PORT and self.is_video_allowed(src_mac, dst_mac):
                    print(f"🎥 VIDEO RILEVATO s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]} porta {udp_pkt.dst_port}")
                    
                    # Trigger preemption immediata
                    self._trigger_video_preemption(src_mac, dst_mac)
                    
                    # Installa regole video premium
                    self.install_video_rules_on_all_switches(
                        src_mac, dst_mac, udp_pkt.src_port, udp_pkt.dst_port
                    )
                    return
                    
                elif udp_pkt.dst_port == VIDEO_PORT and not self.is_video_allowed(src_mac, dst_mac):
                    print(f"🚫 VIDEO BLOCCATO direzione: {src_mac[-5:]} -> {dst_mac[-5:]}")
                    return
                
                else:
                    print(f"📦 UDP normale s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]} porta {udp_pkt.dst_port}")
                    
                    # TRIGGER DYNAMIC ALLOCATION per traffico normale
                    if udp_pkt.dst_port == 800:
                        print(f"⚡ Traffico UDP:800 rilevato - trigger dynamic check...")
                        
                        def trigger_dynamic():
                            time.sleep(1)
                            self._manage_dynamic_flows()
                            
                        trigger_thread = threading.Thread(target=trigger_dynamic, daemon=True)
                        trigger_thread.start()

        # Traffico normale - installa regola base se necessario
        out_port = self.get_out_port(dpid, src_mac, dst_mac)
        if out_port:
            parser = datapath.ofproto_parser
            match = parser.OFPMatch(eth_src=src_mac, eth_dst=dst_mac)
            actions = [parser.OFPActionOutput(out_port)]
            
            self.add_flow(datapath, NORMAL_PRIORITY, match, actions, msg.buffer_id)
            print(f"📋 Flow normale s{dpid}: {src_mac[-5:]} -> {dst_mac[-5:]} porta {out_port}")

    def _trigger_video_preemption(self, src_mac, dst_mac):
        """FIX: Preemption corretta con rimozione fisica regole OpenFlow"""
        print(f"🚨 VIDEO PREEMPTION TRIGGER: {src_mac[-5:]} -> {dst_mac[-5:]}")
        
        target_switch = None
        if (src_mac, dst_mac) in [(self.CDN1, self.H3), (self.H3, self.CDN1)]:
            target_switch = 2
        elif (src_mac, dst_mac) in [(self.CDN2, self.H4), (self.H4, self.CDN2)]:
            target_switch = 4
            
        if target_switch and target_switch in self.datapaths:
            print(f"🚨 PREEMPTION FISICA su s{target_switch}")
            
            datapath = self.datapaths[target_switch]
            parser = datapath.ofproto_parser
            ofproto = datapath.ofproto
            
            # FIX: Rimuovi FISICAMENTE tutte le regole dinamiche (priorità 90)
            print(f"🗑️ Rimuovendo regole dinamiche priorità {DYNAMIC_PRIORITY} da s{target_switch}")
            
            # Rimuovi regole UDP:800 specifiche
            match_udp = parser.OFPMatch(
                eth_src=self.CDN1 if target_switch == 2 else self.CDN2,
                eth_dst=self.H3 if target_switch == 2 else self.H4,
                eth_type=ether_types.ETH_TYPE_IP,
                ip_proto=17,
                udp_dst=800
            )
            
            mod_udp = parser.OFPFlowMod(
                datapath=datapath,
                command=ofproto.OFPFC_DELETE,
                out_port=ofproto.OFPP_ANY,
                out_group=ofproto.OFPG_ANY,
                priority=DYNAMIC_PRIORITY,  # 90
                match=match_udp
            )
            datapath.send_msg(mod_udp)
            print(f"🗑️ Rimossa regola UDP:800 priorità {DYNAMIC_PRIORITY}")
            
            # Rimuovi regole IP generiche
            match_ip = parser.OFPMatch(
                eth_src=self.CDN1 if target_switch == 2 else self.CDN2,
                eth_dst=self.H3 if target_switch == 2 else self.H4,
                eth_type=ether_types.ETH_TYPE_IP
            )
            
            mod_ip = parser.OFPFlowMod(
                datapath=datapath,
                command=ofproto.OFPFC_DELETE,
                out_port=ofproto.OFPP_ANY,
                out_group=ofproto.OFPG_ANY,
                priority=DYNAMIC_PRIORITY-5,  # 85
                match=match_ip
            )
            datapath.send_msg(mod_ip)
            print(f"🗑️ Rimossa regola IP generica priorità {DYNAMIC_PRIORITY-5}")
            
            # Rimuovi dai set in memoria
            flows_to_remove = [f for f in self.dynamic_flows if f[0] == target_switch]
            for flow in flows_to_remove:
                self.dynamic_flows.discard(flow)
                flow_name = flow[3] if len(flow) > 3 else 'Unknown'
                print(f"🗑️ Rimosso da memoria: {flow_name}")
                
            print(f"✅ PREEMPTION COMPLETATA su s{target_switch}")
            
            # Verifica rimozione dopo 2 secondi
            def verify_removal():
                time.sleep(2)
                print(f"🔍 Verifica rimozione regole su s{target_switch}...")
                print("Eseguire: sudo ovs-ofctl dump-flows s{} | grep priority={}".format(target_switch, DYNAMIC_PRIORITY))
                
            verify_thread = threading.Thread(target=verify_removal, daemon=True)
            verify_thread.start()

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_reply_handler(self, ev):
        """Handler port stats con debug"""
        dpid = ev.msg.datapath.id
        
        if dpid in self.premium_links:
            for stat in ev.msg.body:
                if stat.port_no == self.premium_links[dpid]['port']:
                    current_time = time.time()
                    current_bytes = stat.tx_bytes
                    
                    link_info = self.premium_links[dpid]
                    time_diff = current_time - link_info['last_time']
                    
                    if time_diff > 0 and link_info['last_bytes'] > 0:
                        byte_diff = current_bytes - link_info['last_bytes']
                        if byte_diff >= 0:
                            bitrate_bps = (byte_diff * 8) / time_diff
                            bitrate_mbps = bitrate_bps / (1024 * 1024)
                            
                            # Media mobile per smoothing
                            old_usage = link_info['usage_mbps']
                            link_info['usage_mbps'] = (old_usage * 0.7) + (bitrate_mbps * 0.3)
                            
                            if bitrate_mbps > 0.1:  # Log solo se c'è traffico significativo
                                print(f"📊 Port s{dpid}-eth{link_info['port']}: {link_info['usage_mbps']:.2f} Mbps")
                    
                    link_info['last_bytes'] = current_bytes
                    link_info['last_time'] = current_time
                    break

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats_reply_handler(self, ev):
        dpid = ev.msg.datapath.id
        
        # Reset o inizializza lo stato dei flow per questo switch
        self.flow_stats[dpid] = {}
        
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

                # Riconoscimento tipi di flow
                try:
                    has_actions = (len(stat.instructions) > 0 and 
                                  hasattr(stat.instructions[0], 'actions') and
                                  len(stat.instructions[0].actions) > 0)
                    is_video = stat.priority == VIDEO_PRIORITY and has_actions
                    is_dropped = stat.priority == VIDEO_PRIORITY and not has_actions
                    is_dynamic = stat.priority == DYNAMIC_PRIORITY and has_actions
                except (IndexError, AttributeError):
                    is_video = False
                    is_dropped = False
                    is_dynamic = False
                
                flow_key = f"{self._get_host_name(src_mac)} -> {self._get_host_name(dst_mac)}"
                
                self.flow_stats[dpid][flow_key] = {
                    'packet_count': stat.packet_count,
                    'byte_count': stat.byte_count,
                    'duration': duration,
                    'bitrate_mbps': (bitrate_bps / 1000000) if bitrate_bps else 0.0,
                    'pps': pps,
                    'priority': stat.priority,
                    'is_video': is_video,
                    'is_dropped': is_dropped,
                    'is_dynamic': is_dynamic
                }
        
        # Print status ogni 10 flow stats
        if hasattr(self, '_flow_stats_count'):
            self._flow_stats_count += 1
        else:
            self._flow_stats_count = 1
            
        if self._flow_stats_count % 10 == 0:
            self._print_network_status()

    def stop_monitoring(self):
        """Stop completo con debug"""
        print("🛑 Fermando dynamic slicing controller...")
        self.monitor_active = False
        
        # Aspetta terminazione thread
        threads = ['monitor_thread', 'dynamic_thread', 'port_stats_thread']
        for thread_name in threads:
            if hasattr(self, thread_name):
                thread = getattr(self, thread_name)
                if thread.is_alive():
                    print(f"⏳ Aspettando terminazione {thread_name}...")
                    thread.join(timeout=3)
                    if thread.is_alive():
                        print(f"⚠️ {thread_name} non terminato correttamente")
                    else:
                        print(f"✅ {thread_name} terminato")
            
        print("🏁 Controller fermato completamente")

