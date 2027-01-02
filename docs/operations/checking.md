# Checking the cluster

## The short check

These commands only read. Run them on a node with `kubectl`, and the `ceph` command on the
[Ceph admin host](../storage/building.md#4-add-the-other-machines):

```bash
kubectl get nodes                                         # all Ready
kubectl get pods -A | grep -vE 'Running|Completed'        # only the header
kubectl get cluster -n storage                            # READY equals INSTANCES
ceph -s                                                   # HEALTH_OK, all PGs active+clean
tail -1 /mnt/cephfs-hdd/backups/logs/success.log          # a line from last night
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' \
  http://192.168.100.1/airflow/health                     # 200
```

If all six are as described, the cluster is well.

Two things that this check does not show:

- **A pod that is `Running` but not ready** has `0/1` in the column `READY`. This lists
  all of them:

    ```bash
    kubectl get pods -A --no-headers \
      | awk '$4=="Running" {split($3,a,"/"); if (a[1]!=a[2]) print}'
    ```

- **A pod that restarts again and again.** A high number under `RESTARTS` is only a
  problem if the last restart was a short time ago. The time is shown in brackets.

## Alerts

Prometheus checks more than 150 alert rules all the time. This lists the alerts that are
raised now:

```bash
P=/api/v1/namespaces/monitoring/services
P=$P/monitoring-kube-prometheus-prometheus:9090/proxy/api/v1
kubectl get --raw $P/alerts | python3 -c 'import json, sys
for a in json.load(sys.stdin)["data"]["alerts"]:
    l = a["labels"]
    print(l["severity"], l["alertname"], l.get("namespace", ""), l.get("pod", ""))' | sort -u
```

**Some alerts are always there** and do not mean that something is broken:

| Alert | Why it is there |
|---|---|
| `Watchdog` | always raised on purpose. If it is missing, the alerting itself does not work |
| `InfoInhibitor` | only holds back less important alerts |
| `TargetDown`, `KubeSchedulerInstanceUnreachable`, `KubeControllerManagerInstanceUnreachable`, `KubeProxyInstanceUnreachable`, `etcdMembersDown`, `etcdInsufficientMembers`, all for the parts of Kubernetes itself | kubeadm lets these parts publish their metrics only inside their own node. Prometheus cannot reach them, and concludes that they are down |

To see whether the parts of the last row really work, ask Kubernetes. Each of them has to
be `Running` and `1/1` on every control-plane node:

```bash
kubectl get pods -n kube-system -l tier=control-plane -o wide
kubectl get pods -n kube-system -l k8s-app=kube-proxy -o wide
```

Every other alert deserves a look. The most important ones:

| Alert | Look at |
|---|---|
| `KubeNodeNotReady`, `KubeNodeUnreachable` | [A node is not ready](troubleshooting.md#a-node-is-not-ready) |
| `StacdBackupStale`, `StacdBackupJobFailed` | [When the backup fails](backup-and-restore.md#when-the-backup-fails) |
| `NodeClockNotSynchronising`, `NodeClockSkewDetected` | [The clocks differ](troubleshooting.md#the-clocks-differ) |
| `NodeFilesystemAlmostOutOfSpace` | [Disk space](disk-space.md) |
| `KubePodCrashLooping`, `KubePodNotReady` | [The pod does not run](../integration/checklist.md#the-pod-does-not-run) |
| `KubeletClientCertificateExpiration`, `KubeClientCertificateExpiration` | [Certificates](passwords-and-certificates.md#certificates-of-kubernetes) |

## Messages that can be ignored

| Message | Why |
|---|---|
| `DNSConfigForming ... Nameserver limits were exceeded` in the events | the node knows more than three DNS servers, and a pod can only use three. The first three are used |
| `AUTH_INSECURE_...` in `ceph health detail`, marked as `MUTED` | the kernel needs the [older kind of key](../storage/building.md#3-allow-keys-that-the-kernel-can-use) |
| `fwupd-refresh.service` under `systemctl --failed` | Ubuntu could not look for new firmware. Nothing depends on it |

## Dashboards

In Grafana, at `/grafana`, these show most at a glance:

| Dashboard | Shows |
|---|---|
| Kubernetes / Compute Resources / Cluster | CPU and memory of all namespaces |
| Node Exporter / Nodes | CPU, memory, disks and network of one node |
| Pod Registry | what each node has, what is reserved, and what is used |

Ceph has its own dashboard at `/ceph-dashboard/`.
