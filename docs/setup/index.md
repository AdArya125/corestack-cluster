# Setup

This section builds the whole cluster from bare machines. The parts depend on each other,
so the order matters. Each page ends with a check. Do not go on before it passes, because
a mistake is much easier to find at the step where it was made.

| Step | Result | Needs |
|---|---|---|
| 1. [Preparing the machines](machines.md) | machines with the right network, kernel settings and packages | |
| 2. [Starting Kubernetes](kubernetes.md) | all nodes `Ready`, pods can reach each other | 1 |
| 3. [Basic services](basic-services.md) | namespaces, local volumes, ingress, GPUs, `kubectl top` | 2 |
| 4. [Storage](storage.md) | Ceph with two filesystems, usable by pods and nodes | 1, 2, 3 |
| 5. [Registry and images](registry-and-images.md) | the cluster's own registry with the backend image | 4 |
| 6. [Database](database.md) | PostgreSQL with all databases and roles | 3 |
| 7. [Applications](applications.md) | RabbitMQ, GeoServer, backend, Airflow, and their routes | 4, 5, 6 |
| 8. [Monitoring and backup](monitoring-and-backup.md) | Prometheus, Grafana, alerts and the nightly backup | 4, 6, 7 |
| 9. [Final checks](final-checks.md) | a tested cluster | all |

To add a machine to a cluster that already runs, use [Adding a
node](../adding-a-node/index.md) instead.

## What is needed

**At least three machines.** Kubernetes and Ceph both keep working when one of three is
lost, but not with two. What each machine should have is listed under [Before you
start](../adding-a-node/before-you-start.md#the-machine).

**Two networks.** One for users and the internet, and a fast one between the nodes, with
[jumbo frames](../architecture/nodes-and-networks.md#jumbo-frames) on the cards and on the
switch.

**Fixed addresses.** Kubernetes stores the addresses of the nodes in its certificates and
settings. If the node network uses DHCP, have the addresses reserved before starting.

**A host name for the users,** which points at one of the nodes.

**Ubuntu 22.04** with a user that may use `sudo`.

## Versions

These work together here:

| Part | Version |
|---|---|
| Kubernetes | 1.35 |
| containerd | 2.3 or 2.4 |
| Calico | 3.29.0 |
| Ceph | 20.2.4 |
| ceph-csi | Helm chart 3.18.2 |
| CloudNativePG | operator 1.30.1, PostgreSQL 16 |
| ingress-nginx | 1.14.3 |
| metrics-server | 0.7.2 |
| kube-prometheus-stack | Helm chart 90.1.1 |
| NVIDIA container toolkit and device plugin | 1.20.1 and 0.20.1 |
| Helm | 3 |

## The manifests

Almost everything is installed from the folder
[`manifests/`](https://github.com/AdArya125/corestack-cluster/tree/main/manifests) of this
repository. The number of each subfolder is the order in which it is applied. Work on a
copy, because it will contain values that do not belong into Git:

```bash
git clone https://github.com/AdArya125/corestack-cluster.git
cp -r corestack-cluster/manifests ~/cluster
cd ~/cluster
```

Values that differ from cluster to cluster are written in capital letters, such as
`<PUBLIC_HOST>`. This lists the ones that are still there:

```bash
grep -rnE '<[A-Z][A-Z_0-9]*>' . | grep -v README
```

What they mean is explained in
[`manifests/README.md`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/README.md#placeholders).
Each can be replaced in all files at once:

```bash
fill() { grep -rl "<$1>" . | xargs -r sed -i "s|<$1>|$2|g"; }

fill PUBLIC_HOST <host name for the users>
fill NODE_SUBNET <range of the node network>
fill PROXY <host>:<port>
```

Without a proxy, remove the lines that contain `<PROXY>` instead. In the two backend
files, also remove the part `export http_proxy=... && ` at the start of the command.

The values for Ceph are known after step 4, and the others when the pages ask for them.

All commands on the following pages run in `~/cluster` on the first node, unless they say
otherwise.
