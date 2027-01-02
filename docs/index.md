---
hide:
  - toc
---

# Corestack Cluster

This site documents the Kubernetes cluster that runs the CoRE Stack backend and
its data pipelines: how it is put together, how to build it from bare machines,
and how to run and extend it. The manifests and scripts it refers to are in the
[same repository](https://github.com/AdArya125/corestack-cluster).

The cluster runs on bare-metal nodes set up with kubeadm. Every node runs a copy
of the backend API, the backend worker and the Airflow webserver and scheduler,
behind an ingress controller that listens on all of them. Shared files live on
CephFS, and the databases on a three-instance PostgreSQL cluster managed by
CloudNativePG.

## Start here

| You want to... | Go to |
|---|---|
| see how the pieces fit together | [Architecture](architecture/index.md) |
| follow a request or a pipeline run through the system | [How it works](how-it-works/index.md) |
| build the cluster from scratch | [Setup](setup/index.md) |
| add a machine to a running cluster | [Adding a node](adding-a-node/index.md) |
| understand or extend the storage | [Distributed storage](storage/index.md) |
| work with the databases | [Database](database/index.md) |
| deploy a new frontend or backend service | [Adding a service](integration/index.md) |
| check health, restore a backup or fix a known problem | [Operations](operations/index.md) |
| find a manifest, script or benchmark | [Reference](reference/index.md) |

## Architecture

<div class="arch-diagram">
--8<-- "docs/assets/diagrams/architecture.svg"
</div>

Requests can arrive at port 80 of any node. ingress-nginx runs on every node and
sends each request to a service by its path (`/airflow`, `/stac`, `/geoserver`,
...). The backend and Airflow pods are spread one per node, so a node going down
leaves the others serving. A [load balancer](architecture/load-balancer.md) and a
[pod registry](architecture/pod-registry.md) form a second way to the backend, where long
requests wait in a queue for a free pod. The same layout holds for any number of nodes; the
[Adding a node](adding-a-node/index.md) section covers what changes when one joins.

## In this repository

| Folder | Contents |
|---|---|
| [`manifests/`](https://github.com/AdArya125/corestack-cluster/tree/main/manifests) | Kubernetes manifests, numbered in apply order |
| [`diagrams/`](https://github.com/AdArya125/corestack-cluster/tree/main/diagrams) | the scripts that draw the diagrams |
| [`docs/`](https://github.com/AdArya125/corestack-cluster/tree/main/docs) | the source of this site |
