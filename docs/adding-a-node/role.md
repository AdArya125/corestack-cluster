# Choosing the role

Decide what the new machine will do before preparing it. The right choice depends on
how many nodes the cluster already has, so this page gives the rule for going from
any number of nodes to the next one.

The cluster currently has three nodes. All three are control-plane nodes, run a Ceph
MON and store data for Ceph.

## The roles

A node can have several of these at once.

| Role | What it adds to the node | Changing it later |
|---|---|---|
| Kubernetes worker | runs pods | the node has to [leave and join again](#changing-the-role-later) |
| Kubernetes control plane | also runs an API server, an etcd member, a scheduler and a controller manager, about 1 GiB of memory in all | the node has to [leave and join again](#changing-the-role-later) |
| Ceph storage host | an OSD for each of its data disks | disks can be added at any time |
| Ceph MON | one more copy of the Ceph cluster map | can be moved or added at any time |

Control-plane nodes run normal workloads too, because their taint is removed. A
worker runs the same pods, only without the control-plane components.

## The rule

Count the nodes the cluster will have **after** the new one is added:

| New total | Kubernetes role of the new node | Ceph MON on it |
|---|---|---|
| even (2, 4, 6, ...) | worker | no |
| 3 or 5 | control plane, and promote one existing worker as well | yes, and add one to another node that has none |
| odd, 7 or more | worker | no |

In every case, the node should also be a Ceph storage host if it has disks for it.

This keeps the number of control-plane nodes and MONs odd, and no higher than five:

| Nodes | Control-plane nodes | Ceph MONs | Nodes that can be down |
|---|---|---|---|
| 1 or 2 | 1 | 1 | 0 |
| 3 or 4 | 3 | 3 | 1 |
| 5 or more | 5 | 5 | 2 |

The last column is for etcd and the MONs only. Stored data has
[its own limit](#storage-hosts).

Going from three to five control-plane nodes is optional. A cluster with five or more
nodes also works with three, and can then have one of them down.

## Why the number has to be odd

etcd and the Ceph MONs each keep several copies of their data, called members. They
only work while more than half of the members can reach each other. This is called
quorum. With *m* members, quorum is *m* / 2 rounded down, plus 1.

| Members | Needed for quorum | Can be lost |
|---|---|---|
| 1 | 1 | 0 |
| 2 | 2 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |
| 6 | 4 | 2 |

Going from an odd number to the next even number does not allow any more failures. It
only adds one more machine that can fail. That is why members are added two at a time.
Add both in the same session, because in between the number is even.

More than five is rarely useful. Every change has to be confirmed by more than half of
the members, so each extra member makes writes slower.

Losing quorum is serious in both cases:

- **etcd:** the Kubernetes API stops working. Pods that are already running keep
  running, but nothing can be started, moved or changed.
- **MONs:** Ceph stops responding, and reads and writes on CephFS hang.

## Storage hosts

Storage follows a different rule, and every extra host helps.

File data is erasure-coded *k*+*m*: each object is stored as *k* data pieces and *m*
parity pieces, each on a different host. This cluster uses 2+1. What matters is how
the number of storage hosts compares with *k* + *m*:

| Storage hosts | What it means | With 2+1 |
|---|---|---|
| fewer than *k* + *m* | not every piece has a host of its own, so data is not fully protected | 1 or 2 hosts |
| exactly *k* + *m* | *m* hosts can be lost without losing data, but the missing pieces cannot be rebuilt until a host is back or replaced | 3 hosts |
| more than *k* + *m* | *m* hosts can be lost without losing data, and Ceph then rebuilds the missing pieces on the hosts that are left | 4 or more hosts |

Rebuilding starts about ten minutes after a host goes down, and needs enough free
space on the remaining hosts. Once it is finished, the data is protected against
another failure.

Two things do not change by adding hosts:

- **How many hosts can be lost at once.** That is always *m*, so with 2+1 it is one,
  even in a cluster where etcd and the MONs can lose two.
- **The layout of existing pools.** A pool's *k*+*m* is fixed when the pool is created.
  A wider layout, such as 4+2 on six or more hosts, needs a new pool.

The rule applies to each storage tier on its own, and a host only counts for a tier if
it has the right disks. The `cephfs` tier needs an NVMe disk. The `cephfs-hdd` tier
needs a hard disk for its file data and an NVMe disk for its metadata.

## Checking what is there now

Before choosing, check how many members there are and that all of them are healthy. Do
not add a node while one is down.

On a node where `kubectl` works:

```bash
kubectl get nodes                                    # ROLES shows control-plane
kubectl get pods -n kube-system -l component=etcd    # one pod per etcd member
```

On the Ceph admin host:

```bash
ceph mon stat         # number of MONs, and which are in quorum
ceph osd tree         # storage hosts and their OSDs
```

## Changing the role later

`kubeadm` cannot turn a worker into a control-plane node in place. The node has to
leave the cluster and join again:

1. Check that nothing on the node exists only there, such as a pod with a
   node-local volume and no other replica.
2. Drain the node, so its pods move elsewhere.
3. Run `kubeadm reset` on it.
4. Join it again with `--control-plane`.

The commands are under
[Joining Kubernetes](joining-kubernetes.md#turning-a-worker-into-a-control-plane-node).

A MON needs none of this. The MONs are placed by a list of host names in the Ceph
service specification, and changing the list moves them. A new host therefore gets
no MON unless it is added to that list.
