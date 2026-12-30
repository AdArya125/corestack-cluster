# Distributed storage

Files that have to be reachable from every node are on CephFS, a filesystem that spreads
its data over the disks of all storage nodes. A pod sees the same files on every node, and
one node can be lost without losing data.

Ceph runs outside Kubernetes. Its tool `cephadm` manages it as containers on the machines
themselves. So the storage does not depend on Kubernetes, and the nodes can mount it too.

| Page | What it covers |
|---|---|
| [Building the Ceph cluster](building.md) | from bare machines to a cluster with disks |
| [Filesystems and tiers](filesystems.md) | creating a filesystem, adding a tier for another kind of disk, quotas, snapshots |
| [Connecting Kubernetes and the nodes](connecting.md) | access keys, the CephFS driver, StorageClasses, mounts on the nodes |
| [Checks and maintenance](maintenance.md) | health, free space, replacing a disk, updating Ceph, common problems |
| [Performance and failure tests](performance.md) | measured speed, and what happens when a part fails |
| [Alternatives we tested](alternatives/index.md) | MinIO with JuiceFS, Silo, Rook-Ceph |

To give a new service storage, see [Choosing storage](../integration/storage.md). To add
the disks of a new machine, see [Adding the node to
Ceph](../adding-a-node/adding-to-ceph.md).

## The parts of Ceph

| Part | What it does | How many |
|---|---|---|
| MON (monitor) | keeps the map of the cluster: which parts exist and which are up | an odd number, so that more than half are left when one fails |
| MGR (manager) | runs `cephadm`, the dashboard and the metrics | one active, one or more waiting |
| OSD | stores data on one disk | one for each data disk |
| MDS (metadata server) | knows the folders, file names and permissions of a filesystem | one active and one waiting for each filesystem |

For S3 there is one more part, the RGW. It is not used here.

The cluster currently has three nodes. Each runs a MON and two OSDs, one on an NVMe disk
and one on a hard disk. There are two MGRs, and two MDSs for each of the two filesystems.

## How a file is stored

1. The program asks the MDS for the file. The MDS checks the permissions and tells where
   the content is.
2. The content is cut into objects of 4 MiB.
3. Each object is split into two data pieces, and a third piece is calculated from them
   (**erasure coding 2+1**). Each piece goes to a different node.
4. The program reads and writes the content directly from and to the OSDs, not through the
   MDS.

Any two of the three pieces are enough to get the object back. So one node can fail, and
the data takes 1.5 times its size on the disks. Keeping three full copies would take 3
times its size.

File names and folders are small but are needed all the time. They are stored as three
full copies on NVMe disks, for both filesystems.

Which OSDs get an object is not looked up in a table. Every client calculates it with a
rule, called a CRUSH rule. The rules here say two things: use only disks of one kind, and
put every piece on a different node.

## Two tiers

| Property | `cephfs` | `cephfs-hdd` |
|---|---|---|
| Disks for the content | NVMe, device class `nvme-tier1` | hard disks, device class `hdd` |
| Names and folders | NVMe | NVMe |
| Usable now | about 4 TB | about 40 TB |
| Good for | everything the services work with | backups, and large files that are read from start to end |
| Mounted on the nodes at | `/mnt/cephfs` | `/mnt/cephfs-hdd` |

They are two separate filesystems, not two folders of one. Each has its own MDS. Heavy use
of the slow tier does not hold up the fast one, and deleting something in `/mnt/cephfs` by
mistake cannot reach the backups.

**The usable size** is two thirds of the disks in the tier. With exactly three storage
nodes, each stores one piece of every object, so the smallest disk sets the limit for all:
the usable size is twice the smallest disk. More nodes increase the size and allow Ceph to
repair itself after a node is lost, see [Storage
hosts](../adding-a-node/role.md#storage-hosts).

## What is on it

| Folder or volume | Contents |
|---|---|
| `/mnt/cephfs/corestack/stacd` | code of the backend, pipelines, catalog, logs and datasets, mounted as `stacd-data` |
| `/mnt/cephfs/corestack/geoserver` | data directory of GeoServer, mounted as `geoserver-data` |
| `/mnt/cephfs/volumes` | volumes that Kubernetes created, such as the one of the [registry](../architecture/registry.md) |
| `/mnt/cephfs-hdd/backups` | the [nightly backup](../architecture/backups.md) |

PostgreSQL and Prometheus are not on CephFS. They keep several copies themselves and use
the local disk of their node.

## The network

All Ceph traffic uses the 10GbE storage network, `192.168.100.0/24`: the connection of the
clients, the pieces between the nodes, and repairs. The MONs have their addresses there
too. So a machine that is only on the node network cannot mount CephFS. The settings that
this network needs are under [Nodes and
networks](../architecture/nodes-and-networks.md#two-networks).
