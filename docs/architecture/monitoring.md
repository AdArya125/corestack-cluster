# Monitoring

Monitoring is the
[kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack)
Helm chart, version 90.1.1, installed as the release `monitoring` in the
`monitoring` namespace. Its settings are in
[`09-monitoring/values.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/09-monitoring/values.yaml).

| Component | Copies | Storage | Notes |
|---|---|---|---|
| Prometheus | 3, one per node | 20 Gi local volume each | keeps 15 days of metrics |
| Grafana | 1 | none; its data is in PostgreSQL | served at `/grafana` |
| Alertmanager | 1 | none | groups and routes alerts |
| node-exporter | one per node | none | host metrics |
| kube-state-metrics | 1 | none | Kubernetes object metrics |
| Prometheus operator | 1 | none | turns the chart's custom resources into running Prometheus and Alertmanager pods |

## Changing it

Only through `values.yaml` and Helm:

```bash
helm upgrade monitoring prometheus-community/kube-prometheus-stack \
  --version 90.1.1 -n monitoring -f values.yaml
```

Changes made directly to the running objects, with `kubectl patch` or
`kubectl edit`, are undone by the next `helm upgrade`, because Helm rebuilds
the objects from the values file. Before upgrading, render the chart with
`helm template` and compare it against the cluster with `kubectl diff`.

## Prometheus

There are three Prometheus replicas with required anti-affinity
(`podAntiAffinity: hard`), each with its own local volume. They do not share
data: each one scrapes every target on its own, so any one of them has the full
picture, and losing a node still leaves two. Metrics are kept for 15 days.

Besides what the chart sets up, Prometheus scrapes Ceph's MGR `prometheus`
module on port 9283 through a `ScrapeConfig`
([`09-monitoring/ceph-scrape.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/09-monitoring/ceph-scrape.yaml)).
It lists every host that runs a MGR; only the active one answers, so a MGR
failover needs no change.

## Grafana

Grafana keeps its users, settings and other state in the `grafana` database on
the CloudNativePG cluster (`GF_DATABASE_*` settings, with the password in the
Secret `grafana-db-credentials`). It has no volume, so it can start on any node.
Dashboards and data sources come from ConfigMaps, which the chart's sidecar
containers load at startup. The admin login comes from the Secret
`grafana-admin-credentials`.

Grafana is served from a sub-path: `root_url` ends in `/grafana/` and
`serve_from_sub_path` is on, so the ingress route passes the path through
unchanged.

## node-exporter

node-exporter runs with two collectors switched off: `--no-collector.hwmon` and
`--no-collector.thermal_zone`. On these Dell machines, reading the fan and
temperature sensors goes through the `dell_smm_hwmon` kernel driver, which can
hang inside a firmware call. A node-exporter stuck there kept a full CPU core
busy for weeks and could not be killed. The node preparation script also
blacklists `dell_smm_hwmon`.

Its filesystem collector skips `fuse.*` filesystems as well, because a
`statfs()` on a FUSE mount blocks whenever the filesystem behind it is slow.

## Alerts

The chart's default alert rules are on. One extra `PrometheusRule` watches the
nightly backup:
[`10-ops/backup/alerts.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/10-ops/backup/alerts.yaml)
(see [Backups](backups.md)). Firing alerts can be seen in Prometheus and in
Alertmanager.

## Ceph dashboard

Ceph has its own dashboard, built into the MGR daemons, at `/ceph-dashboard`.
It shows cluster health, OSDs, pools and the filesystems. The
[Ingress](ingress.md#how-the-routes-work) page explains how the route reaches
it.
