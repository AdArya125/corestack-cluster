#!/usr/bin/env bash
# Prepares a machine to run Kubernetes: kernel settings, the storage-network card,
# containerd and, on a GPU machine, the NVIDIA container toolkit.
# Run it once on every node, before install-k8s-packages.sh and kubeadm.
#
#   sudo MGMT_NIC=<1GbE card> CLUSTER_NIC=<10GbE card> CLUSTER_IP=192.168.100.<N>/24 \
#        ./node-prep.sh
#
# Behind an HTTP proxy, also set:
#   PROXY_URL=http://<PROXY>/       used by the shell, apt and containerd
#   NODE_SUBNET=<NODE_SUBNET>       the node network, reached without the proxy
#
# The proxy has to work before this script runs, because it downloads packages.
#
# Running it again is possible, but it writes a new /etc/containerd/config.toml. Set up
# the registry access again afterwards (docs: Adding a node, Preparing the OS).

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo ... ./node-prep.sh)" >&2
  exit 1
fi

MGMT_NIC="${MGMT_NIC:?set MGMT_NIC to the 1GbE card, see: ip -br link}"
CLUSTER_NIC="${CLUSTER_NIC:?set CLUSTER_NIC to the 10GbE card, see: ip -br link}"
CLUSTER_IP="${CLUSTER_IP:?set CLUSTER_IP, for example 192.168.100.<N>/24}"
PROXY_URL="${PROXY_URL:-}"

if [[ -n "${PROXY_URL}" ]]; then
  NODE_SUBNET="${NODE_SUBNET:?set NODE_SUBNET when PROXY_URL is set}"
  NO_PROXY_LIST="localhost,127.0.0.1,${NODE_SUBNET},10.96.0.0/12,10.244.0.0/16,.svc,.svc.cluster.local,cluster.local,kubernetes,kubernetes.default"

  echo "==> Proxy variables"
  if ! grep -qF "${PROXY_URL}" /etc/environment; then
    cat >> /etc/environment <<ENV
http_proxy="${PROXY_URL}"
https_proxy="${PROXY_URL}"
HTTP_PROXY="${PROXY_URL}"
HTTPS_PROXY="${PROXY_URL}"
no_proxy="${NO_PROXY_LIST}"
NO_PROXY="${NO_PROXY_LIST}"
ENV
  else
    echo "    already in /etc/environment, skipping"
  fi
  # for apt and curl in this script
  export http_proxy="${PROXY_URL}" https_proxy="${PROXY_URL}"
  export HTTP_PROXY="${PROXY_URL}" HTTPS_PROXY="${PROXY_URL}"
  export no_proxy="${NO_PROXY_LIST}" NO_PROXY="${NO_PROXY_LIST}"
fi

echo "==> Swap off"
# kubelet does not start while swap is on.
swapoff -a
sed -i '/ swap / s/^/#/' /etc/fstab

echo "==> Kernel modules"
cat > /etc/modules-load.d/k8s.conf <<'CONF'
overlay
br_netfilter
CONF
modprobe overlay
modprobe br_netfilter

echo "==> Bridged traffic and IP forwarding"
cat > /etc/sysctl.d/k8s.conf <<'CONF'
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
CONF
sysctl --system > /dev/null

echo "==> inotify limit"
# The limit is per user for the whole host, so all containers running as root share it.
# A node with many pods runs out of the default of 128 ("too many open files").
cat > /etc/sysctl.d/99-inotify-instances.conf <<'CONF'
fs.inotify.max_user_instances = 1024
CONF
sysctl --system > /dev/null

echo "==> Storage-network card (${CLUSTER_NIC}): static address, MTU 9000"
if nmcli -t -f NAME con show | grep -qx "10g-cluster"; then
  echo "    connection 10g-cluster already exists, leaving it alone"
elif ! ip link show "${CLUSTER_NIC}" &>/dev/null; then
  echo "    ${CLUSTER_NIC} not found, skipping. Set CLUSTER_NIC to the 10GbE card"
else
  nmcli con add type ethernet con-name 10g-cluster ifname "${CLUSTER_NIC}" \
    ipv4.method manual ipv4.addresses "${CLUSTER_IP}" ipv4.never-default yes \
    ipv6.method disabled 802-3-ethernet.mtu 9000 connection.autoconnect yes
  nmcli con up 10g-cluster
fi

echo "==> ARP settings for two cards (${MGMT_NIC}, ${CLUSTER_NIC})"
# Both networks share one broadcast domain. By default Linux answers ARP for any of its
# addresses on any card, and storage traffic can end up on the 1GbE network.
#   arp_ignore=1    answer only for an address on the card that was asked
#   arp_announce=2  send with the outgoing card's own address
{
  for nic in "${CLUSTER_NIC}" "${MGMT_NIC}"; do
    echo "net.ipv4.conf.${nic}.arp_ignore = 1"
    echo "net.ipv4.conf.${nic}.arp_announce = 2"
  done
} > /etc/sysctl.d/99-multihomed-arp.conf
sysctl --system > /dev/null
for nic in "${CLUSTER_NIC}" "${MGMT_NIC}"; do
  ip link show "${nic}" &>/dev/null && ip neigh flush dev "${nic}"
done

echo "==> NetworkManager ignores Calico's interfaces"
# Otherwise it runs DHCP on them and removes the pod routes from time to time.
cat > /etc/NetworkManager/conf.d/calico.conf <<'CONF'
[keyfile]
unmanaged-devices=interface-name:cali*;interface-name:tunl*;interface-name:vxlan.calico;interface-name:vxlan-v6.calico;interface-name:wireguard.cali;interface-name:wg-v6.cali
CONF
systemctl reload NetworkManager || systemctl restart NetworkManager

echo "==> Blacklist dell_smm_hwmon (Dell machines only)"
# Reading the fan sensors through this driver can hang node-exporter for good.
if grep -qi dell /sys/class/dmi/id/sys_vendor 2>/dev/null; then
  echo "blacklist dell_smm_hwmon" > /etc/modprobe.d/blacklist-dell-smm.conf
  modprobe -r dell_smm_hwmon 2>/dev/null || echo "    module busy or not loaded; blacklist applies at next boot"
else
  echo "    not a Dell machine, skipping"
fi

echo "==> containerd, from Docker's apt repository"
apt-get update -qq
apt-get install -y -qq ca-certificates curl gnupg
install -m 0755 -d /etc/apt/keyrings
if [[ ! -f /etc/apt/keyrings/docker.gpg ]]; then
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
fi
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -qq
apt-get install -y -qq containerd.io

# containerd.io replaces Ubuntu's docker.io. If Docker was in use, install Docker's own
# package so it keeps working.
if systemctl list-unit-files docker.service &>/dev/null || dpkg -l docker-ce &>/dev/null 2>&1; then
  echo "    Docker found, installing docker-ce next to containerd"
  apt-get install -y -qq docker-ce docker-ce-cli docker-buildx-plugin
  systemctl enable --now docker
fi

if [[ -n "${PROXY_URL}" ]]; then
  echo "==> Proxy for containerd"
  # containerd is a system service and does not read /etc/environment.
  mkdir -p /etc/systemd/system/containerd.service.d
  cat > /etc/systemd/system/containerd.service.d/http-proxy.conf <<CONF
[Service]
Environment="HTTP_PROXY=${PROXY_URL}"
Environment="HTTPS_PROXY=${PROXY_URL}"
Environment="NO_PROXY=${NO_PROXY_LIST}"
CONF
fi

echo "==> containerd configuration (systemd cgroup driver, the same as kubelet)"
mkdir -p /etc/containerd
containerd config default > /etc/containerd/config.toml
sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml

echo "==> NVIDIA container toolkit (only with a working NVIDIA driver)"
NVIDIA_CTK_VERSION="1.20.1-1"
if lspci | grep -qi nvidia; then
  if command -v nvidia-smi &>/dev/null && nvidia-smi &>/dev/null; then
    if [[ ! -f /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg ]]; then
      curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | \
        gpg --batch --yes --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
    fi
    curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
      sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
      > /etc/apt/sources.list.d/nvidia-container-toolkit.list

    apt-get update -qq
    apt-get install -y -qq \
      nvidia-container-toolkit-base="${NVIDIA_CTK_VERSION}" \
      libnvidia-container1="${NVIDIA_CTK_VERSION}" \
      libnvidia-container-tools="${NVIDIA_CTK_VERSION}" \
      nvidia-container-toolkit="${NVIDIA_CTK_VERSION}"
    apt-mark hold nvidia-container-toolkit-base libnvidia-container1 libnvidia-container-tools nvidia-container-toolkit

    # On containerd 2.x this writes /etc/containerd/conf.d/99-nvidia.toml.
    nvidia-ctk runtime configure --runtime=containerd

    echo ""
    echo "    GPU ready. After the node has joined, label it: nvidia.com/gpu.present=true"
  else
    echo "    NVIDIA GPU found, but nvidia-smi does not work. Install the driver, reboot and run this again"
  fi
else
  echo "    no NVIDIA GPU, skipping"
fi

systemctl daemon-reload
systemctl enable --now containerd
systemctl restart containerd

echo "==> Done. Next: registry access, then install-k8s-packages.sh"
