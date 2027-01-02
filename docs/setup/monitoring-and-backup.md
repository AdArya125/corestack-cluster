# Monitoring and backup

Both come last, because they look after everything else. But do not put them off: a
cluster without them seems to work until something goes wrong.

The helper `pw` comes from the page [Database](database.md#2-create-the-passwords).

## 1. Monitoring

Create the login for Grafana, and give it the password of its database:

```bash
kubectl create secret generic grafana-admin-credentials -n monitoring \
  --from-literal=admin-user=admin \
  --from-literal=admin-password="$(openssl rand -hex 16)"

kubectl create secret generic grafana-db-credentials -n monitoring \
  --from-literal=GF_DATABASE_PASSWORD="$(pw grafana)"
```

Install the collection of Prometheus, Grafana and Alertmanager:

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --version 90.1.1 -n monitoring -f 09-monitoring/values.yaml
```

The name `monitoring` at the beginning must not be changed. The route of Grafana and the
labels of the alerts refer to it.

Add Ceph. The [MGR settings](../storage/building.md#dashboard-and-metrics) have to be done
for this:

```bash
kubectl apply -f 09-monitoring/ceph-scrape.yaml -f 02-ceph/dashboard.yaml
```

**Check.** All pods have to be ready, with one Prometheus on each of three nodes:

```bash
kubectl get pods -n monitoring -o wide
```

Then open `http://<PUBLIC_HOST>/grafana/`. This shows the password of `admin`:

```bash
kubectl get secret grafana-admin-credentials -n monitoring \
  -o jsonpath='{.data.admin-password}' | base64 -d; echo
```

The Ceph dashboard is at `http://<PUBLIC_HOST>/ceph-dashboard/`.

To see whether Prometheus reaches everything, open its page through a tunnel, and look at
**Status > Target health**:

```bash
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090
```

kubeadm lets some parts of Kubernetes publish their metrics only on the node itself. They
are shown as down there, although they work.

## 2. Backup

The nightly job copies the fast tier and all databases onto the hard disks.
[Backups](../architecture/backups.md) explains it.

It logs in to the database with the role `backup`. Its Secret is needed in the namespace
`corestack` too:

```bash
kubectl create secret generic pg-backup-credentials -n corestack \
  --from-literal=username=backup --from-literal=password="$(pw backup)"

kubectl apply -f 10-ops/backup/cronjob.yaml -f 10-ops/backup/alerts.yaml
kubectl get pvc -n corestack          # all Bound
```

The key `client.csi` must have the right for snapshots, which is the `s` in its [access
rights](../storage/connecting.md#access-keys).

**Do not wait for the night.** Start a first run by hand:

```bash
kubectl create job -n corestack --from=cronjob/stacd-backup stacd-backup-first
kubectl get jobs -n corestack -w                      # Ctrl+C when COMPLETIONS is 1/1
tail -3 /mnt/cephfs-hdd/backups/logs/success.log      # one line with "backup OK"
```

The job has checks that stop it when something looks wrong. On a new cluster, two of them
can react although nothing is broken:

- It expects at least 1000 files. Until the code and the first data are there, set
  `MIN_FILES` in the script lower.
- It expects the folders of the backend, Airflow and GeoServer, see
  [Storage](storage.md#3-mount-them-on-the-nodes).

If it fails, the reason is in `/mnt/cephfs-hdd/backups/logs/backup-<date>.log`.

**A backup is only proven by a restore.** Do steps 1 to 4 of [Restoring a
database](../database/restoring.md) once with one of the databases. They do not change
anything that is in use.

## 3. Alerts

Prometheus raises alerts, but they are only shown in Prometheus and Alertmanager until a
receiver is set. Add one, for example for e-mail, under `alertmanager.config` in
`09-monitoring/values.yaml`. The [documentation of
Alertmanager](https://prometheus.io/docs/alerting/latest/configuration/) describes the
possible receivers. Then run the `helm upgrade` command from above again.
