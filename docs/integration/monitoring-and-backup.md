# Monitoring and backup

## What works without any change

[Prometheus](../architecture/monitoring.md) collects CPU, memory, restarts and the state
of every pod, in all namespaces. In Grafana, the dashboards whose names begin with
"Kubernetes / Compute Resources" show them per namespace and per pod.

The standard alerts also cover a new service, for example:

| Alert | Meaning |
|---|---|
| `KubePodCrashLooping` | a container keeps stopping |
| `KubePodNotReady` | a pod is not ready for a long time |
| `KubeDeploymentReplicasMismatch` | fewer pods run than the Deployment asks for |
| `KubeContainerWaiting` | a container cannot start, for example because of its image |
| `KubePersistentVolumeFillingUp` | a volume is nearly full |

`kubectl logs` shows the log of a pod. It is gone when the pod is deleted, so save it
first if it is needed later. After a crash, `--previous` shows the log of the container
before the restart:

```bash
kubectl logs -n <namespace> deploy/<service> --tail=100
kubectl logs -n <namespace> <pod> --previous
```

## Metrics of the service itself

If the service offers metrics in the Prometheus format, usually at `/metrics`, a
ServiceMonitor tells Prometheus to collect them:

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: <service>
  namespace: <namespace>
  labels:
    release: monitoring
spec:
  selector:
    matchLabels:
      app: <service>
  endpoints:
    - port: http
      path: /metrics
      interval: 30s
```

Three details decide whether it works:

- **The label `release: monitoring` is required.** Prometheus ignores every ServiceMonitor
  without it and does not report this. The namespace does not matter.
- **`selector` looks for the labels of the Service,** not of the pods. The Service in the
  [example](deploying-a-backend.md#the-manifest) has `app: <service>` under its own
  `metadata` for this.
- **`port` is the name of the port in the Service,** here `http`, not its number.

After about a minute, ask Prometheus whether it reaches the pods:

```bash
P=/api/v1/namespaces/monitoring/services
P=$P/monitoring-kube-prometheus-prometheus:9090/proxy/api/v1/query
kubectl get --raw "$P?query=up%7Bnamespace%3D%22<namespace>%22%7D"
```

There has to be one result for each pod, with the value `1`. `0` means that Prometheus
found the pod but got no metrics from it. An empty list means that one of the three
details above is wrong.

If the route [removes the
path](adding-the-route.md#the-service-expects-to-be-at-the-root), everyone outside can
read the metrics at `/<path>/metrics`. To avoid this, offer them on a second port that has
no route.

## An alert

An alert is a PrometheusRule with the same label. This one fires when no pod of the
service has answered for five minutes:

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: <service>-alerts
  namespace: <namespace>
  labels:
    release: monitoring
spec:
  groups:
    - name: <service>
      rules:
        - alert: ServiceDown
          expr: absent(up{namespace="<namespace>", service="<service>"} == 1)
          for: 5m
          labels:
            severity: critical
          annotations:
            summary: No pod of <service> answers
```

`absent` is important. When all pods are gone, there is no value left to compare, and a
rule such as `up == 0` stays silent.

Only add alerts that someone has to act on.
[`10-ops/backup/alerts.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/10-ops/backup/alerts.yaml)
is an example from this cluster.

## A dashboard

Build the dashboard in Grafana and export it as JSON. Then store it in a ConfigMap with
the label `grafana_dashboard`. Grafana finds it in every namespace and loads it by itself:

```bash
kubectl create configmap <service>-dashboard -n <namespace> \
  --from-file=<service>.json --dry-run=client -o yaml > dashboard.yaml
kubectl label --local -f dashboard.yaml grafana_dashboard=1 -o yaml \
  > dashboard-labelled.yaml
kubectl apply -f dashboard-labelled.yaml
```

Keep the labelled file in the repository with the other manifests of the service.

## Backup

Whether the data of the service is in the [nightly backup](../architecture/backups.md)
depends on where it is:

| Data | In the backup |
|---|---|
| files on a `cephfs` volume | yes, automatically |
| a database in PostgreSQL | **only after adding it** to the list, see [step 6](../database/connecting-a-service.md#6-add-the-database-to-the-backup) |
| files on a `cephfs-hdd` volume | no. The backup itself is on these disks |
| files on `local-path` or `local-path-retain` | no |
| Secrets | no. Keep them in a safe place outside of the cluster |
| manifests | they are in the Git repository |

The backup copies files while the service is running, from one moment in time. If the
service keeps its own database in files, such a copy can be incomplete. Let it write a
regular export to its volume, and the backup takes that along.

The next morning, check that the data is really there. `subvolumePath` is found as
described under [Finding the files of a volume](storage.md#finding-the-files-of-a-volume):

```bash
ls /mnt/cephfs-hdd/backups/postgres/<date>/
ls /mnt/cephfs-hdd/backups/ssd_tier_backup/<subvolumePath>
```
