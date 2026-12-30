# Rook-Ceph with S3

[Rook](https://rook.io) runs Ceph inside Kubernetes. Pods take the place of the containers
that `cephadm` starts on the machines, and Ceph is described in manifests. It was used
here to test two things: Ceph's S3 gateway (RGW) as a replacement for MinIO, and CephFS.
No real data was ever on it.

Someone who wants Ceph with S3 inside Kubernetes can follow this page. What the parts of
Ceph do is explained on the [main page](../index.md#the-parts-of-ceph).

## Before starting

- **Three nodes with a real, empty disk or partition each.** Rook refuses files that are
  made to look like a disk (loop devices), also through LVM or the device mapper.
- **The disk has to be completely clean.** Ceph keeps copies of its label at several
  places. This shows them:

    ```bash
    ceph-bluestore-tool show-label --dev <disk>
    ```

    Each of the places it lists has to be overwritten with zeros, for example with `dd`.
    Clearing only the start of the disk is not enough.

- **The pod network has to use the fast network card.** Rook puts Ceph on the pod network.
  In this cluster Calico sends it [over
  10GbE](../../architecture/nodes-and-networks.md#pod-networking).

## 1. The operator

```bash
R=https://raw.githubusercontent.com/rook/rook/v1.21.2/deploy/examples
kubectl create -f $R/crds.yaml -f $R/common.yaml -f $R/csi-operator.yaml
kubectl create -f $R/operator.yaml
kubectl -n rook-ceph rollout status deploy/rook-ceph-operator
```

## 2. The Ceph cluster

```yaml
apiVersion: ceph.rook.io/v1
kind: CephCluster
metadata:
  name: rook-ceph
  namespace: rook-ceph
spec:
  cephVersion:
    image: quay.io/ceph/ceph:v20.2.4
  dataDirHostPath: /var/lib/rook
  network:
    hostNetwork: false
  mon:
    count: 3
    allowMultiplePerNode: false
  mgr:
    count: 2
    allowMultiplePerNode: false
  storage:
    useAllNodes: false
    useAllDevices: false
    nodes:
      - name: <node 1>
        devices: [{name: /dev/disk/by-id/<disk>}]
      - name: <node 2>
        devices: [{name: /dev/disk/by-id/<disk>}]
      - name: <node 3>
        devices: [{name: /dev/disk/by-id/<disk>}]
  security:
    cephx:
      csi:
        keyType: aes
        keyRotationPolicy: KeyGeneration
        keyGeneration: 2
```

- **`hostNetwork: false`** is important on nodes with two networks. With `true`, Ceph uses
  the address that the node has in Kubernetes, here the slow 1GbE network. Writing was
  then limited to 73 MiB/s.
- **`useAllDevices: false`** keeps Rook away from disks that are not named.
- **`keyType: aes`** is needed for mounting CephFS with kernel 6.8, for the [same
  reason](../building.md#3-allow-keys-that-the-kernel-can-use) as with `cephadm`.

```bash
kubectl apply -f cluster.yaml
kubectl -n rook-ceph get cephcluster        # wait for HEALTH_OK or HEALTH_WARN
```

A warning about insecure keys is expected because of `keyType`.

**The `ceph` command** needs a pod of its own:

```bash
kubectl apply -f $R/toolbox.yaml
kubectl -n rook-ceph exec deploy/rook-ceph-tools -- ceph -s
```

## 3. The S3 gateway

```yaml
apiVersion: ceph.rook.io/v1
kind: CephObjectStore
metadata:
  name: <store>
  namespace: rook-ceph
spec:
  metadataPool:
    failureDomain: host
    replicated: {size: 3}
  dataPool:
    failureDomain: host
    erasureCoded: {dataChunks: 2, codingChunks: 1}
    parameters: {bulk: "true"}
  preservePoolsOnDelete: true
  gateway:
    port: 8080
    instances: 3
---
apiVersion: ceph.rook.io/v1
kind: CephObjectStoreUser
metadata:
  name: <user>
  namespace: rook-ceph
spec:
  store: <store>
  displayName: <user>
```

Inside the cluster, S3 is then at
`http://rook-ceph-rgw-<store>.rook-ceph.svc.cluster.local:8080`. Rook writes the access
key into the Secret `rook-ceph-object-user-<store>-<user>`.

Port 8080 avoids a conflict with the ingress controller, which has port 80 on every node.
This matters if Ceph runs with `hostNetwork`.

## 4. JuiceFS on top

JuiceFS works as with [MinIO](minio-juicefs.md#setup). Only the Secret is different:
`storage: s3`, the address of the gateway with the bucket in `bucket`, and the environment
variable `AWS_REGION` set to the name of the store.

## CephFS with Rook

```yaml
apiVersion: ceph.rook.io/v1
kind: CephFilesystem
metadata:
  name: <filesystem>
  namespace: rook-ceph
spec:
  metadataPool:
    failureDomain: host
    replicated: {size: 3}
  dataPools:
    - name: default
      failureDomain: host
      replicated: {size: 3}
    - name: ec
      failureDomain: host
      erasureCoded: {dataChunks: 2, codingChunks: 1}
      parameters: {bulk: "true"}
  preserveFilesystemOnDelete: true
  metadataServer:
    activeCount: 1
    activeStandby: true
    placement:
      podAntiAffinity:
        requiredDuringSchedulingIgnoredDuringExecution:
          - topologyKey: kubernetes.io/hostname
            labelSelector:
              matchLabels:
                app: rook-ceph-mds
                rook_file_system: <filesystem>
```

Without the `placement` part, both MDSs were started on the same node. If this node fails,
the filesystem stops until Kubernetes starts them elsewhere, which takes about five
minutes.

A StorageClass with `pool: <filesystem>-ec` then sends the content to the pool with
erasure coding.

## Speed

JuiceFS on the S3 gateway, with `juicefs bench`, next to the values for
[MinIO](minio-juicefs.md#speed):

| Test | Threads | MinIO | Ceph S3 |
|---|---|---|---|
| Write large | 1 | 531 MiB/s | 453 MiB/s |
| | 4 | 660 MiB/s | 629 MiB/s |
| | 8 | 463 MiB/s | 699 MiB/s |
| Read large | 1 | 516 MiB/s | 481 MiB/s |
| | 4 | 637 MiB/s | 732 MiB/s |
| | 8 | 524 MiB/s | 840 MiB/s |
| Write small | 1 | 133 files/s | 138 files/s |
| | 4 | 450 files/s | 242 files/s |
| | 8 | 559 files/s | 629 files/s |
| Read small | 1 | 2,276 files/s | 1,896 files/s |
| | 4 | 3,743 files/s | 4,517 files/s |
| | 8 | 2,462 files/s | 6,559 files/s |

So Ceph can replace MinIO without a loss of speed. But CephFS, without JuiceFS and S3 in
between, wrote large files 50 to 70% faster on the same disks.

## Problems we had

| Problem | Cause and solution |
|---|---|
| no OSD is created | the disk is not clean, or it is a loop device |
| an OSD restarts with `Permission denied` after a problem with the MONs | the owner of the disk device was reset. Delete the pod of the OSD, so that Rook sets it again |
| the gateway does not start: `Address already in use` | port 80 belongs to the ingress controller. Use 8080 |
| uploads with MinIO's client `mc` fail with 403 | this version of Ceph refuses a header that `mc` does not sign. JuiceFS and the AWS programs work |
| mounting CephFS fails with `error 524` | the kernel cannot use AES-256 keys. Set `keyType: aes` |
| pools are slow at first | they start with too few parts. `bulk` helps, or set the number by hand: `ceph osd pool set <pool> pg_num 128` |
| old OSD numbers stay in the list after failed attempts | `ceph osd purge <number> --yes-i-really-mean-it` |
| deleting Rook hangs | buckets still exist, or finalizers are left. Delete the buckets first |

## Why cephadm and not Rook

Both run the same Ceph. The difference is what it depends on:

| Question | Rook | cephadm |
|---|---|---|
| If Kubernetes has a problem | the storage can be affected too | the storage goes on |
| Network | the pod network | the storage network directly |
| Mounting on the nodes | difficult, the MONs have addresses of pods | simple |
| Settings | manifests, like everything else | commands and specifications on the admin host |

Here the nodes themselves need the files too, and the storage should not depend on
Kubernetes. If everything that uses the storage runs in Kubernetes, Rook is a good choice.
