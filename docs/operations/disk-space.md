# Disk space

There are two kinds of space, and they fill up in different ways:

| Where | Holds | When it is full |
|---|---|---|
| the system disk of each node | Ubuntu, images, logs, local volumes of PostgreSQL and Prometheus | Kubernetes stops pods on this node and starts no new ones. PostgreSQL can stop |
| Ceph | all shared files and the backups | writing stops for everybody, see [How much space is left](../storage/maintenance.md#how-much-space-is-left) |

## The system disk of a node

On each node:

```bash
df -h /
```

Kubernetes reacts by itself when little is left. At 85% used, it deletes images that no
container uses. When less than about 15% is free, it can mark the node with
`DiskPressure`, stop pods there and start no new ones. Do not let it come to this. Act at
about 80%.

Find out what takes the space. This can take some minutes:

```bash
sudo du -xh --max-depth=2 / 2>/dev/null | sort -h | tail -20
```

| Folder | What it is | How to make room |
|---|---|---|
| `/var/lib/containerd` | images and containers of Kubernetes | is cleaned automatically |
| `/var/lib/docker` | images built on this node | `docker system df` shows the use. `docker image prune -a` deletes all images that no Docker container uses, and `docker builder prune` the cache for building |
| `/opt/local-path-provisioner` | local volumes | only delete folders that belong to no volume, see [below](#volumes-that-nobody-uses) |
| `/var/log` | logs of the system and the pods | is limited automatically. `sudo journalctl --vacuum-size=500M` shortens the log of the system |
| `/home`, `/root` | files of people | ask them |

Before `docker image prune -a`, make sure that the images you still need are in the
[registry](../architecture/registry.md).

## Shared files

This shows the size of folders at once, without counting every file:

```bash
python3 -c 'import os, sys
for p in sys.argv[1:]:
    b = int(os.getxattr(p, "ceph.dir.rbytes")); n = int(os.getxattr(p, "ceph.dir.rfiles"))
    print("%9.1f GB %10d files  %s" % (b / 1e9, n, p))' \
  /mnt/cephfs/corestack/*/ /mnt/cephfs/corestack/stacd/*/ /mnt/cephfs-hdd/backups/*/
```

| Folder | What it is | How to make room |
|---|---|---|
| `corestack/stacd/corestack_code/data` | base data and results of the backend | by far the largest. Only its owners know what is still needed |
| `corestack/stacd/airflow_logs` | logs of all pipeline steps | delete old ones, see below |
| `corestack/stacd/backups` | copies made by hand | ask who made them |
| `backups` on the hard disks | the nightly backup | is cleaned automatically |

**Old logs of Airflow.** Look at what would be deleted, here everything older than 90
days, and delete it only then:

```bash
LOGS=/mnt/cephfs/corestack/stacd/airflow_logs
find $LOGS -type f -name '*.log' -mtime +90 | wc -l
find $LOGS -type f -name '*.log' -mtime +90 | head

sudo find $LOGS -type f -name '*.log' -mtime +90 -delete
sudo find $LOGS -mindepth 1 -type d -empty -delete
```

**Space that does not come back.** On the fast tier, deleted files are gone after a short
time. On the hard disks, the backups still have them for up to six months. If space is
missing although files were deleted, look for a forgotten
[snapshot](../storage/filesystems.md#snapshots).

## Volumes that nobody uses

When a claim is deleted, its data often stays on purpose. Such a volume is `Released`:

```bash
kubectl get pv | grep Released
```

Find out what was in it. The column `CLAIM` shows who used it. If the data is not needed
any more:

- **on CephFS,** remove it as described under [Removing a
  service](../integration/updating-and-removing.md#removing-a-service)
- **on a node,** note the folder and the node first, then delete the volume and the
  folder:

    ```bash
    kubectl get pv <volume> -o jsonpath='{.spec.local.path}{.spec.hostPath.path}{"\n"}'
    kubectl get pv <volume> -o jsonpath='{.spec.nodeAffinity}{"\n"}'
    kubectl delete pv <volume>
    ```

Deleted data of this kind cannot be brought back, except from the nightly backup of
CephFS.

## The database

The databases are small, and grow slowly. This shows their size:

```bash
PRIMARY=$(kubectl get pods -n storage -o name \
  -l cnpg.io/cluster=postgres-ha,cnpg.io/instanceRole=primary)
kubectl exec -n storage "$PRIMARY" -c postgres -- psql -c \
  "select datname, pg_size_pretty(pg_database_size(datname)) from pg_database order by 1"
```

The one of Airflow grows with every run. Airflow has a command that removes old entries.
Take a [dump](../architecture/backups.md) before using it. With `--dry-run`, it only shows
what it would delete:

```bash
kubectl exec -it -n corestack deploy/airflow-scheduler -- \
  /opt/airflow/venv/bin/airflow db clean --clean-before-timestamp '<YYYY-MM-DD>' --dry-run
```
