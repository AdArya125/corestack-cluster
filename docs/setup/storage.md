# Storage

Ceph runs on the machines themselves and not in Kubernetes. Its own section describes each
step in detail. This page gives the order for a new cluster, and the values that the
manifests expect.

## 1. Build the Ceph cluster

Follow [Building the Ceph cluster](../storage/building.md) from beginning to end. Use the
node that runs `kubectl` as the first machine, because a later step needs both.

At the end, `ceph -s` shows `HEALTH_OK`, and every data disk is an OSD with its device
class: `nvme-tier1` for NVMe disks and `hdd` for hard disks.

## 2. Create the filesystems

Follow [Creating a tier](../storage/filesystems.md#creating-a-tier) twice:

| Filesystem | `CLASS` | Mounted at |
|---|---|---|
| `cephfs` | `nvme-tier1` | `/mnt/cephfs` |
| `cephfs-hdd` | `hdd` | `/mnt/cephfs-hdd` |

Create the keys of the two clients in between, as described under [Access
keys](../storage/connecting.md#access-keys). The key `client.host` is needed for the
mount, and the mount for the step "Send the content to the right pool".

Without hard disks, leave out `cephfs-hdd`. The nightly backup then needs another place.

## 3. Mount them on the nodes

On every node, as described under [Mount CephFS on the
node](../adding-a-node/adding-to-ceph.md#6-mount-cephfs-on-the-node). Then create the
folders that the manifests expect. This is done once, on any node:

```bash
S=/mnt/cephfs/corestack
sudo mkdir -p $S/geoserver $S/stacd/{corestack_code,airflow_dags,airflow_logs,airflow_db,stacd_catalog_data}
sudo mkdir -p /mnt/cephfs-hdd/backups
```

Limit the size of the backup folder, so that a mistake cannot fill the whole tier. This
sets 10 TiB:

```bash
sudo python3 -c 'import os; os.setxattr(
  "/mnt/cephfs-hdd/backups", "ceph.quota.max_bytes", b"10995116277760")'
```

## 4. Fill in the values

```bash
fill CEPH_FSID "$(sudo ceph fsid)"
fill MON_IP_1 192.168.100.1
fill MON_IP_2 192.168.100.2
fill MON_IP_3 192.168.100.3
```

`<MGR_IP_1>` and `<MGR_IP_2>` are the storage addresses of the hosts that run a MGR. `sudo
ceph orch ps --daemon_type mgr` shows them. Fill them in the same way.

**Compare the names of the pools.** The manifests use the names of the cluster they come
from. They have to match yours, which `sudo ceph fs ls` prints:

| File | Setting | Has to be |
|---|---|---|
| `02-ceph/csi-values.yaml` | `pool` | the erasure-coded pool of `cephfs`: `cephfs.data-ec` if it was created as described above |
| `02-ceph/storageclasses.yaml` | `pool` | the erasure-coded pool of `cephfs-hdd`: `cephfs-hdd.data-ec` |

## 5. Connect Kubernetes

Install [the CephFS driver](../storage/connecting.md#the-cephfs-driver). Then create the
second StorageClass and the volumes with fixed folders:

```bash
kubectl apply -f 02-ceph/storageclasses.yaml -f 02-ceph/volumes.yaml
kubectl get storageclass
kubectl get pvc -n corestack          # stacd-data and geoserver-data are Bound
```

## Check

**Volumes are created and shared.** This creates a volume, and one pod on each of three
nodes writes a file into it:

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: cephfs-test
spec:
  storageClassName: cephfs
  accessModes: [ReadWriteMany]
  resources: {requests: {storage: 1Gi}}
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: cephfs-test
spec:
  replicas: 3
  selector:
    matchLabels: {app: cephfs-test}
  template:
    metadata:
      labels: {app: cephfs-test}
    spec:
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels: {app: cephfs-test}
      containers:
        - name: test
          image: busybox:1.36
          command: ["sh", "-c", "echo hello > /data/$(hostname); sleep 3600"]
          volumeMounts:
            - {name: data, mountPath: /data}
      volumes:
        - name: data
          persistentVolumeClaim: {claimName: cephfs-test}
```

```bash
kubectl apply -f cephfs-test.yaml
kubectl rollout status deployment/cephfs-test
kubectl exec deploy/cephfs-test -- ls /data        # three files, one from each pod
```

Do the same with `storageClassName: cephfs-hdd`. Then clean up. The files stay because of
`Retain`, and are removed as described under [Removing a
service](../integration/updating-and-removing.md#removing-a-service):

```bash
kubectl delete -f cephfs-test.yaml
```

**The data is in the right pool.** `sudo ceph df` shows `STORED` growing in the `data-ec`
pools, and not in the others.

**A node can restart.** Reboot one node now, while nothing important runs. Afterwards
`sudo ceph -s` has to return to `HEALTH_OK`, and `/mnt/cephfs` has to be there again. Do
this with each node, one after the other.
