# Manifests

Kubernetes manifests for the Corestack cluster. Folders are named after the
component they hold, and the number in front is the order to apply them in.

| Folder | What it holds |
|---|---|
| `00-cluster/` | namespaces, the local-path provisioner and StorageClasses, the NVIDIA device plugin |
| `02-ceph/` | ceph-csi Helm values, the CephFS StorageClasses, the static CephFS volumes, the Ceph dashboard Service |
| `03-database/` | the CloudNativePG Postgres cluster and its databases |
| `04-rabbitmq/` | RabbitMQ, the Celery broker |
| `05-backend/` | the Corestack backend API and worker, and the image patch they use |
| `06-airflow/` | Airflow webserver and scheduler, with the STAC/STACD browsers and catalog |
| `07-geoserver/` | GeoServer |
| `08-ingress-nginx/` | the ingress controller and `routes.yaml`, the full routing table |
| `09-monitoring/` | kube-prometheus-stack Helm values and the Ceph scrape config |
| `10-ops/` | the nightly backup to the HDD tier |
| `11-registry/` | the cluster's container registry |
| `secrets/` | example Secrets (`*.example.yaml`) |

## Installed separately

These are installed with their upstream manifests or Helm charts rather than
files in this folder. The Setup pages give the exact commands.

| Component | Version |
|---|---|
| Calico (CNI) | operator install |
| Ceph | cephadm |
| CloudNativePG operator | 1.30.1 |
| ceph-csi-cephfs | Helm chart 3.18.2, values in `02-ceph/csi-values.yaml` |
| kube-prometheus-stack | Helm chart 90.1.1, values in `09-monitoring/values.yaml` |

## Placeholders

Values that are specific to one cluster are written as `<NAME>`. Replace them
before applying:

| Placeholder | Meaning |
|---|---|
| `<PUBLIC_HOST>` | host name users reach the cluster at |
| `<NODE_SUBNET>` | subnet of the nodes' main network, e.g. `10.0.0.0/24` |
| `<PROXY>` | outbound HTTP proxy as `host:port` (drop the proxy settings if there is none) |
| `<CEPH_FSID>` | output of `ceph fsid` |
| `<MON_IP_n>` | Ceph monitor addresses on the storage network |
| `<MGR_IP_n>` | addresses of the hosts that run a Ceph MGR |
| `<FERNET_KEY>` | encryption key for the backend |
| `<GEOSERVER_PASSWORD>` | GeoServer admin password |
| `<GEOSERVER_BASIC_AUTH>` | `base64("admin:<GEOSERVER_PASSWORD>")`, for GeoServer's probes |
| `<GEE_PROJECT>`, `<GCS_BUCKET>` | Google Earth Engine project and storage bucket |

## Secrets

Real Secrets never go in this repo. For each `secrets/*.example.yaml`, copy it
without `.example`, fill it in and apply it; `.gitignore` keeps the copies out of
git. The Postgres role Secrets are created by command instead; see the header of
`03-database/postgres-cnpg.yaml`.
