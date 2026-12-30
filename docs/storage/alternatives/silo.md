# Silo

Silo is a copy of MinIO that is maintained by others since the original project ended. It
has the same interface, the same settings and the same way to split data into pieces. It
was tested as a replacement that would have changed as little as possible: JuiceFS stays,
and only the store below it is exchanged.

## Setup

The same as [MinIO](minio-juicefs.md#setup), with a different image and different names.
Tested was `pgsty/silo:RELEASE.2026-11-09T00-00-00Z`, with one StatefulSet for each of the
three nodes, each tied to its node, and one NVMe disk on each.

The client program is called `mcli` instead of `mc`.

## Speed

Silo and MinIO were measured in the same way with `juicefs bench`, each with its own
database and its own bucket:

| Test | Threads | MinIO | Silo |
|---|---|---|---|
| Write large | 1 | 531 MiB/s | 486 MiB/s |
| | 4 | 660 MiB/s | 1,017 MiB/s |
| | 8 | 463 MiB/s | 945 MiB/s |
| Read large | 1 | 516 MiB/s | 210 MiB/s |
| | 4 | 637 MiB/s | 545 MiB/s |
| | 8 | 524 MiB/s | 842 MiB/s |
| Write small | 1 | 133 files/s | 29 files/s |
| | 4 | 450 files/s | 69 files/s |
| | 8 | 559 files/s | 116 files/s |
| Read small | 1 | 2,276 files/s | 549 files/s |
| | 4 | 3,743 files/s | 1,489 files/s |
| | 8 | 2,462 files/s | 1,568 files/s |

**Large files:** with several threads, Silo writes much faster than MinIO. With one thread
it reads slower. Each request takes a little longer, and one thread has to wait for all of
them one after the other. Giving it more CPU made no difference.

**Small files:** Silo wrote them four to seven times slower than MinIO, and read them up
to four times slower.

**Other settings** did not change this:

| Setting | Effect on Silo |
|---|---|
| block size of 16 MiB | best for large files: 1,059 MiB/s writing and 919 MiB/s reading with 4 threads. It can only be chosen when the filesystem is created |
| block size of 1 MiB | reading with one thread falls to 53 MiB/s |
| compression with `zstd` | no clear gain: faster in some cases, slower in others |
| more read-ahead | no gain |
| write cache on the node | much faster, but data is only on this node for a while and is lost if it fails |

## Why it was not chosen

Most of the 2.2 million files of this cluster are small, and that is where Silo is
weakest. It would also have kept the design with a separate database for the file names,
which was behind the [problems with JuiceFS](minio-juicefs.md#why-it-was-replaced).

It is a reasonable choice for someone who needs an S3 store for large files and already
knows MinIO.
