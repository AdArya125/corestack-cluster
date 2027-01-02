# Addresses, ports and folders

## From outside

All pages are under `http://<PUBLIC_HOST>`, on port 80 of every node. The [routing
table](../architecture/ingress.md#routing-table) shows the Service behind each one.

| Path | Opens |
|---|---|
| `/airflow` | Airflow |
| `/stac`, `/stacd` | the two catalog browsers |
| `/catalog/catalog.json` | the catalog as data |
| `/geoserver` | GeoServer |
| `/grafana` | Grafana |
| `/ceph-dashboard/` | Ceph dashboard |

## Inside the cluster

Pods use these names. Within the same namespace, the first part is enough.

| Name | Port | Service |
|---|---|---|
| `postgres-ha-rw.storage.svc.cluster.local` | 5432 | PostgreSQL, reading and writing |
| `postgres-ha-ro.storage.svc.cluster.local` | 5432 | PostgreSQL, replicas only, reading |
| `corestack-api-service.corestack.svc.cluster.local` | 80 | backend API |
| `geoserver.corestack.svc.cluster.local` | 8080 | GeoServer |
| `rabbitmq.corestack.svc.cluster.local` | 5672 | RabbitMQ |
| `airflow-service.corestack.svc.cluster.local` | 8080, 8081, 8082, 8002 | Airflow, STACD browser, STAC browser, catalog |
| `lb.lb-testbed-9.svc.cluster.local` | 8080 | load balancer |
| `scheduler-monitor.pod-registry-9.svc.cluster.local` | 8080 | pod registry |
| `monitoring-kube-prometheus-prometheus.monitoring.svc.cluster.local` | 9090 | Prometheus |

## Networks

| Range | Used for |
|---|---|
| `192.168.100.0/24` | storage network between the nodes, 10GbE |
| `10.244.0.0/16` | pods |
| `10.96.0.0/12` | Services |
| `<NODE_SUBNET>` | node network, 1GbE |

## Ports on the nodes

For a firewall between the nodes, or to find out what occupies a port:

| Port | Used by |
|---|---|
| 22 | SSH |
| 80, 443 | ingress-nginx |
| 179 | Calico, exchange of routes |
| 2379, 2380 | etcd, on control-plane nodes |
| 2381 | metrics of etcd, only inside the node |
| 3300, 6789 | Ceph MON |
| 4789 (UDP) | Calico, only for nodes in different subnets |
| 5473 | Calico (Typha) |
| 6443 | Kubernetes API, on control-plane nodes |
| 6800 to 7568 | Ceph OSD, MDS and MGR |
| 8080 | Ceph dashboard, on hosts with a MGR |
| 9100 | node-exporter |
| 9283 | metrics of Ceph, on hosts with a MGR |
| 10250 | kubelet |
| 31500 | container registry, on every node |

The range 30000 to 32767 belongs to Services that are reachable on every node. Only 31500
is used.

## Namespaces

| Namespace | Contents |
|---|---|
| `corestack` | backend, Airflow, GeoServer, RabbitMQ, backup |
| `storage` | PostgreSQL |
| `monitoring` | Prometheus, Grafana, Alertmanager |
| `registry` | container registry |
| `ingress-nginx` | ingress controller |
| `cnpg-system` | operator of PostgreSQL |
| `ceph-csi-cephfs` | CephFS driver |
| `calico-system`, `calico-apiserver`, `tigera-operator` | pod network |
| `local-path-storage` | volumes on local disks |
| `kube-system` | Kubernetes itself, DNS, metrics-server, GPU device plugin |
| `lb-testbed-9`, `pod-registry-9`, `corestack-new-9` | load balancer, pod registry, and the newer backend behind them |

## Folders

**Shared, on every node:**

| Folder | Contents |
|---|---|
| `/mnt/cephfs/corestack/stacd/corestack_code` | code, settings and data of the backend |
| `/mnt/cephfs/corestack/stacd/airflow_dags` | pipelines |
| `/mnt/cephfs/corestack/stacd/airflow_logs` | logs of the pipeline steps |
| `/mnt/cephfs/corestack/stacd/stacd_catalog_data` | catalog files |
| `/mnt/cephfs/corestack/geoserver` | settings and layers of GeoServer |
| `/mnt/cephfs/volumes` | volumes created by Kubernetes |
| `/mnt/cephfs-hdd/backups` | nightly backup: `ssd_tier_backup`, `postgres` and `logs` |

**On a single node:**

| Folder | Contents |
|---|---|
| `/etc/kubernetes` | certificates, and the files that start the control plane |
| `/var/lib/etcd` | state of Kubernetes, on control-plane nodes |
| `/etc/containerd/certs.d` | access to the container registry |
| `/etc/ceph` | settings and keys of Ceph |
| `/var/lib/ceph` | data of the Ceph daemons |
| `/opt/local-path-provisioner` | local volumes |
| `/var/log/pods` | logs of the pods |
