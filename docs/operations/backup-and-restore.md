# Backup and restore

Every night at 03:30 IST, the files and databases are copied to the hard disks.
[Backups](../architecture/backups.md) describes the job, and [Which backups are
kept](../how-it-works/automatic-jobs.md#which-backups-are-kept) the rules.

## What can be brought back

| Lost | Where from | How |
|---|---|---|
| a file or folder on `/mnt/cephfs` | nightly copy | [Restoring files](#restoring-files) |
| files of a Kubernetes volume on `cephfs` | nightly copy | [Restoring files](#restoring-files), with the path of the volume |
| rows, a table or a whole database | nightly dump | [Restoring a database](../database/restoring.md) |
| a Deployment, Service or route | the Git repository | `kubectl apply -f <file>` |
| a pod | nothing to restore | Kubernetes starts a new one |

These are **not** in the nightly backup:

| Not included | What to do |
|---|---|
| Secrets | keep the values in a safe place outside of the cluster |
| the state of Kubernetes (etcd) | [save it](#saving-the-state-of-kubernetes) before larger changes |
| files on `cephfs-hdd` and on local volumes | copy them yourself if they matter |
| images in Google Earth Engine and Cloud Storage | they are kept there |

The backup is in the same Ceph cluster as the files, on other disks. It protects against
mistakes and broken disks. It does not protect against the loss of all machines.

## Restoring files

**1. Find the day.** There is one folder for each backup that is kept:

```bash
B=/mnt/cephfs-hdd/backups/ssd_tier_backup/.snap
ls $B
```

Below a date, everything is as it was on `/mnt/cephfs` in that night. If it is not clear
when a file was still good, compare several days:

```bash
ls -l $B/*/corestack/stacd/<path>
```

For a Kubernetes volume, [find its
path](../integration/storage.md#finding-the-files-of-a-volume) first. It begins with
`volumes/csi/`.

**2. Copy it next to the original,** not over it:

```bash
DAY=<YYYY-MM-DD>
sudo cp -a $B/$DAY/corestack/stacd/<path> /mnt/cephfs/corestack/stacd/<path>.restored
```

`-a` keeps the owner, the rights and the time.

**3. Compare and replace.** Look at the restored file. Then keep the broken one under
another name until everything works:

```bash
cd /mnt/cephfs/corestack/stacd/<folder>
sudo mv <file> <file>.broken
sudo mv <file>.restored <file>
```

**4. Restart what has the file open,** if needed. GeoServer reads its settings only when
it starts:

```bash
kubectl rollout restart deployment/geoserver -n corestack
```

**For a whole folder** with many files, `rsync` shows first what it would do. `--delete`
is not used, so files that are newer than the backup stay:

```bash
sudo rsync -aHn --itemize-changes $B/$DAY/<folder>/ /mnt/cephfs/<folder>/ | head -50
sudo rsync -aH $B/$DAY/<folder>/ /mnt/cephfs/<folder>/
```

The first command only prints, because of the `n`. The second one overwrites files that
differ from the backup, also those that were changed on purpose since then.

**Files and database together.** Some data is in both, such as the results of pipelines.
If one is set back, set the other back to the same night.

## When the backup fails

The alert `StacdBackupJobFailed` or `StacdBackupStale` is raised, or the last line in
`success.log` is too old. The reason is in the log of that day:

```bash
L=/mnt/cephfs-hdd/backups/logs
tail -5 $L/ALERT.txt
tail -30 $L/backup-<YYYY-MM-DD>.log
```

| Message | Cause and solution |
|---|---|
| `could not install rsync/...` | the job downloads some tools at the start, and the [proxy](troubleshooting.md#the-proxy-does-not-let-anything-through) did not work |
| `rsync rc=...` | some files could not be read or written. `rsync-errors-<date>.log` in the same folder names them |
| `mirror has only ... files` or `>50% drop` | there are far fewer files than the day before. Find out why **before** doing anything else. This is the sign that data was deleted |
| `pg_dump ... failed` | the database could not be reached, or a database in the list does not exist any more |
| `/backups at ...% of its quota` | the files are saved, but space is running out. Raise the [quota](../storage/filesystems.md#limiting-the-size-of-a-folder) or keep fewer backups |

After a failed run nothing old is deleted, so the earlier backups are safe. When the cause
is solved, do not wait for the next night:

```bash
kubectl create job -n corestack --from=cronjob/stacd-backup stacd-backup-manual
kubectl get jobs -n corestack -w
```

## Saving the state of Kubernetes

Everything that `kubectl` shows is stored in etcd. Three control-plane nodes have a copy
each, so the loss of one does no harm. Save it before an update of Kubernetes or another
large change:

```bash
NODE=<a control-plane node>
PKI=/etc/kubernetes/pki/etcd
kubectl exec -n kube-system etcd-$NODE -- etcdctl \
  --endpoints=https://127.0.0.1:2379 \
  --cacert=$PKI/ca.crt --cert=$PKI/server.crt --key=$PKI/server.key \
  snapshot save /var/lib/etcd/snapshot.db
```

The file is then on this node, as `/var/lib/etcd/snapshot.db`. Move it to a place that
only administrators can read, because **it contains all Secrets in readable form**:

```bash
sudo mv /var/lib/etcd/snapshot.db /root/etcd-$(date +%F).db
```

Restoring it sets the whole cluster back and is only for the case that all control-plane
nodes are lost. Follow the [documentation of
Kubernetes](https://kubernetes.io/docs/tasks/administer-cluster/configure-upgrade-etcd/#restoring-an-etcd-cluster).
If only some objects are missing, it is easier to apply their manifests again.
