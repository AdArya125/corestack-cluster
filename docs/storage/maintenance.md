# Checks and maintenance

The `ceph` commands run on the Ceph [admin host](building.md#4-add-the-other-machines).
The [Ceph dashboard](../architecture/monitoring.md#ceph-dashboard) shows most of it as
well.

## Is everything all right

```bash
ceph -s
```

| Line | Good |
|---|---|
| `health` | `HEALTH_OK`. Hidden warnings are listed as `muted` |
| `mon` | all are in `quorum` |
| `mgr` | one `active`, one in `standbys` |
| `mds` | one `up` and one `hot standby` for each filesystem |
| `osd` | the three numbers are equal: all exist, are `up` and are `in` |
| `pgs` | all `active+clean` |

A PG (placement group) is a part of a pool. Ceph moves and repairs data in these parts, so
their state shows how far a repair is:

| State | Meaning |
|---|---|
| `active+clean` | all pieces are there |
| `degraded`, `undersized` | pieces are missing, for example because a host is down. The files can still be used |
| `recovering`, `backfilling` | missing pieces are being made or moved |
| `scrubbing` | a routine check of the data. Nothing is wrong |
| `inactive`, `down`, `incomplete` | too many pieces are missing. Access to these files waits |

If the health is not `HEALTH_OK`, this explains why:

```bash
ceph health detail
```

These show single parts:

```bash
ceph orch ps          # every daemon, where it runs, and its state
ceph osd tree         # the disks of each host
ceph fs status        # the MDSs and clients of each filesystem
```

## How much space is left

```bash
ceph df
```

Look at the rows of the pools that end in `data-ec`:

| Column | Meaning |
|---|---|
| `STORED` | size of the files |
| `USED` | space they take on the disks, 1.5 times as much |
| `MAX AVAIL` | how much more can be stored |

`df` on a node shows the raw size of all disks of both tiers together. It is of no use for
this question.

Ceph reacts to the fullest disk, not to the average:

| A disk is filled to | What happens |
|---|---|
| 85% | warning `nearfull` |
| 90% | no more data is moved to this disk, so repairs can stop |
| 95% | **all writing to the pool stops** |

Act at the first warning. Delete what is not needed, look for old
[snapshots](filesystems.md#snapshots), or add disks. For adding disks, all storage nodes
should get the same amount.

## Stopping a host

Restarting or shutting down a storage host is part of [draining a
node](../adding-a-node/draining.md). Ask Ceph first:

```bash
ceph orch host ok-to-stop <host>
```

If it answers that the active MGR runs there, let the other one take over, wait a few
seconds and ask again:

```bash
ceph mgr fail
```

Only one storage host may be down at a time. Wait until all PGs are `active+clean` before
stopping the next one.

## Restarting one daemon

```bash
ceph orch ps                          # the exact name
ceph orch daemon restart <name>
```

For an OSD, check first whether its data is available without it:

```bash
ceph osd ok-to-stop <number>
```

## Replacing a disk

A broken disk shows as `down` in `ceph osd tree`. The files stay available, but have no
spare piece until the disk is replaced. These steps follow the [Ceph
documentation](https://docs.ceph.com/en/tentacle/cephadm/services/osd/#replacing-an-osd).

**1. Find the disk.** Note the number of the OSD, its host, and the serial number of the
disk, so that the right one is taken out:

```bash
ceph osd metadata <number> | grep -E '"hostname"|"devices"|device_ids'
```

**2. Make sure that nothing else is wrong.** All other OSDs of the tier have to be `up`:

```bash
ceph osd tree
ceph health detail
```

**3. Take the OSD out, but keep its number:**

```bash
ceph orch osd rm <number> --replace
ceph orch osd rm status
```

Ceph normally first moves the data to other disks. With exactly three storage hosts, there
is no other place for the pieces, and it would wait forever. For a disk that is really
broken, `--force` skips this:

```bash
ceph orch osd rm <number> --replace --force
```

!!! danger "`--force` does not check anything"

    With 2+1, every file still has its two other pieces, as long as all other disks of the
    tier work. If another one is also down, files are lost.

**4. Change the disk,** and [prepare the new
one](../adding-a-node/adding-to-ceph.md#4-prepare-the-disks-new-node). It has to be at
least as large as the old one.

**5. Add it.** The specification names the disk by its serial number, so the entry of this
OSD has to be changed. This prints all of them:

```bash
ceph orch ls osd --export
```

Copy the entry into a file, put in the new `/dev/disk/by-id/` name, and apply it with a
dry run first, as under [Add the
disks](../adding-a-node/adding-to-ceph.md#5-add-the-disks). Ceph then makes the missing
pieces again:

```bash
ceph -s              # finished when all PGs are active+clean
```

## Updating Ceph

`cephadm` replaces the daemons one after another, in a safe order, and stops by itself
when something is wrong. The files stay available. Access can pause for some seconds when
an MDS changes.

1. Read the release notes. Do not skip more than one major version.
2. Check that the cluster is healthy and that no backup is running. Take note of the
   current version:

    ```bash
    ceph -s
    ceph versions
    ceph orch upgrade ls           # versions that are available
    ```

3. Start it, and watch it:

    ```bash
    ceph orch upgrade start --ceph-version <version>
    ceph orch upgrade status
    ceph -W cephadm                # messages as they come, Ctrl+C to leave
    ```

    `ceph orch upgrade pause` and `resume` interrupt and continue it.

4. When `ceph versions` shows only the new version, install the matching `ceph-common` on
   every node, and the matching `cephadm` on the admin host.

The CephFS driver of Kubernetes has its own version. Check in its documentation that it
supports the new version of Ceph, and update it with Helm.

A downgrade is not possible in general. Going back to an older version can make the data
unreadable.

## Common problems

| Problem | Cause and solution |
|---|---|
| a new disk is missing in `ceph orch device ls` | it has a partition table, even an empty one. [Wipe it](../adding-a-node/adding-to-ceph.md#4-prepare-the-disks-new-node) |
| `Has BlueStore device label` | the disk was part of a Ceph cluster before. The label has copies in several places |
| mounting fails with `error 524` | the key is AES-256, and the kernel cannot use it. Create an [AES-128 key](connecting.md#access-keys) |
| `fscID ... not found` when a pod starts | the driver does not know a new filesystem yet. [Restart it](connecting.md#storageclasses) |
| access hangs on all nodes | the MONs have lost quorum, or no MDS is active: `ceph -s`. If this command hangs too, it is the MONs |
| access hangs on one node | this node does not reach the others on the storage network. Test it with large packets, see [Jumbo frames](../architecture/nodes-and-networks.md#jumbo-frames) |
| MONs drop out, but `ping` works | large packets are lost. The MTU is not the same everywhere |
| a pod that writes a lot is killed with `OOMKilled` | data that is not yet on the disks counts as its memory. Raise the limit |
| writing a large file fails | a single file can have at most 1 TiB |
| deleted files do not free space | a [snapshot](filesystems.md#snapshots) still has them, or the deletion is still going on in the background |
