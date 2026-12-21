# Nodes and networks

## Nodes

The nodes are ordinary tower workstations rather than rack servers. Each one has:

- a boot NVMe disk for the OS, containerd images and node-local volumes;
- a second NVMe disk, given whole to Ceph (the `cephfs` tier);
- a large hard disk, given whole to Ceph (the `cephfs-hdd` tier);
- an NVIDIA GPU;
- two network cards: 1GbE and 10GbE.

| Software | Version |
|---|---|
| OS | Ubuntu 22.04, kernel 6.8 |
| Kubernetes | 1.35, installed with kubeadm |
| Container runtime | containerd 2.x, with the NVIDIA container toolkit |
| CNI | Calico 3.29 |
| Ceph | cephadm, Ceph 20 (Tentacle) |

## Two networks

| | Node network | Storage network |
|---|---|---|
| Link | 1GbE | 10GbE, MTU 9000 |
| Addresses | the institution's LAN, DHCP | a private /24 (`192.168.100.0/24`), static |
| Carries | the Kubernetes node addresses (API server, kubelet), user HTTP traffic, SSH, outbound internet | pod-to-pod traffic, all Ceph traffic |

Kubernetes registers each node with its node-network address. Calico is told to
use the storage-network address instead (`nodeAddressAutodetectionV4`), so pod
traffic between nodes goes over the 10GbE link. Ceph's MONs listen on the
storage network too, so Ceph clients, replication and recovery all stay off the
1GbE link.

Outbound internet access goes through the institution's HTTP proxy. Nodes and
the pods that download things have `http_proxy`/`https_proxy` set, with the
cluster's own ranges in `NO_PROXY`.

## Pod networking

Calico is installed by the Tigera operator. The settings that matter:

```yaml
# Installation "default", spec.calicoNetwork
ipPools:
  - cidr: 10.244.0.0/16
    blockSize: 26                  # each node takes /26 blocks of pod addresses
    encapsulation: VXLANCrossSubnet
    natOutgoing: Enabled
nodeAddressAutodetectionV4:
  cidrs: ["192.168.100.0/24"]      # the storage network
bgp: Enabled
```

```yaml
# FelixConfiguration "default", spec
vxlanMTU: 8950
```

- **No tunnel between nodes on the same subnet.** With `VXLANCrossSubnet`,
  Calico only wraps traffic in VXLAN when it crosses subnets. All nodes share
  the storage subnet, so pod packets go straight to the other node's 10GbE
  address using routes Calico exchanges over BGP. A node on a different subnet
  would still work, over VXLAN.
- **Pod MTU is 8950.** That is 9000 minus 50 bytes of VXLAN overhead. It is set
  by hand because Calico's automatic detection took the 1500-byte MTU of the
  1GbE card. A pod only picks up a new MTU when it is created.
- **Services** use the default `10.96.0.0/12` range, with kube-proxy in
  iptables mode.
- **No NetworkPolicies** are defined yet. Calico was chosen at setup partly
  because it supports them.

## Jumbo frames

The storage network runs at MTU 9000. Every device on the path has to agree:
both nodes' cards and the switch port between them. If one of them is still at
1500, small packets get through and large ones are silently dropped. That looks
like random stalls rather than a clean failure; on this cluster it once showed
up as Ceph MONs losing quorum while ping still worked.

To check a path, send a full-size frame that must not be fragmented:

```bash
ping -M do -s 8972 -c 5 <other node's storage-network address>
```

8972 is 9000 minus the 28-byte IP and ICMP headers. It has to come back with 0%
loss between every pair of nodes.

The MTU is set on the NetworkManager profile of the 10GbE card, so it survives
reboots:

```bash
sudo nmcli connection modify 10g-cluster 802-3-ethernet.mtu 9000
sudo nmcli connection up 10g-cluster
```

## Host settings the network depends on

The node preparation script (see [Setup](../setup/index.md)) applies these to
every node. Each one fixes a problem that was hit on this cluster.

**ARP on hosts with two cards.** The 1GbE and 10GbE switches share one broadcast
domain. By default Linux answers ARP requests for any of its addresses on any
card, so a node learned the wrong card's MAC address for its neighbours' 10GbE
addresses, and its "10GbE" traffic actually went over the 1GbE network, at
under 1 Gbit/s. The fix is two sysctls on both cards:

```text
net.ipv4.conf.<nic>.arp_ignore = 1     # answer only for this card's addresses
net.ipv4.conf.<nic>.arp_announce = 2   # send with this card's own address
```

**NetworkManager must leave Calico's interfaces alone.** Otherwise it tries to
manage the `cali*` interfaces and every so often removes the pod routes, which
shows up as intermittent 502 errors. In `/etc/NetworkManager/conf.d/calico.conf`:

```ini
[keyfile]
unmanaged-devices=interface-name:cali*;interface-name:tunl*;interface-name:vxlan.calico;interface-name:vxlan-v6.calico;interface-name:wireguard.cali;interface-name:wg-v6.cali
```

## Alternatives we tested

**The default MTU of 1500 on the storage network.** The 10GbE network first ran
at the default frame size. A single TCP stream between two hosts reached only
6.17 Gbit/s, with hundreds to thousands of retransmits a second; four parallel
streams together reached about 9.1 Gbit/s, so the link itself was fine. The
switch then had to be set up for jumbo frames as well. After moving to MTU 9000:

| `iperf3`, single stream | MTU 1500 | MTU 9000 |
|---|---|---|
| host to host | 6.17 Gbit/s | 9.81 Gbit/s |
| pod to pod (through Calico) | | 9.70 Gbit/s |
