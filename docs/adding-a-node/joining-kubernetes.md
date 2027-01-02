# Joining Kubernetes

The new machine is [prepared](preparing-the-os.md) and its [role](role.md) is chosen. This
page joins it to Kubernetes and checks that it works. Adding its disks to Ceph is a
separate step.

`kubectl` commands run on an existing control-plane node. The commands that start with
`sudo kubeadm join` or `sudo kubeadm reset` run on the new node.

Before starting, make sure that every existing node is `Ready`:

```bash
kubectl get nodes
```

Also look at the address of the API:

```bash
kubectl cluster-info
```

If it contains a name and not an address, the new node has to know this name and must not
ask the proxy for it. Do [step 3](../setup/machines.md#3-a-name-for-the-kubernetes-api)
and the remark about the proxy in [step
4](../setup/machines.md#4-prepare-the-operating-system) of the setup on it first.

## Joining as a worker

1. On an existing control-plane node, create a join command:

    ```bash
    sudo kubeadm token create --print-join-command
    ```

    It prints a complete `kubeadm join` command. The token in it is valid for 24 hours.
    Anyone who has it can add a machine to the cluster, so do not store or share it.

2. On the new node, run the printed command with `sudo`:

    ```bash
    sudo kubeadm join <API server>:6443 --token <token> \
      --discovery-token-ca-cert-hash sha256:<hash>
    ```

3. Watch the node appear:

    ```bash
    kubectl get nodes -o wide
    ```

    It shows `NotReady` for the first minutes, while the Calico images are downloaded, and
    then `Ready`.

## Joining as a control-plane node

A control-plane node also needs the cluster's certificates. They are handed over
encrypted, through the cluster itself.

1. On an existing control-plane node, upload the certificates. This prints a certificate
   key:

    ```bash
    sudo kubeadm init phase upload-certs --upload-certs
    ```

    The key is valid for two hours. Create a new one for each node.

2. Create the join command with that key:

    ```bash
    sudo kubeadm token create --print-join-command \
      --certificate-key <certificate key>
    ```

3. On the new node, run the printed command with `sudo`. It ends with `--control-plane
   --certificate-key <certificate key>`.

4. Remove the taint, so that the node also runs normal workloads:

    ```bash
    kubectl taint nodes <node> node-role.kubernetes.io/control-plane:NoSchedule-
    ```

    The `-` at the end removes it. While the taint is there, the CephFS driver does not
    run on the node either, so its pods could not mount shared volumes.

5. Check that the node has its own etcd member and API server:

    ```bash
    kubectl get pods -n kube-system -o wide | grep <node>
    ```

    `etcd`, `kube-apiserver`, `kube-controller-manager` and `kube-scheduler` have to be
    `Running`.

If a second node has to become a control-plane node to keep the number odd, continue with
it now.

## GPU label

The NVIDIA device plugin only runs on nodes that have a certain label. Set it if the node
has a GPU:

```bash
kubectl label node <node> nvidia.com/gpu.present=true
```

A minute later the GPU is available. This prints the number of GPUs:

```bash
kubectl get node <node> -o jsonpath='{.status.allocatable.nvidia\.com/gpu}{"\n"}'
```

## What starts by itself

These run on every node, and Kubernetes starts them on the new one without any further
step:

| Pod | Namespace | Purpose |
|---|---|---|
| `calico-node`, `csi-node-driver` | `calico-system` | pod network |
| `kube-proxy` | `kube-system` | Services |
| `ceph-csi-cephfs-nodeplugin` | `ceph-csi-cephfs` | mounts CephFS volumes into pods |
| `ingress-nginx-controller` | `ingress-nginx` | answers HTTP requests on the node's port 80 |
| `monitoring-prometheus-node-exporter` | `monitoring` | host metrics |
| `nvidia-device-plugin-daemonset` | `kube-system` | GPU, only with the label above |

List everything on the node:

```bash
kubectl get pods -A -o wide --field-selector spec.nodeName=<node>
```

Pods can already use CephFS volumes here. The node does not need disks of its own in Ceph
for that.

## Checking the network

**Calico uses the storage network.** This has to print `192.168.100.<N>/24`:

```bash
kubectl get node <node> \
  -o jsonpath='{.metadata.annotations.projectcalico\.org/IPv4Address}{"\n"}'
```

If it prints nothing, Calico has not found an address on the storage network. Check that
the 10GbE card is up and has its address.

**A pod on the node works.** Start a test pod there:

```bash
kubectl run node-test --image=busybox:1.36 --restart=Never \
  --overrides='{"apiVersion":"v1","spec":{"nodeName":"<node>"}}' -- sleep 600
```

When it is `Running`, check its MTU and that it finds cluster services by name:

```bash
kubectl exec node-test -- cat /sys/class/net/eth0/mtu       # 8950
kubectl exec node-test -- nslookup kubernetes.default.svc.cluster.local
kubectl delete pod node-test
```

**The registry can be reached.** Run this on the new node. `401` is the right answer,
because the registry asks for a login:

```bash
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' http://localhost:31500/v2/
```

## If the join fails

| Message or symptom | Cause | What to do |
|---|---|---|
| `a Node with name ... already exists` | the host name is taken, or the node was in the cluster before | choose [another name](before-you-start.md#host-name). If it is the same machine joining again, remove the old entry with `kubectl delete node <node>` |
| `... kubelet.conf already exists` or `Port 10250 is in use` | the machine is still joined, or an earlier attempt stopped halfway | run `sudo kubeadm reset -f` on it, then join again |
| the token or the certificate key is refused | it has expired | create a new one |
| the node stays `NotReady` | usually the pod network has not started | look at the node's `calico-node` pod |

## Turning a worker into a control-plane node

[Changing the role later](role.md#changing-the-role-later) explains when this is needed.
The node leaves the cluster and joins again:

1. Move its pods to other nodes. Read [Draining a node](draining.md) first:

    ```bash
    kubectl drain <node> --ignore-daemonsets --delete-emptydir-data
    ```

2. On the node itself:

    ```bash
    sudo kubeadm reset -f
    ```

3. Remove the old entry:

    ```bash
    kubectl delete node <node>
    ```

4. Follow [Joining as a control-plane node](#joining-as-a-control-plane-node), and set the
   [GPU label](#gpu-label) again. Labels are lost when the entry is removed.
