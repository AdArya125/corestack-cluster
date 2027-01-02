# Starting Kubernetes

The first node starts the cluster, gets the pod network, and then the others join. Until
the network is there, the first node shows `NotReady`.

## 1. Start the first node

```bash
sudo kubeadm init \
  --control-plane-endpoint=k8s-api:6443 \
  --apiserver-advertise-address=<node address of this node> \
  --pod-network-cidr=10.244.0.0/16 \
  --upload-certs
```

| Option | Meaning |
|---|---|
| `--control-plane-endpoint` | the [name](machines.md#3-a-name-for-the-kubernetes-api) under which everyone reaches the API. Without it, no other control-plane node can join later |
| `--apiserver-advertise-address` | the address of this node on the node network |
| `--pod-network-cidr` | the range for the addresses of pods. It must not overlap with any real network, and cannot be changed later |
| `--upload-certs` | lets other control-plane nodes fetch the certificates |

Services get addresses from `10.96.0.0/12`, which is the default.

This downloads images and takes some minutes. At the end it prints commands for joining.
They contain secrets and are not needed, because new ones can be made at any time.

Give the current user access to the cluster:

```bash
mkdir -p ~/.kube
sudo cp /etc/kubernetes/admin.conf ~/.kube/config
sudo chown "$(id -u):$(id -g)" ~/.kube/config
kubectl get nodes        # one node, NotReady
```

This file gives full control over the cluster. Do not copy it to other places without
need.

## 2. Install the pod network

Calico is installed by an operator:

```bash
kubectl create -f \
  https://raw.githubusercontent.com/projectcalico/calico/v3.29.0/manifests/tigera-operator.yaml
```

Then tell it how the network should look. Save this as `calico.yaml`:

```yaml
apiVersion: operator.tigera.io/v1
kind: Installation
metadata:
  name: default
spec:
  calicoNetwork:
    bgp: Enabled
    ipPools:
      - name: default-ipv4-ippool
        cidr: 10.244.0.0/16
        blockSize: 26
        encapsulation: VXLANCrossSubnet
        natOutgoing: Enabled
        nodeSelector: all()
    nodeAddressAutodetectionV4:
      cidrs: ["192.168.100.0/24"]
---
apiVersion: operator.tigera.io/v1
kind: APIServer
metadata:
  name: default
spec: {}
```

- **`cidr`** has to be the range from `--pod-network-cidr`.
- **`nodeAddressAutodetectionV4`** sends the traffic between pods over the fast storage
  network. Without it, Calico may choose the slow one.

[Pod networking](../architecture/nodes-and-networks.md#pod-networking) explains the other
settings.

```bash
kubectl create -f calico.yaml
kubectl get tigerastatus          # wait until AVAILABLE is True everywhere
kubectl get nodes                 # the node is Ready
```

**Set the packet size.** Pods should use the jumbo frames of the storage network. Calico's
own detection can take the smaller size of the other card, so set it by hand. Pods that
already run keep the old size until they start again:

```bash
kubectl patch felixconfiguration default --type merge -p '{"spec":{"vxlanMTU":8950}}'
kubectl rollout restart deployment/coredns -n kube-system
kubectl rollout restart deployment/calico-apiserver -n calico-apiserver
kubectl rollout restart deployment/calico-kube-controllers -n calico-system
```

## 3. Add the other nodes

Join them one after another, and wait until each one is `Ready` before starting the next:

- with three nodes, all as [control-plane
  nodes](../adding-a-node/joining-kubernetes.md#joining-as-a-control-plane-node)
- further ones according to [their role](../adding-a-node/role.md#the-rule)

While there are two control-plane nodes, the cluster is less safe than with one: if either
fails, it stops. So add the third directly after the second.

**Let the first node run workloads too.** kubeadm keeps normal pods away from
control-plane nodes. For the joined nodes, the page above removes this block. Do it for
the first one as well:

```bash
kubectl taint nodes <first node> node-role.kubernetes.io/control-plane:NoSchedule-
```

**Label the nodes that have a GPU:**

```bash
kubectl label node <node> nvidia.com/gpu.present=true
```

## 4. Spread the DNS

CoreDNS answers all queries for names in the cluster. Its two pods were started while
there was only one node, and may both still be there. If that node fails, no name can be
found any more. This forces them onto different nodes:

```bash
kubectl patch deployment coredns -n kube-system --type merge -p '
spec:
  template:
    spec:
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            - labelSelector:
                matchLabels: {k8s-app: kube-dns}
              topologyKey: kubernetes.io/hostname'

kubectl get pods -n kube-system -l k8s-app=kube-dns -o wide
```

An update of Kubernetes with `kubeadm` can set CoreDNS back to its defaults. Check this
afterwards.

## Check

```bash
kubectl get nodes -o wide                                   # all Ready
kubectl get pods -A | grep -vE 'Running|Completed'          # only the header
kubectl get pods -n kube-system -l component=etcd           # one for each control-plane node
```

**Calico uses the storage network.** Every line has to show an address from
`192.168.100.0/24`:

```bash
kubectl get nodes -o custom-columns=\
'NODE:.metadata.name,ADDRESS:.metadata.annotations.projectcalico\.org/IPv4Address'
```

**Pods reach each other on all nodes.** This starts one web server on each of three nodes,
behind a Service:

```bash
kubectl create deployment net-test --image=nginx:1.27-alpine --replicas=3
kubectl expose deployment net-test --port=80
kubectl get pods -l app=net-test -o wide        # Running, on different nodes
kubectl get svc net-test                        # shows the address of the Service
```

On **every** node, ask the Service several times. Each answer has to be `200`:

```bash
for i in 1 2 3 4 5 6; do
  curl --noproxy '*' -s -m 5 -o /dev/null -w '%{http_code}\n' http://<address of the Service>
done
```

Some answers that fail while others work mean that the pods on one node cannot be reached.
Then check the packet size and the addresses of this node.

**Names are found,** and the packet size is right:

```bash
POD=$(kubectl get pods -l app=net-test -o name | head -1)
kubectl exec $POD -- nslookup net-test.default.svc.cluster.local
kubectl exec $POD -- cat /sys/class/net/eth0/mtu        # 8950
```

Clean up:

```bash
kubectl delete deployment,service net-test
```
