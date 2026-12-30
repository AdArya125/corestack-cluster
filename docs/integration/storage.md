# Choosing storage

A container starts with empty storage every time. Everything that has to be kept goes into
the database or onto a volume. This page helps to choose.

## Which one

| What is stored | Use |
|---|---|
| records: users, jobs, settings | [PostgreSQL](../database/connecting-a-service.md) |
| files that pods on several nodes use | StorageClass `cephfs` |
| very large files that are not read often | StorageClass `cephfs-hdd` |
| files that a program copies between its own instances | StorageClass `local-path-retain` |
| temporary files | `emptyDir`, no volume claim |
| files of the backend and Airflow | the [existing volume](#using-the-existing-files) |

When in doubt, use `cephfs`. The pod can then start on any node, and the files are backed
up.

## The StorageClasses

| StorageClass | Where the data is | Pod can change nodes | After deleting the claim | In the nightly backup |
|---|---|---|---|---|
| `cephfs` | on the NVMe disks of all storage nodes | yes | kept | yes |
| `cephfs-hdd` | on the hard disks of all storage nodes | yes | kept | no |
| `local-path` | on one node | no | **deleted** | no |
| `local-path-retain` | on one node | no | kept | no |

!!! warning "Always set `storageClassName`"

    Without it, a claim gets the default class, `local-path`. The pod is then tied to one
    node, and the data is deleted together with the claim.

A `local-path` volume is lost when its disk or node is lost. It is only right for programs
that keep several copies themselves, such as PostgreSQL, or for data that can be made
again.

**SQLite and other single-file databases** are made for one process on one machine. They
do not belong on a volume that several pods share. Use PostgreSQL.

## Creating a volume

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: <service>-data
  namespace: <namespace>
spec:
  storageClassName: cephfs
  accessModes: [ReadWriteMany]
  resources:
    requests:
      storage: 20Gi
```

`ReadWriteMany` lets pods on different nodes use the volume at the same time. It works
with `cephfs` and `cephfs-hdd`. For the two local classes, use `ReadWriteOnce`.

```bash
kubectl apply -f pvc.yaml
kubectl get pvc -n <namespace>
```

A CephFS claim becomes `Bound` within seconds. A local one stays `Pending` until the first
pod uses it, because only then is the node known.

In the Deployment, mount it where the program expects its files:

```yaml
    spec:
      securityContext:
        fsGroup: 10001
        fsGroupChangePolicy: OnRootMismatch
      containers:
        - name: <service>
          env:
            - name: DATA_DIR
              value: /data
          volumeMounts:
            - name: data
              mountPath: /data
      volumes:
        - name: data
          persistentVolumeClaim:
            claimName: <service>-data
```

**`fsGroup` gives a program that does not run as root write access.** A new volume belongs
to `root`, and nobody else can write to it. With `fsGroup`, Kubernetes gives the files to
that group when the volume is mounted. `OnRootMismatch` skips this when the top folder is
already right, which saves time with many files.

## The size

On CephFS the size is a real limit, set as a quota on the folder. When it is reached,
writing fails. It is not reserved in advance, so an unused part costs nothing.

It can be raised at any time, while the service runs. Change the number in the manifest
and apply it again. It cannot be made smaller.

The local classes do not check the size at all. A volume there can fill the system disk of
the node, and it cannot be enlarged through Kubernetes.

Before creating a large volume, look at what is free, on the [Ceph admin
host](../storage/building.md#4-add-the-other-machines):

```bash
ceph df
```

For `cephfs`, the row `cephfs.cephfs.data-ec` counts, column `MAX AVAIL`. The size that
`df` shows for the mounted folder includes redundant data and is not what can be stored.

## Using the existing files

Code, pipelines and results of the backend and Airflow are on one volume with the claim
`stacd-data` in the namespace `corestack`. A service in that namespace can mount it. Mount
only the folder it needs, and read-only if it does not write:

```yaml
    spec:
      containers:
        - name: <service>
          volumeMounts:
            - name: shared
              mountPath: /input
              subPath: <folder>
              readOnly: true
      volumes:
        - name: shared
          persistentVolumeClaim:
            claimName: stacd-data
```

The folder must exist. Kubernetes creates a missing `subPath` as an empty folder instead
of reporting an error, so a typing mistake shows up as missing files.

## A folder with a fixed name

A volume from a StorageClass is in a folder with a generated name. If people also have to
reach the files on the nodes, below `/mnt/cephfs`, a folder with a readable name is
better. That needs a PersistentVolume written by hand.
[`02-ceph/volumes.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/volumes.yaml)
has two examples. To add one:

1. Create the folder on a node, for example `/mnt/cephfs/corestack/<service>`.
2. Copy one of the two pairs in the file. Change both names, `volumeHandle`, `claimRef`
   and `rootPath`. `rootPath` is the path without `/mnt/cephfs`.
3. Apply it. The claim must become `Bound`.

`volumeHandle` has to be different for every volume in the cluster. The size in such a
volume is only a label. No quota is set.

## Finding the files of a volume

To see where the files of a claim are, for example to restore something from the backup:

```bash
PV=$(kubectl get pvc <service>-data -n <namespace> -o jsonpath='{.spec.volumeName}')
kubectl get pv "$PV" -o jsonpath='{.spec.csi.volumeAttributes.subvolumePath}{"\n"}'
```

For `cephfs`, this path is below `/mnt/cephfs` on the nodes. In the
[backup](../architecture/backups.md#what-is-kept) it is below `ssd_tier_backup/` and below
each of its snapshots.
