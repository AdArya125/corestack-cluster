# Connecting Kubernetes and the nodes

Two kinds of clients use CephFS: the pods, through the CephFS driver of Kubernetes, and
the nodes, which mount it for administrators. Each has its own key.

## Access keys

| Key | Used by | Kept in |
|---|---|---|
| `client.csi` | the CephFS driver, for all volumes of all pods | a Secret in the namespace `ceph-csi-cephfs` |
| `client.host` | the mounts on the nodes | `/etc/ceph/ceph.client.host.keyring`, readable by root only |

A key says which filesystems its owner may use, and what it may do there. Create them on
the admin host. `--key_type aes` is needed for the [kernel
client](building.md#3-allow-keys-that-the-kernel-can-use):

```bash
sudo ceph auth get-or-create client.csi --key_type aes \
  mgr "allow rw" \
  mon "allow r fsname=cephfs" \
  mds "allow rws fsname=cephfs" \
  osd "allow rw tag cephfs metadata=cephfs, allow rw tag cephfs data=cephfs" \
  > /dev/null

sudo ceph fs authorize cephfs client.host / rwps --key_type aes > /dev/null
```

`r` and `w` are for reading and writing, `s` for snapshots, and `p` for setting pools and
quotas.

!!! warning "These commands print the key"

    `ceph auth get-or-create`, `ceph auth caps` and `ceph fs authorize` show it on the
    screen. `> /dev/null` prevents this. If a key was shown or copied somewhere, replace
    it.

**For another filesystem,** the rights have to be extended. `ceph auth caps` does not add
to the existing rights. It replaces them, so the complete list has to be given, with the
old filesystems and the new one:

```bash
sudo ceph auth caps client.csi \
  mgr "allow rw" \
  mon "allow r fsname=cephfs, allow r fsname=cephfs-hdd" \
  mds "allow rws fsname=cephfs, allow rws fsname=cephfs-hdd" \
  osd "allow rw tag cephfs metadata=cephfs, allow rw tag cephfs data=cephfs, allow rw tag cephfs metadata=cephfs-hdd, allow rw tag cephfs data=cephfs-hdd" \
  > /dev/null
```

If a filesystem is forgotten here, everything that uses it loses access at once.

## The CephFS driver

The driver, `ceph-csi`, creates volumes and mounts them for the pods. It is installed with
Helm, and its settings are in
[`02-ceph/csi-values.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/csi-values.yaml):
the id of the Ceph cluster and the addresses of the MONs.

On a host that has both `kubectl` and the Ceph admin key:

```bash
helm repo add ceph-csi https://ceph.github.io/csi-charts
kubectl create namespace ceph-csi-cephfs

kubectl -n ceph-csi-cephfs create secret generic csi-cephfs-secret \
  --from-literal=userID=csi  --from-literal=userKey="$(ceph auth get-key client.csi)" \
  --from-literal=adminID=csi --from-literal=adminKey="$(ceph auth get-key client.csi)"

helm upgrade --install ceph-csi-cephfs ceph-csi/ceph-csi-cephfs --version 3.18.2 \
  -n ceph-csi-cephfs -f csi-values.yaml
```

The key goes directly from Ceph into the Secret and is never in a file. Check that one
`nodeplugin` pod runs on every node, and two `provisioner` pods in total:

```bash
kubectl get pods -n ceph-csi-cephfs -o wide
```

The `nodeplugin` mounts the volumes on its node, and the `provisioner` creates and
enlarges them. Volumes that are already mounted go on working when these pods restart.

## StorageClasses

There is one StorageClass for each filesystem. `cephfs` is created by the Helm chart. The
others are in
[`02-ceph/storageclasses.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/storageclasses.yaml).
For a new filesystem, copy the entry there and change three values: `name`, `fsName` and
`pool`.

Both have `reclaimPolicy: Retain`: deleting a claim does not delete the files. How to
remove them for good is under [Removing a
service](../integration/updating-and-removing.md#removing-a-service).

After a filesystem was added, restart the driver once. It remembers the list of
filesystems and otherwise reports `fscID ... not found`:

```bash
kubectl -n ceph-csi-cephfs rollout restart \
  deployment/ceph-csi-cephfs-provisioner daemonset/ceph-csi-cephfs-nodeplugin
```

**Test it** with a claim and pods on different nodes that read each other's files, before
anything important is put there.

??? example "manifests/02-ceph/storageclasses.yaml"

    ```yaml
    --8<-- "manifests/02-ceph/storageclasses.yaml"
    ```

## Volumes with a fixed folder

The data of the backend, Airflow and GeoServer is not in a volume with a generated name,
but in the folders `corestack/stacd` and `corestack/geoserver`. The same files can then be
reached by the pods and by administrators on the nodes, below `/mnt/cephfs`. The volumes
for this are written by hand in
[`02-ceph/volumes.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/volumes.yaml).
How to add one is described under [Choosing
storage](../integration/storage.md#a-folder-with-a-fixed-name).

??? example "manifests/02-ceph/volumes.yaml"

    ```yaml
    --8<-- "manifests/02-ceph/volumes.yaml"
    ```

## Mounting on the nodes

`cephadm` puts the key and the configuration on every host that has a certain label:

```bash
sudo ceph orch client-keyring set client.host label:cephfs-client
sudo ceph orch host label add <host> cephfs-client
```

The mount itself is described under [Mount CephFS on the
node](../adding-a-node/adding-to-ceph.md#6-mount-cephfs-on-the-node). It is made so that a
node also starts when Ceph is down.

On the nodes, normal file permissions apply. CephFS stores user and group **numbers**. A
file that belongs to user 1000 belongs to whoever has that number on the node, and in a
pod to whoever has it there.

## Machines outside the cluster

A client has to reach the MONs and all OSDs on the storage network. A computer on another
network cannot mount CephFS directly. For copying files, `rsync` or `scp` to a node that
has the mount is enough.
