# Performance and failure tests

What a program can expect from CephFS here, and what it notices when a part of Ceph fails.

## How it was measured

The tests ran inside a pod with 8 CPUs and 32 GiB of memory, on one node, against a
mounted volume. So the numbers include everything between a program and the disks. `fio`
was used for large files and random access, and a small script for many small files.
Written data only counts once it is safely stored (`fsync`). Before reading, the cache of
the node was emptied.

The two tiers were measured on different setups:

- **NVMe tier:** on the same machines, disks and network, with the same 2+1 layout, but
  while Ceph was still run by Rook inside Kubernetes. The daemons now run directly on the
  nodes. The tests were not repeated after that.
- **Hard-disk tier:** on the cluster as it is now.

## Speed

| Test | NVMe tier | Hard-disk tier |
|---|---|---|
| write one large file, 1 thread | 757 MiB/s | 185 MiB/s |
| write large files, 16 threads | 1,103 MiB/s | 217 MiB/s |
| read one large file, 1 thread | 642 MiB/s | 308 MiB/s |
| read large files, 16 threads | 1,034 MiB/s | 471 MiB/s |
| read 4 KiB at random places, 16 threads | 42,122 per second | 943 per second |
| write 4 KiB at random places with `fsync`, 16 threads | 5,668 per second | 443 per second |
| write files of 4 KiB, 8 threads | 2,166 files/s | 432 files/s |
| read files of 4 KiB, 8 threads | 24,195 files/s | 7,000 files/s |
| create empty files, 8 threads | 10,958 files/s | 12,515 files/s |

**The network is the limit for large files on NVMe.** The fastest transfer between two
pods on the 10GbE network is about 1,156 MiB/s. CephFS reaches 95% of this from four
threads on. Faster disks would not help.

**On the hard disks, reading is faster than one disk,** because the two data pieces of an
object come from two disks. A single one of these disks reads 230 to 280 MiB/s. Writing is
about as fast as one disk.

**Creating files is equally fast on both,** because names and folders of both tiers are on
NVMe.

**Several nodes at once** share the network of all nodes. Three nodes together wrote 1,613
MiB/s and read 1,973 MiB/s on the NVMe tier.

## What this means for programs

- Large files are better than many small ones. A thousand files of 4 KiB take much longer
  than one file of 4 MiB.
- Copy many small files with several threads. One thread waits for each file. Eight
  threads wrote about seven times as many.
- The hard-disk tier is good for large files that are read from start to end. It is bad
  for databases, code and anything with random access.
- Reading a file again on the same node is very fast, because it is still in the memory of
  the node.

## What happens when a part fails

Ceph has several of each part, and the others take over. For a program, the file access
waits for a moment and then goes on. In none of the tests did a program get an error.

**On the current cluster:**

| Test | Result |
|---|---|
| one OSD restarted | all data complete again after about 10 seconds |
| active MDS switched to the waiting one | under 5 seconds |
| all Ceph daemons of one host stopped, while a program wrote once per second | 358 writes, no error, one pause of 10 seconds |

**On the Rook setup,** with four threads writing and four reading the whole time:

| Test | Writing paused | Reading paused | Errors |
|---|---|---|---|
| active MDS stopped | 3 s | 2 s | 0 |
| one OSD stopped | 0 s | 0 s | 0 |
| one MON stopped | 0 s | 0 s | 0 |
| all daemons of one node stopped, first run | 21 s | 10 s | 0 |
| all daemons of one node stopped, second run | 81 s | 24 s | 0 |

Afterwards all 108,397 files that were written during these tests (424 GiB) were read
again and compared with their checksums. None was damaged or missing. The missing pieces
were made again about two minutes after the node was back.

In these tests the daemons were stopped. No machine was switched off without warning.

**Why it can take more than a minute.** If the lost node had the active MDS, the waiting
one has to take over. The MONs normally wait 15 seconds before they decide this. When a
MON is missing at the same time, they wait 60 seconds, to be sure that the MONs are not
the problem themselves. Since every node has a MON, the longer time applies when a whole
node is lost. The setting is `mds_beacon_mon_down_grace`. It was left as it is, because a
shorter time could cause a change without need.

A program that uses CephFS should therefore not treat a file access of one or two minutes
as an error.

## Measuring again

After a change to the disks, the network or the version of Ceph, a short test shows
whether the speed is still right. Run it in a new folder on the mounted filesystem:

```bash
mkdir /mnt/cephfs/<test folder>
fio --name=write --directory=/mnt/cephfs/<test folder> --rw=write \
  --bs=1M --size=4G --numjobs=4 --end_fsync=1 --group_reporting
fio --name=write --directory=/mnt/cephfs/<test folder> --rw=read \
  --bs=1M --size=4G --numjobs=4 --invalidate=1 --group_reporting
rm -r /mnt/cephfs/<test folder>
```

It writes 16 GiB and uses the whole storage network for some seconds, so do it at a quiet
time. Without `--end_fsync=1` and `--invalidate=1`, `fio` measures the memory of the node
instead of the storage.
