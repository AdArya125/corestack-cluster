#!/usr/bin/env bash
# Installs kubelet, kubeadm and kubectl and holds their versions.
# Run it on every node after node-prep.sh.
#
#   sudo ./install-k8s-packages.sh
#
# K8S_VERSION is the minor version. Use the one the cluster runs (kubectl version).
# Behind an HTTP proxy, set PROXY_URL and NODE_SUBNET as for node-prep.sh, unless the
# proxy variables are already in the environment.

set -euo pipefail

K8S_VERSION="${K8S_VERSION:-v1.35}"
PROXY_URL="${PROXY_URL:-}"

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo ./install-k8s-packages.sh)" >&2
  exit 1
fi

if [[ -n "${PROXY_URL}" ]]; then
  NODE_SUBNET="${NODE_SUBNET:?set NODE_SUBNET when PROXY_URL is set}"
  NO_PROXY_LIST="localhost,127.0.0.1,${NODE_SUBNET},10.96.0.0/12,10.244.0.0/16,.svc,.svc.cluster.local,cluster.local,kubernetes,kubernetes.default"
  export http_proxy="${http_proxy:-$PROXY_URL}" https_proxy="${https_proxy:-$PROXY_URL}"
  export HTTP_PROXY="${HTTP_PROXY:-$PROXY_URL}" HTTPS_PROXY="${HTTPS_PROXY:-$PROXY_URL}"
  export no_proxy="${no_proxy:-$NO_PROXY_LIST}" NO_PROXY="${NO_PROXY:-$NO_PROXY_LIST}"
fi

echo "==> Kubernetes ${K8S_VERSION} apt repository"
apt-get update -qq
apt-get install -y -qq apt-transport-https ca-certificates curl gpg
install -m 0755 -d /etc/apt/keyrings
curl -fsSL "https://pkgs.k8s.io/core:/stable:/${K8S_VERSION}/deb/Release.key" | \
  gpg --batch --yes --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg
chmod a+r /etc/apt/keyrings/kubernetes-apt-keyring.gpg
echo "deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/${K8S_VERSION}/deb/ /" \
  > /etc/apt/sources.list.d/kubernetes.list

echo "==> kubelet, kubeadm, kubectl"
apt-get update -qq
apt-get install -y -qq kubelet kubeadm kubectl

echo "==> Hold the versions, so a routine upgrade does not move them"
apt-mark hold kubelet kubeadm kubectl

echo "==> Done. Next: join the cluster with kubeadm"
