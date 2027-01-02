# Measurements

All measured numbers on this site, in one place. How they were measured is described on
the linked pages. Without that, they should not be compared with numbers from elsewhere.

The nodes have a processor with 24 cores, 128 GB of memory, NVMe disks and a 10GbE network
between them.

## Network

One connection between two nodes, with `iperf3`. Details: [Alternatives we
tested](../architecture/nodes-and-networks.md#alternatives-we-tested)

| Path | MTU 1500 | MTU 9000 |
|---|---|---|
| node to node | 6.17 Gbit/s | 9.81 Gbit/s |
| pod to pod | | 9.70 Gbit/s |

## Shared storage

One client. Details: [Performance and failure tests](../storage/performance.md)

| Test | `cephfs` (NVMe) | `cephfs-hdd` (hard disks) |
|---|---|---|
| write large files, 16 threads | 1,103 MiB/s | 217 MiB/s |
| read large files, 16 threads | 1,034 MiB/s | 471 MiB/s |
| read 4 KiB at random places, 16 threads | 42,122 per second | 943 per second |
| write files of 4 KiB, 8 threads | 2,166 files/s | 432 files/s |
| read files of 4 KiB, 8 threads | 24,195 files/s | 7,000 files/s |

Compared with the storage that was used before. Details: [Speed
compared](../storage/alternatives/index.md#speed-compared)

| Test | JuiceFS on MinIO | CephFS |
|---|---|---|
| write large files, 4 threads | 893 MiB/s | 1,093 MiB/s |
| read one large file, 1 thread | 234 MiB/s | 642 MiB/s |
| read 4 KiB at random places, 16 threads | 956 per second | 42,122 per second |
| read files of 4 KiB, 8 threads | 2,589 files/s | 24,195 files/s |

The pages on [MinIO](../storage/alternatives/minio-juicefs.md#speed),
[Silo](../storage/alternatives/silo.md#speed) and
[Rook-Ceph](../storage/alternatives/rook-ceph.md#speed) have the numbers of the other
setups.

## Failures

| What was stopped | Effect | Details |
|---|---|---|
| all Ceph daemons of one node | file access paused for 10 to 81 seconds, no errors | [What happens when a part fails](../storage/performance.md#what-happens-when-a-part-fails) |
| the primary of PostgreSQL | no writing for about 3 minutes | [When an instance fails](../database/failover-and-maintenance.md#when-an-instance-fails) |
| a backend pod at work, behind the load balancer | its request failed after 38 seconds, the others went on | [When something goes wrong](../architecture/load-balancer.md#when-something-goes-wrong) |

## Work

| What | Measured | Details |
|---|---|---|
| one pipeline, one tehsil, seven years, on Earth Engine | 47 minutes | [A pipeline run](../how-it-works/pipeline-run.md) |
| 12 requests at once for two pods, through the load balancer | 60 seconds, in the order of arrival | [Sharing the backend](../how-it-works/load-balancing.md) |
| nightly backup of 1 TB in 2.2 million files | about 2 minutes | [Backups](../architecture/backups.md) |
| memory of one idle backend worker, and at work | about 0.5 GiB, up to 3.8 GiB | [Backend](../architecture/backend.md#layers-are-computed-in-the-api) |
| memory of a Ceph OSD | about 24 GiB on NVMe, 14 GiB on a hard disk | [Before you start](../adding-a-node/before-you-start.md#the-machine) |
