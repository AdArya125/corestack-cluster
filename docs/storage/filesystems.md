# Filesystems and tiers

A tier is a filesystem with its content on one kind of disk. This page creates one. The
steps are the same for the first tier and for every later one. The commands run on the
Ceph admin host.

## Pools

A pool is a part of Ceph with its own rules: how data is protected, and on which disks it
is. Each filesystem here has three:

| Pool | Contents | Protection | Disks |
|---|---|---|---|
| `<name>.meta` | file names, folders, permissions | 3 copies | NVMe, in every tier |
| `<name>.data` | one tiny entry for each file, used to find it again | 3 copies | NVMe, in every tier |
| `<name>.data-ec` | the content of the files | erasure coding 2+1 | the disks of the tier |

CephFS needs the second pool as its default pool. Names and folders cannot be stored with
erasure coding, and the tiny entries should not be, because each change to them would be
slow.

In the filesystem `cephfs`, the pools are called `cephfs.cephfs.meta`,
`cephfs.cephfs.data` and `cephfs.cephfs.data-ec`. Ceph chose the double name itself.

## Creating a tier

The disks have to be there as OSDs with their [device class](building.md#7-add-the-disks),
on at least three hosts. Set the names once:

```bash
FS=<name of the filesystem>
CLASS=<device class for the content>
```

**1. The pool for the content:**

```bash
ceph osd erasure-code-profile set ec-2-1-$CLASS \
  k=2 m=1 crush-failure-domain=host crush-device-class=$CLASS

ceph osd pool create $FS.data-ec erasure ec-2-1-$CLASS
ceph osd pool set $FS.data-ec allow_ec_overwrites true
ceph osd pool set $FS.data-ec min_size 2
ceph osd pool set $FS.data-ec bulk true
```

| Setting | Meaning |
|---|---|
| `k=2 m=1` | two data pieces and one calculated piece. It cannot be changed later |
| `crush-failure-domain=host` | every piece on a different host |
| `crush-device-class` | only disks of this class |
| `allow_ec_overwrites` | CephFS needs this to change existing files |
| `min_size 2` | reading and writing go on while one host is missing. The default of 3 would stop them |
| `bulk` | the pool will become large, so Ceph divides it into many parts from the start |

While a host is missing, new data has no spare piece. If a second host is lost in that
time, data can be lost. That is the price for being able to go on working.

**2. The two small pools,** on the fast disks:

```bash
ceph osd pool create $FS.meta replicated replicated-nvme-tier1
ceph osd pool create $FS.data replicated replicated-nvme-tier1
```

**3. The filesystem and its MDSs:**

```bash
ceph fs new $FS $FS.meta $FS.data
ceph fs add_data_pool $FS $FS.data-ec
ceph fs set $FS allow_standby_replay true
ceph orch apply mds $FS --placement=2
```

With `allow_standby_replay`, the second MDS follows the work of the first all the time. It
can then take over within seconds.

**4. Send the content to the right pool.** A new filesystem writes everything to its
default pool. The folder at the top has to be told to use the other one. For that, the
filesystem must be [mounted](connecting.md#mounting-on-the-nodes) once, with a key that
has the `p` right:

```bash
sudo python3 -c 'import os; os.setxattr(
  "/mnt/<mount>", "ceph.dir.layout.pool", b"<name>.data-ec")'
```

This applies to all folders below, but only to files that are created afterwards. So do it
before anything is copied.

**5. A place for Kubernetes volumes.** The CephFS driver does not create it:

```bash
ceph fs subvolumegroup create $FS csi --pool_layout $FS.data-ec
```

**6. Check it:**

```bash
ceph fs status $FS                # one MDS active, one standby-replay
ceph osd pool ls detail | grep "$FS"
sudo python3 -c 'import os; print(os.getxattr(
  "/mnt/<mount>", "ceph.dir.layout.pool").decode())'
```

Then write a test file of 1 GiB and look at `ceph df`. In the row of the `data-ec` pool,
`STORED` has to grow by 1 GiB and `USED` by 1.5 GiB. This proves that the content is in
the right pool and that 2+1 is active.

**7. Give the clients access:** extend their [keys](connecting.md#access-keys), and create
a [StorageClass](connecting.md#storageclasses).

## Disks of different sizes

With exactly three storage hosts, the smallest disk of a tier sets the limit. The rest of
a larger disk cannot be used by the tier. It can be split with LVM first: one part as
large as the smallest disk for Ceph, and the rest for something else.

```bash
sudo pvcreate /dev/disk/by-id/<disk>
sudo vgcreate vg-hdd /dev/disk/by-id/<disk>
sudo lvcreate -n osd-block -L <size of the smallest disk in bytes>b vg-hdd
sudo lvcreate -n other -l 100%FREE vg-hdd
```

The OSD is then created on `/dev/vg-hdd/osd-block`. Partitions do not work for this,
because `cephadm` skips a disk that has any. Two of the three hard disks here are split
this way.

## Limiting the size of a folder

A quota limits how much a folder can hold, including everything below it:

```bash
sudo python3 -c 'import os; os.setxattr(
  "/mnt/cephfs-hdd/<folder>", "ceph.quota.max_bytes", b"<bytes>")'
```

`0` removes the limit. Writing fails when it is reached. The clients check the quota
themselves and only every few seconds, so a fast program can go a little above it.
Snapshots do not count.

Kubernetes sets the quota of its volumes from the size in the claim.

## How large is a folder

`du` has to look at every file, which takes minutes for millions of them. CephFS already
knows the result for each folder:

```bash
python3 -c 'import os, sys
for k in ("rbytes", "rfiles"):
    print(k, os.getxattr(sys.argv[1], "ceph.dir." + k).decode())' /mnt/cephfs/corestack
```

`rbytes` is the size in bytes and `rfiles` the number of files, including all folders
below.

## Snapshots

A snapshot keeps a folder as it is at that moment. It takes no time and no space, until
files are changed. Every folder has a hidden folder `.snap`:

```bash
mkdir /mnt/cephfs/<folder>/.snap/<name>        # create
ls /mnt/cephfs/<folder>/.snap/<name>/          # look into it, read-only
rmdir /mnt/cephfs/<folder>/.snap/<name>        # remove
```

This needs the `s` right in the key of the client. `.snap` does not show up in `ls -a`.

Files that are deleted or changed later stay on the disks as long as a snapshot has them.
This space only shows in `ceph df`, not in the size of the folder. A forgotten snapshot
can therefore fill the storage without anyone seeing where.

A snapshot is not a backup. It is on the same disks as the files. The [nightly
backup](../architecture/backups.md) uses snapshots on both tiers and copies from one to
the other.
