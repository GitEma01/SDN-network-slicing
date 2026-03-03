#!/usr/bin/python3
import threading
import random
import time
from mininet.log import setLogLevel, info
from mininet.topo import Topo
from mininet.net import Mininet, CLI
from mininet.node import OVSKernelSwitch, Host
from mininet.link import TCLink, Link
from mininet.node import RemoteController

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

# definizione topologia di tipo custom con parameter setting per network slicing
class NetworkSlicingTopo(Topo): 
    
    def build(self):
        
        info("***Aggiungendo CDNs e HOSTs con STATIC MAC ADDRESSES\n")
        
        CDN1 = self.addHost('CDN1', ip='10.0.0.1/24', mac=CDNS_MAC[0]) 
        CDN2 = self.addHost('CDN2', ip='10.0.0.2/24', mac=CDNS_MAC[1]) 
         
        H3 = self.addHost('H3', ip='10.0.0.3/24', mac=HOSTS_MAC[0]) # utente premium
        H4 = self.addHost('H4', ip='10.0.0.4/24', mac=HOSTS_MAC[1]) # utente premium
        
        info("*** Aggiungendo SWITCHes con ruoli ben definiti\n")
        
        s1 = self.addSwitch('s1', dpid='1') # switch comune CDNs
        
        s2 = self.addSwitch('s2', dpid='2') # switch upper slice
        s3 = self.addSwitch('s3', dpid='3') # switch upper slice
        
        s4 = self.addSwitch('s4', dpid='4') # switch lower slice
        s5 = self.addSwitch('s5', dpid='5') # switch lower slice
         
        s6 = self.addSwitch('s6', dpid='6') # premium hub
        
        info("*** Aggiungendo LINKs con parametri opportunamente configurati\n")
        
        # upper slice
        self.addLink(CDN1, s1, bw=15, delay='1ms', port1=1, port2=1)
        self.addLink(s1, s2, bw=15, delay='5ms', port1=3, port2=1)
        self.addLink(s2, s3, bw=2, delay='50ms', port1=2, port2=1)
        self.addLink(s3, s6, bw=2, delay='50ms', port1=2, port2=1)
        self.addLink(s6, H3, bw=8, delay='5ms', port1=3, port2=1)
        
        # lower slice
        self.addLink(CDN2, s1, bw=15, delay='1ms', port1=1, port2=2)
        self.addLink(s1, s4, bw=15, delay='5ms', port1=4, port2=1)
        self.addLink(s4, s5, bw=2, delay='50ms', port1=2, port2=1)
        self.addLink(s5, s6, bw=2, delay='50ms', port1=2, port2=4)
        self.addLink(s6, H4, bw=8, delay='5ms', port1=6, port2=1)
        
        # premium links
        self.addLink(s2, s6, bw=6, delay='3ms', port1=3, port2=2)
        self.addLink(s4, s6, bw=6, delay='3ms', port1=3, port2=5)

# setup ambiente di rete con topologia di tipo custom
class Environment(object):
    
    def __init__(self):
        
        info("*** Creating network\n")
        # utilizzo della classe custom
        topo = NetworkSlicingTopo()
        
        self.net = Mininet(
            topo=topo, 
            controller=RemoteController, 
            switch=OVSKernelSwitch, 
            link=TCLink,
            autoSetMacs=False  # usa i MAC definiti precedentemente
        )
        
        info("*** Lancio della RETE\n")
        self.net.start()
     
if __name__ == '__main__':
    setLogLevel('info')
    info('Avviando ambiente di NETWORK SLICING\n')
    env = Environment()
    info("*** Eseguendo CLI\n")
    CLI(env.net)
    env.net.stop()
