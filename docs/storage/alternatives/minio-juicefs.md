# MinIO with JuiceFS

This was the storage of the cluster until it was replaced by CephFS. MinIO stores objects
over S3, spread over the nodes. JuiceFS makes a normal filesystem out of it.

!!! warning "MinIO is no longer maintained as open source"

    The project was archived in April 2026, and its images were removed from Docker Hub.
    The setup below only works with an image that is still stored somewhere.
    [Silo](silo.md) is a maintained copy with the same settings.

## How it works

```text
pod
  -> JuiceFS mount               looks like a normal folder
       -> PostgreSQL             file names, folders, and which blocks belong to a file
       -> MinIO (S3)             the content, in blocks of up to 4 MiB
            -> one disk on each of three nodes, 2+1 pieces
```

MinIO protects against the loss of a node. JuiceFS adds the folders and lets many pods use
them at once. PostgreSQL is needed for every single file access.

## Setup

**1. MinIO,** as one StatefulSet for each node. Each is tied to its node, because its data
is on the disk there:

```yaml
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: minio-node1               # the same for node2 and node3
  namespace: storage
spec:
  serviceName: minio-peers
  replicas: 1
  selector:
    matchLabels: {app: minio, minio-node: node1}
  template:
    metadata:
      labels: {app: minio, minio-node: node1}
    spec:
      nodeSelector:
        kubernetes.io/hostname: <node 1>
      containers:
        - name: minio
          image: <MinIO image>
          args:
            - server
            - http://minio-node{1...3}-0.minio-peers.storage.svc.cluster.local:9000/data
          envFrom:
            - secretRef: {name: minio-credentials}   # MINIO_ROOT_USER, MINIO_ROOT_PASSWORD
          readinessProbe:
            httpGet: {path: /minio/health/ready, port: 9000}
          resources:
            requests: {cpu: 250m, memory: 2Gi}
            limits: {memory: 4Gi}
          volumeMounts:
            - {name: data, mountPath: /data}
      volumes:
        - name: data
          hostPath: {path: <folder on the data disk>, type: Directory}
---
apiVersion: v1
kind: Service
metadata:
  name: minio-peers               # how the three find each other
  namespace: storage
spec:
  clusterIP: None
  selector: {app: minio}
  ports: [{name: api, port: 9000}]
---
apiVersion: v1
kind: Service
metadata:
  name: minio                     # what clients use
  namespace: storage
spec:
  selector: {app: minio}
  ports: [{name: api, port: 9000}]
```

The address with `{1...3}` has to be exactly the same in all three. If one of them
differs, MinIO splits into parts that do not see each other.

**2. A bucket and a user** for JuiceFS, with rights to this bucket only. Do not use the
root user of MinIO.

**3. A database** for the file names, see [Connecting a new
service](../../database/connecting-a-service.md).

**4. The JuiceFS driver,** and a Secret that connects the parts:

```bash
helm repo add juicefs https://juicedata.github.io/charts/
helm upgrade --install juicefs-csi-driver juicefs/juicefs-csi-driver \
  -n juicefs-system --create-namespace
```

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: juicefs-secret
  namespace: storage
stringData:
  name: <name of the filesystem>
  metaurl: postgres://<user>:<password>@<database host>:5432/<database>
  storage: minio
  bucket: http://minio.storage.svc.cluster.local:9000/<bucket>
  access-key: <user>
  secret-key: <password>
```

**5. The StorageClass:**

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata:
  name: juicefs-sc
provisioner: csi.juicefs.com
reclaimPolicy: Retain
parameters:
  csi.storage.k8s.io/provisioner-secret-name: juicefs-secret
  csi.storage.k8s.io/provisioner-secret-namespace: storage
  csi.storage.k8s.io/node-publish-secret-name: juicefs-secret
  csi.storage.k8s.io/node-publish-secret-namespace: storage
```

A claim with this class can then be mounted by pods on all nodes.

## Speed

Measured with `juicefs bench` on three nodes, with NVMe disks and the 10GbE network:

| Threads | Write large | Read large | Write small | Read small |
|---|---|---|---|---|
| 1 | 531 MiB/s | 516 MiB/s | 133 files/s | 2,276 files/s |
| 4 | 660 MiB/s | 637 MiB/s | 450 files/s | 3,743 files/s |
| 8 | 463 MiB/s | 524 MiB/s | 559 files/s | 2,462 files/s |

Large files became slower from four to eight threads. Other settings brought little: a
block size of 16 MiB made writing slower, and so did compression. The comparison with
CephFS is on the [overview](index.md#speed-compared).

## Why it was replaced

**Files became unreadable.** The database listed a file, but its blocks were not in MinIO.
This happened several times. In the worst case, 5,601 files were affected, among them code
of the backend, which then could not start. Nearly all of them could be recovered, from
the caches of the nodes, from copies and from an old MinIO disk. The most likely cause was
work on the MinIO disks while one of them was already missing. In that state, MinIO
removes objects that it cannot put together any more, and JuiceFS does not know about it.

**Damage is found late.** JuiceFS only notices a missing block when the file is read. Its
check, `juicefs fsck`, also reported blocks as missing that belonged to files that had
been replaced in the meantime, so its numbers could not be trusted without reading the
files.

**The mount on a node failed without anyone noticing.** It was a process of its own. Once
it had stopped for 11 days before somebody saw it. Another time it did not come back after
a restart, and the backup, which read through it, copied nothing for 35 days. The [current
backup](../../architecture/backups.md#alternatives-we-tested) has checks against this.

**It depends on three systems.** When PostgreSQL had no free connections, the mount on a
node stopped with it.

**MinIO came to an end** as an open-source project, see above.

## If you build it anyway

- Tie each MinIO pod to its node with `nodeSelector`. A rule that only keeps the pods
  apart is not enough. A pod can then start on a node that does not have its data.
- Never work on a disk while another one is missing. Check that MinIO has repaired
  everything, and read files through JuiceFS afterwards to be sure.
- Back up the database and the objects from the same moment. One without the other is
  worthless.
- Let the backup fail when it copies too few files, and raise an alert when no backup has
  succeeded for a day.
