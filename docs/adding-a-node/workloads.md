# Workloads on a new node

A new node starts almost empty. Kubernetes puts the per-node services on it by itself, but
it does not move pods that already run elsewhere, and it does not start more copies of
anything. This page lists what to change so that the node is used.

## What needs a change

| Workload | How it is placed | With a new node |
|---|---|---|
| ingress-nginx, node-exporter, CephFS driver, Calico, kube-proxy | one per node (DaemonSet) | nothing, they start [by themselves](joining-kubernetes.md#what-starts-by-itself) |
| backend API, backend worker, Airflow webserver, Airflow scheduler | spread evenly over the nodes | raise the number of replicas |
| Prometheus | at most one per node | optional |
| PostgreSQL | different nodes preferred | optional |
| CoreDNS | at most one per node | optional |
| GeoServer, RabbitMQ, registry, Grafana, Alertmanager | one pod on any node | nothing |
| load balancer, pod registry | one pod on a node that has their image | nothing |

## One copy per node

The backend and Airflow Deployments have a `topologySpreadConstraints` rule that keeps the
number of pods on any two nodes within one of each other. What happens depends on the
number of replicas *r* and the number of nodes *N*:

| Replicas | Result |
|---|---|
| *r* smaller than *N* | *N* - *r* nodes get no copy |
| *r* equal to *N* | one copy on every node |
| *r* larger than *N* | some nodes get two copies |

So after going from *i* to *i* + 1 nodes, set the replicas to *i* + 1 to keep one copy on
every node. Nothing breaks if they stay at *i*. The new node then has no copy, and that
part of the cluster has the same capacity as before.

**Check the memory first.** One more copy of all four needs about 7 GiB while idle. A
backend API pod needs more while it computes layers. The two backend Deployments do not
reserve memory, so Kubernetes does not check that there is enough. On a Ceph storage host,
keep in mind what the [OSDs use](before-you-start.md#the-machine).

```bash
kubectl top nodes
```

**Change the manifests,** not only the running objects, or the next `kubectl apply` sets
the old number again. The field is `replicas` in:

- [`05-backend/api.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/api.yaml)
- [`05-backend/worker.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/worker.yaml)
- [`06-airflow/webserver.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/webserver.yaml)
- [`06-airflow/scheduler.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/scheduler.yaml)

Fill in the [placeholders](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/README.md#placeholders)
and compare each file with the cluster before applying it. Only the number of replicas
should differ:

```bash
kubectl diff -f api.yaml
kubectl apply -f api.yaml
```

The pods that already run are not restarted by this. Check where the new ones went:

```bash
kubectl get pods -n corestack -o wide
```

**Raise the scheduler and the API together.** Each Airflow scheduler may run up to 64
tasks at once, so one more scheduler can send more requests to the backend. Each API pod
handles 8 requests at a time.

## Prometheus

Every Prometheus replica collects all metrics on its own, so more replicas do not share
the work. They only allow more nodes to fail. Three are enough for most cases.

To add one, raise `prometheus.prometheusSpec.replicas` in
[`09-monitoring/values.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/09-monitoring/values.yaml)
and [upgrade the Helm release](../architecture/monitoring.md#changing-it). The new replica
gets its own 20 Gi volume on its node and starts without older data. There cannot be more
replicas than nodes: the extra ones would stay `Pending`.

The new node itself is monitored without any change.

## PostgreSQL

The database has one primary, and the other instances are copies of it. Another instance
does not make writes faster, but allows one more node to be lost.

To add one, raise `instances` in
[`03-database/postgres-cnpg.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/03-database/postgres-cnpg.yaml).
CloudNativePG then copies the data from the running cluster. Do not go above the number of
nodes. The instances only prefer to be on different nodes, so two could end up on the same
one, and both would be lost with it.

## CoreDNS

Two replicas answer the DNS queries of all pods. If DNS becomes slow in a larger cluster,
add a replica:

```bash
kubectl scale deployment coredns -n kube-system --replicas=<number>
```

## Requests from outside

ingress-nginx answers on port 80 of the new node as soon as it runs. Check it from any
node:

```bash
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' \
  http://192.168.100.<N>/airflow/health      # 200
```

Users only reach it if something sends them there. The public host name points at certain
node addresses, and a new node is not added to it automatically. If the node should take
requests from outside, its address has to be added to the DNS entry, or to the proxy or
load balancer in front of the cluster.

## Settings that list nodes

A few settings contain addresses and do not follow a new node:

| Setting | When to change it |
|---|---|
| MON addresses in the CephFS driver and in `/etc/fstab` | the node [runs a MON](adding-to-ceph.md#7-mon-mgr-and-mds) |
| MGR addresses for the Ceph dashboard and its metrics | the node [runs a MGR](adding-to-ceph.md#7-mon-mgr-and-mds) |
| `NO_PROXY` in the backend manifests, `/etc/environment` and containerd | the node is in a different subnet than the other nodes |
