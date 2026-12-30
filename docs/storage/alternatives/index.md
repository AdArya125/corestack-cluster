# Alternatives we tested

CephFS was not the first storage of this cluster. This page compares what was tried, and
the pages below it describe three setups in enough detail to build them again.

## What was needed

- the same files on all nodes, mounted like a normal folder
- survives the loss of a whole node, with three nodes
- does not need three full copies, because the disks are too small for that
- open source, and still maintained

## The result

| Setup | Used | Result |
|---|---|---|
| **CephFS, run by cephadm** | in use | fastest in almost every test, one system for files and names |
| [MinIO with JuiceFS](minio-juicefs.md) | in production before | files became unreadable several times, and MinIO is no longer maintained |
| [Silo with JuiceFS](silo.md) | tested | a maintained copy of MinIO. Good with large files, slow with small ones |
| [Rook-Ceph with S3 and JuiceFS](rook-ceph.md) | tested | as fast as MinIO or faster. Ceph's own filesystem was faster still |
| Rook-Ceph with CephFS | tested | the same filesystem as now, but run inside Kubernetes. [cephadm was chosen instead](rook-ceph.md#why-cephadm-and-not-rook) |
| JuiceFS on Ceph's S3 gateway, on hard disks | tested | no better than CephFS for writing small files, much slower for reading them |
| SeaweedFS | not built | the free version can only split data into 10+4 pieces, which does not protect three nodes against the loss of one |
| Garage | not built | keeps full copies only, so three nodes hold a third of the disk space instead of two thirds |

## Speed compared

One client, on the same three nodes, with the same tests. Both used NVMe disks, but not
the same ones: Ceph had a disk of its own on each node, and MinIO a file on the system
disk. The disks were not the limit for large files, but the comparison shows two complete
setups, not only two programs. The cache of JuiceFS was off, so that both had to read from
the storage. The method is described under [Performance and failure
tests](../performance.md#how-it-was-measured).

| Test | JuiceFS on MinIO | CephFS |
|---|---|---|
| write one large file, 1 thread | 572 MiB/s | 757 MiB/s |
| write large files, 4 threads | 893 MiB/s | 1,093 MiB/s |
| read one large file, 1 thread | 234 MiB/s | 642 MiB/s |
| read large files, 16 threads | 1,086 MiB/s | 1,034 MiB/s |
| read 4 KiB at random places, 16 threads | 956 per second | 42,122 per second |
| write files of 4 KiB, 8 threads | 594 files/s | 2,166 files/s |
| read files of 4 KiB, 8 threads | 2,589 files/s | 24,195 files/s |
| create empty files, 8 threads | 2,970 files/s | 10,958 files/s |

Reading large files with many threads is the one case where both are equal. The network is
the limit there. The smaller and the more random the access, the larger the difference.

On the hard disks, JuiceFS on Ceph's S3 gateway against CephFS:

| Test | JuiceFS on S3 | CephFS |
|---|---|---|
| write one large file, 1 thread | 229 MiB/s | 185 MiB/s |
| read one large file, 1 thread | 342 MiB/s | 308 MiB/s |
| read 4 KiB at random places, 16 threads | 295 per second | 943 per second |
| write files of 4 KiB, 1 thread | 58 files/s | 65 files/s |
| read files of 4 KiB, 1 thread | 22 files/s | 1,473 files/s |

## Why CephFS

**One system instead of three.** JuiceFS keeps the file names in a database and the
content in an object store. Both have to agree at all times. When they do not, a file is
listed but cannot be read. In CephFS, names and content are in the same system.

**It does not delete what it cannot find.** If too many pieces of an object are missing,
Ceph waits and reports it. It does not remove the object by itself.

**It asks before it breaks.** `ok-to-stop` and `safe-to-destroy` say whether a part can be
taken away.

**The speed,** above all with small files. The 2.2 million files here have about half a
megabyte on average.

The price is more parts to run, and more to know about them.

## Do not put MinIO on top of Ceph

If S3 is needed next to CephFS, use Ceph's own gateway, the RGW. MinIO on a CephFS volume
protects the data a second time with its own pieces, on top of the protection by Ceph. It
costs space and speed and gives nothing.
