# Final checks

Everything is installed. Before people rely on the cluster, test it as a whole. The most
valuable test is the one that is easiest to do now and hardest to do later: take a node
away.

## 1. Everything is healthy

```bash
kubectl get nodes                                       # all Ready
kubectl get pods -A | grep -vE 'Running|Completed'      # only the header
kubectl get pvc -A | grep -v Bound                      # only the header
kubectl get cluster -n storage                          # READY equals INSTANCES
sudo ceph -s                                            # HEALTH_OK, all PGs active+clean
```

## 2. Users get in

Open these from a computer outside of the cluster, and log in where possible:

| Address | Shows |
|---|---|
| `http://<PUBLIC_HOST>/airflow` | Airflow |
| `http://<PUBLIC_HOST>/stac/` and `/stacd/` | the two browsers |
| `http://<PUBLIC_HOST>/geoserver/web/` | GeoServer |
| `http://<PUBLIC_HOST>/grafana/` | Grafana |
| `http://<PUBLIC_HOST>/ceph-dashboard/` | the Ceph dashboard |

Change the passwords that somebody else has seen during the setup.

## 3. A real job runs

Upload a [pipeline](../how-it-works/pipeline-run.md) and run it for one small area. It
uses nearly every part of the cluster: the routes, the database, Airflow, the backend, the
proxy, CephFS and GeoServer. If it succeeds and its layer can be seen in GeoServer, these
parts work together.

## 4. A node can be missing

Take one node after the other out of service, in the way described under [Draining a
node](../adding-a-node/draining.md), and restart it. While it is away, check through the
address of another node that the pages still open.

After each node, do the [final checks for a
node](../adding-a-node/draining.md#final-checks) before taking the next one.

[When something fails](../how-it-works/failures.md#a-node-fails) describes what should
happen, and how long it takes.

## 5. Write things down

These are needed when something goes wrong, and are then hard to find. Keep them outside
of the cluster:

- the values that were filled into the manifests
- the `FERNET_KEY` and the administrator passwords
- the key file `/etc/ceph/ceph.client.admin.keyring` and the output of `sudo ceph fsid`
- which machine has which serial number, disks and addresses

And put these dates into a calendar:

| What | When |
|---|---|
| certificates of Kubernetes | one year after the setup, or after the last update with `kubeadm upgrade`, which renews them. `sudo kubeadm certs check-expiration` shows the date |
| token of Airflow for the backend | 90 days, if no job renews it |

## What is not part of this setup

Two things that run on this cluster are not in this repository: the job that [renews the
token](../architecture/token-rotation.md), and the [load
balancer](../architecture/load-balancer.md) with the [pod
registry](../architecture/pod-registry.md). The cluster works without them.

## Starting again

If the setup of Kubernetes went wrong, a node can be set back. This removes Kubernetes
from it, and on the last control-plane node the whole cluster:

```bash
sudo kubeadm reset -f
sudo rm -rf /etc/cni/net.d
sudo reboot
```

The reboot also removes the network rules that Kubernetes has left. The preparation of the
operating system stays, so the node can go on with [Starting Kubernetes](kubernetes.md).

Ceph is not touched by this. Its data stays on the disks.
