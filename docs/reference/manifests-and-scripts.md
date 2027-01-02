# Manifests and scripts

## Manifests

The number of a folder is the order in which it is applied.
[`manifests/README.md`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/README.md)
explains the placeholders in the files.

| File in `manifests/` | What it installs | Explained under |
|---|---|---|
| [`00-cluster/namespaces.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/00-cluster/namespaces.yaml) | the namespaces `storage`, `corestack` and `monitoring` | [Basic services](../setup/basic-services.md#1-namespaces) |
| [`00-cluster/local-path.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/00-cluster/local-path.yaml) | volumes on local disks: `local-path` and `local-path-retain` | [Choosing storage](../integration/storage.md#the-storageclasses) |
| [`00-cluster/gpu-device-plugin.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/00-cluster/gpu-device-plugin.yaml) | NVIDIA device plugin and the runtime class `nvidia` | [GPUs](../architecture/gpu.md) |
| [`02-ceph/csi-values.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/csi-values.yaml) | Helm values of the CephFS driver, with the StorageClass `cephfs` | [The CephFS driver](../storage/connecting.md#the-cephfs-driver) |
| [`02-ceph/storageclasses.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/storageclasses.yaml) | the StorageClass `cephfs-hdd` | [StorageClasses](../storage/connecting.md#storageclasses) |
| [`02-ceph/volumes.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/volumes.yaml) | volumes with fixed folders: `stacd-data` and `geoserver-data` | [Volumes with a fixed folder](../storage/connecting.md#volumes-with-a-fixed-folder) |
| [`02-ceph/dashboard.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/dashboard.yaml) | makes the Ceph dashboard reachable for the ingress | [Ceph dashboard](../architecture/monitoring.md#ceph-dashboard) |
| [`03-database/postgres-cnpg.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/03-database/postgres-cnpg.yaml) | PostgreSQL with all roles and databases | [Database](../database/index.md) |
| [`04-rabbitmq/rabbitmq.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/04-rabbitmq/rabbitmq.yaml) | RabbitMQ | [Backend](../architecture/backend.md#rabbitmq) |
| [`05-backend/api.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/api.yaml) | backend API | [Backend](../architecture/backend.md) |
| [`05-backend/worker.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/worker.yaml) | backend worker | [Backend](../architecture/backend.md) |
| [`05-backend/image/Dockerfile.geopandas1`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/image/Dockerfile.geopandas1) | the layer on top of the backend image | [The image](../architecture/backend.md#the-image) |
| [`06-airflow/config.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/config.yaml) | settings that the webserver and the scheduler share | [Airflow](../architecture/airflow.md) |
| [`06-airflow/webserver.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/webserver.yaml) | Airflow webserver, with the browsers and the catalog | [Webserver](../architecture/airflow.md#webserver) |
| [`06-airflow/scheduler.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/scheduler.yaml) | Airflow scheduler | [Scheduler](../architecture/airflow.md#scheduler) |
| [`07-geoserver/geoserver.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/07-geoserver/geoserver.yaml) | GeoServer | [GeoServer](../architecture/geoserver.md) |
| [`08-ingress-nginx/controller.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/08-ingress-nginx/controller.yaml) | the ingress controller | [Ingress](../architecture/ingress.md#the-controller) |
| [`08-ingress-nginx/routes.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/08-ingress-nginx/routes.yaml) | all routes | [Routing table](../architecture/ingress.md#routing-table) |
| [`09-monitoring/values.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/09-monitoring/values.yaml) | Helm values of Prometheus, Grafana and Alertmanager | [Monitoring](../architecture/monitoring.md) |
| [`09-monitoring/ceph-scrape.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/09-monitoring/ceph-scrape.yaml) | metrics of Ceph for Prometheus | [Prometheus](../architecture/monitoring.md#prometheus) |
| [`10-ops/backup/cronjob.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/10-ops/backup/cronjob.yaml) | the nightly backup, with its script and volumes | [Backups](../architecture/backups.md) |
| [`10-ops/backup/alerts.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/10-ops/backup/alerts.yaml) | alerts for the backup | [Backups](../architecture/backups.md#alerts) |
| [`11-registry/registry.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/11-registry/registry.yaml) | the container registry | [Registry](../architecture/registry.md) |

**Secrets.** The folder
[`secrets/`](https://github.com/AdArya125/corestack-cluster/tree/main/manifests/secrets)
has examples without real values. They show which entries a Secret needs:

| Example | Used by |
|---|---|
| `airflow-credentials` | Airflow: database, administrator, token for the backend |
| `stacd-db-credentials` | Airflow: the STACD catalog |
| `grafana-admin` | Grafana: administrator |
| `grafana-db-credentials` | Grafana: its database |

## Installed from elsewhere

These parts come directly from their makers. The pages have the commands:

| Part | How | Where |
|---|---|---|
| Kubernetes | `kubeadm` | [Starting Kubernetes](../setup/kubernetes.md) |
| Calico | operator | [Install the pod network](../setup/kubernetes.md#2-install-the-pod-network) |
| metrics-server | manifest | [Use of CPU and memory](../setup/basic-services.md#4-use-of-cpu-and-memory) |
| Ceph | `cephadm` | [Building the Ceph cluster](../storage/building.md) |
| ceph-csi | Helm chart | [The CephFS driver](../storage/connecting.md#the-cephfs-driver) |
| CloudNativePG | operator manifest | [Install the operator](../setup/database.md#1-install-the-operator) |
| kube-prometheus-stack | Helm chart | [Monitoring](../setup/monitoring-and-backup.md#1-monitoring) |

The versions are listed under [Setup](../setup/index.md#versions).

## Scripts

| File | What it does | Explained under |
|---|---|---|
| [`scripts/node-prep.sh`](https://github.com/AdArya125/corestack-cluster/blob/main/scripts/node-prep.sh) | prepares a machine: proxy, kernel settings, storage network, containerd, GPU support | [Preparing the OS](../adding-a-node/preparing-the-os.md#3-node-preparation-script) |
| [`scripts/install-k8s-packages.sh`](https://github.com/AdArya125/corestack-cluster/blob/main/scripts/install-k8s-packages.sh) | installs `kubelet`, `kubeadm` and `kubectl` | [Kubernetes packages](../adding-a-node/preparing-the-os.md#6-kubernetes-packages) |
| [`diagrams/architecture.py`](https://github.com/AdArya125/corestack-cluster/blob/main/diagrams/architecture.py) | draws the picture on the home page | |
| [`diagrams/load_balancer.py`](https://github.com/AdArya125/corestack-cluster/blob/main/diagrams/load_balancer.py) | draws the picture of the load balancer | |

To draw a picture again after a change:

```bash
python3 diagrams/architecture.py docs/assets/diagrams/architecture.svg
python3 diagrams/load_balancer.py docs/assets/diagrams/load-balancer.svg
```

## This site

The pages are Markdown files in
[`docs/`](https://github.com/AdArya125/corestack-cluster/tree/main/docs), and
[`mkdocs.yml`](https://github.com/AdArya125/corestack-cluster/blob/main/mkdocs.yml)
contains the menu. To see changes before they are published:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/mkdocs serve
```

Every push to the branch `main` builds and publishes the site.
