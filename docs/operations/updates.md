# Updates

Update one part at a time, and check the cluster in between. Keep this order when several
are due, because the parts at the bottom depend on those above:

| Part | How |
|---|---|
| operating system | [below](#the-operating-system) |
| Kubernetes | [below](#kubernetes) |
| Calico | [below](#calico) |
| Ceph, then the CephFS driver | [Updating Ceph](../storage/maintenance.md#updating-ceph) |
| PostgreSQL and its operator | [Failover and maintenance](../database/failover-and-maintenance.md#updating-postgresql) |
| ingress-nginx | [below](#ingress-nginx) |
| Prometheus and Grafana | [below](#monitoring) |
| applications | [Updating and removing](../integration/updating-and-removing.md#a-new-version) |

Before each of them, go through [Before every change](index.md#before-every-change).

## The operating system

Ubuntu installs security updates by itself every day. A new kernel only becomes active
after a restart. So restart the nodes from time to time, **one after the other**:

1. [Drain the node](../adding-a-node/draining.md).
2. Install the updates and restart:

    ```bash
    sudo apt-get update
    sudo apt-get upgrade
    sudo reboot
    ```

3. [Bring it back](../adding-a-node/draining.md#bringing-the-node-back), and do the [final
   checks](../adding-a-node/draining.md#final-checks).
4. Only then go on with the next node.

`kubelet`, `kubeadm` and `kubectl` are held, so `apt-get upgrade` does not touch them.
containerd is not held. When it is updated, it restarts, and the containers keep running.

After an update of `ceph-common`, look whether its [log
rule](../adding-a-node/adding-to-ceph.md#1-prepare-the-host-new-node) has come back. An
update of the NVIDIA driver needs a restart. Until then, no new GPU pod can start on this
node.

Do not change to a new release of Ubuntu this way. Set up the node again instead.

## Kubernetes

A version has three numbers, such as `1.35.8`. The last one stands for corrections and can
be raised at any time. The second one can only be raised **by one at a time**. Read the
[release notes](https://kubernetes.io/releases/) first, and check that Calico and the
other parts support the new version.

These steps follow the
[documentation](https://kubernetes.io/docs/tasks/administer-cluster/kubeadm/kubeadm-upgrade/).
Save the [state of Kubernetes](backup-and-restore.md#saving-the-state-of-kubernetes)
before starting.

**For a new second number,** first change the package source on all nodes, for example to
`v1.36`:

```bash
sudo sed -i 's#/v1\.35/#/v1.36/#' /etc/apt/sources.list.d/kubernetes.list
```

See which versions there are:

```bash
sudo apt-get update
apt-cache madison kubeadm | head
VERSION=1.35.12        # the version you want to install
```

**1. The first control-plane node.** Update `kubeadm`, and let it show what it would do:

```bash
sudo apt-mark unhold kubeadm
sudo apt-get install -y kubeadm="$VERSION-*"
sudo apt-mark hold kubeadm

sudo kubeadm upgrade plan
sudo kubeadm upgrade apply v$VERSION
```

`apply` replaces the parts of the control plane on this node, and renews its certificates.
The pods of the applications are not touched.

Then drain the node, and update the rest:

```bash
kubectl drain <node> --ignore-daemonsets --delete-emptydir-data

sudo apt-mark unhold kubelet kubectl
sudo apt-get install -y kubelet="$VERSION-*" kubectl="$VERSION-*"
sudo apt-mark hold kubelet kubectl
sudo systemctl daemon-reload
sudo systemctl restart kubelet

kubectl uncordon <node>
kubectl get nodes          # the node is Ready and shows the new version
```

**2. Every other node,** one after the other, in the same way. Only the command in the
middle is different. `plan` and `apply` are replaced by:

```bash
sudo kubeadm upgrade node
```

**3. Afterwards:**

- Check whether the two CoreDNS pods are still [on different
  nodes](../setup/kubernetes.md#4-spread-the-dns).
- Copy the new administrator file, because its certificate is new too: `sudo cp
  /etc/kubernetes/admin.conf ~/.kube/config`, then `sudo chown "$(id -u):$(id -g)"
  ~/.kube/config`.
- Raise `K8S_VERSION` in `scripts/install-k8s-packages.sh`, if the second number has
  changed, so that new nodes get the right version.

There is no way back to an older version.

## Calico

Check in the [documentation of
Calico](https://docs.tigera.io/calico/latest/operations/upgrading/kubernetes-upgrade)
which versions of Kubernetes the new one supports. Then replace the operator, which
updates the rest by itself:

```bash
kubectl apply --server-side --force-conflicts -f \
  https://raw.githubusercontent.com/projectcalico/calico/v<version>/manifests/tigera-operator.yaml
kubectl get tigerastatus
```

Some versions need a further file. The documentation says which.

The pods for the network are replaced one node after the other. Running connections stay.
Check the [packet size](../setup/kubernetes.md#check) afterwards.

## ingress-nginx

Change the version of the image in
[`08-ingress-nginx/controller.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/08-ingress-nginx/controller.yaml)
and apply the file. The pods are replaced one node after the other. While the pod of a
node restarts, this node does not answer on port 80 for some seconds.

Test all routes afterwards, above all `/stac` and `/stacd`. They use
[snippets](../architecture/ingress.md#how-the-routes-work), which earlier updates have
restricted.

## Monitoring

Look at the release notes of the chart, and compare before installing:

```bash
helm repo update
helm template monitoring prometheus-community/kube-prometheus-stack \
  --version <version> -n monitoring -f values.yaml | kubectl diff -f - | less
```

Helm does not update the definitions of the objects (CRDs). If the release notes say that
they have changed, apply them by hand as described there. Then run the command under
[Changing it](../architecture/monitoring.md#changing-it) with the new version.
