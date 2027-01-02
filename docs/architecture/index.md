# Architecture

The cluster runs the CoRE Stack backend, its Airflow pipelines and the services
around them on a few bare-metal machines. This page is the map: what runs
where, how a request gets in, where data is kept, and what happens when a node
goes down. The pages below it go through each part in detail.

## Nodes

The nodes are set up the same way, with kubeadm, and in the current cluster
every node is both a control-plane node and a worker. A new node can join as
either; [Adding a node](../adding-a-node/index.md) covers the choice.

Each node has two network links: one for users and the outside world, and a
10GbE link that carries storage and pod-to-pod traffic. See
[Nodes and networks](nodes-and-networks.md).

## What runs where

| Component | Kind | Copies | Placement | Data |
|---|---|---|---|---|
| [ingress-nginx](ingress.md) | DaemonSet | one per node | every node | none |
| [backend API](backend.md) | Deployment | 3 | one per node | code on CephFS |
| [backend worker](backend.md) | Deployment | 3 | one per node | code on CephFS |
| [Airflow webserver](airflow.md) | Deployment | 3 | one per node | DAGs, catalog and logs on CephFS |
| [Airflow scheduler](airflow.md) | Deployment | 3 | one per node | DAGs and logs on CephFS |
| [RabbitMQ](backend.md#rabbitmq) | Deployment | 1 | any node | none |
| [load balancer](load-balancer.md) | Deployment | 1 | any node with its image | none, its queues are in memory |
| [pod registry](pod-registry.md) | Deployment | 1 | any node with its image | none |
| [GeoServer](geoserver.md) | Deployment | 1 | any node | data directory on CephFS |
| [PostgreSQL (CloudNativePG)](../database/index.md) | Cluster | 3 instances | different nodes | a local volume per instance |
| [Container registry](registry.md) | Deployment | 1 | any node | images on CephFS |
| [Prometheus](monitoring.md) | StatefulSet | 3 | one per node | a local volume per replica |
| [Grafana, Alertmanager](monitoring.md) | Deployment, StatefulSet | 1 each | any node | Grafana keeps its data in PostgreSQL |
| [Ceph daemons](../storage/index.md) | cephadm containers | | see below | the nodes' data disks |

"One per node" is enforced with `topologySpreadConstraints` on the hostname, so
the copies never pile up on one machine. With more nodes than replicas, some
nodes simply run none.

Ceph runs outside Kubernetes. cephadm manages its daemons as containers on the
hosts: an OSD for each data disk, and MON, MGR and MDS daemons on some of the
nodes. Kubernetes reaches it through the ceph-csi driver.

## How a request gets in

1. The public host name points at a node's address. Every node answers on
   port 80.
2. ingress-nginx runs on every node with `hostNetwork`, so it receives the
   request directly on the node's port 80.
3. It matches the path (`/airflow`, `/stac`, `/geoserver`, ...) against the
   routing table and forwards the request to that Service.
4. The Service sends it to one of its pods, which can be on any node.

The routing table and the reasons behind each route are on the
[Ingress](ingress.md) page.

The backend API has no route of its own. Other pods reach it inside the cluster,
in one of two ways:

- **directly,** through `corestack-api-service`. The pipelines that produce
  layers work this way.
- **through the [load balancer](load-balancer.md),** which keeps requests in a
  queue and gives each one to a free pod. The [pod registry](pod-registry.md)
  tells it which pods are free. This way runs next to the direct one and has its
  own backend pods.

## Where data is kept

- **CephFS** holds everything that has to be shared between nodes: the backend
  code (pods mount it rather than having it baked into the image), Airflow's
  DAGs, logs and STAC catalog, GeoServer's data directory and the registry's
  images. It has two tiers: `cephfs` on NVMe for live data, and `cephfs-hdd` on
  hard disks for backups. See [Distributed storage](../storage/index.md).
- **PostgreSQL** holds the backend's database, Airflow's metadata, the STACD
  catalog database and Grafana's data. It is one CloudNativePG cluster with a
  primary and two replicas. See [Database](../database/index.md).
- **Node-local volumes** hold only data that already has copies on other
  nodes: each Postgres instance and each Prometheus replica has its own.

A [nightly job](backups.md) copies the whole NVMe tier and dumps every database
onto the HDD tier, with snapshot history.

## When a node goes down

| Part | What happens |
|---|---|
| Incoming requests | The other nodes keep answering on their own addresses. |
| Pods spread one per node | The copies on the other nodes keep serving. |
| Single-instance services | Kubernetes starts them on another node, by default about five minutes after it marks the node unreachable. |
| PostgreSQL | If the primary was on that node, CloudNativePG promotes a replica. Replication is asynchronous, so the last few transactions before the failure can be lost. |
| Ceph | Data is erasure-coded 2+1 across the nodes, so one node can be lost without losing data. Ceph's MONs keep quorum with one of three down. |
| Kubernetes control plane | etcd has three members and keeps quorum with one down. |
