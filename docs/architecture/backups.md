# Backups

A CronJob, `stacd-backup`, runs every night at 03:30 IST. It copies the whole
`cephfs` filesystem (the NVMe tier) and dumps every database onto the
`cephfs-hdd` filesystem (the HDD tier), keeping a history with CephFS
snapshots.
[`10-ops/backup/cronjob.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/10-ops/backup/cronjob.yaml)

## What is kept

On `cephfs-hdd`, under `/backups`:

| Path | Contents |
|---|---|
| `ssd_tier_backup/` | a mirror of `cephfs` as of the last good run |
| `ssd_tier_backup/.snap/<date>/` | the mirror as it was after each good run |
| `postgres/<date>/` | `pg_dump -Fc` of `corestack_db`, `stacd_catalog`, `airflow` and `grafana`, plus `globals.sql` (roles, without passwords) |
| `logs/` | one log per run, `success.log`, and `ALERT.txt` when a run fails |

Snapshots and dump folders are kept for the last 14 days, one per week for 8
weeks, and one per month for 6 months. `/backups` has a 10 TiB quota.

## How a run works

1. **Take a snapshot of the source.** The job creates a CephFS snapshot of the
   whole `cephfs` filesystem, `/.snap/backup-<date>`, and copies from that
   rather than from the live files, so the copy is one point in time. The
   snapshot is removed when the job ends.
2. **Copy and check.** `rsync -aH --delete` brings the mirror up to date. The
   run fails if rsync does not exit with 0, if the mirror has fewer than 1000
   files, or if it has less than half the files of the previous run.
3. **Record the history.** The job snapshots the mirror as `.snap/<date>`.
4. **Dump the databases.** It connects to the read-only replica service,
   `postgres-ha-ro`, as the `backup` role, which can read every table but write
   nothing. Each dump is checked with `pg_restore --list`.
5. **Clean up.** Only if everything above worked, it prunes old snapshots and
   dumps and checks that `/backups` is below 70% of its quota.

A failed run fails the Job and appends a line to `logs/ALERT.txt`. Nothing is
pruned after a failed run, so a series of bad nights cannot delete the good
copies.

After the first full copy, each night only copies what changed; a run takes
about two minutes.

## Volumes the job uses

| Volume | What it is | Mounted |
|---|---|---|
| `cephfs-root-ro` | `cephfs` from its root | read-only, the source |
| `cephfs-root-snap` | `cephfs` from its root | read-write, used only to create and remove the snapshot |
| `hdd-backups` | `/backups` on `cephfs-hdd` | read-write, the destination |

The snapshot needs the Ceph client `client.csi` to have the `s` (snapshot)
capability on `cephfs`.

## Alerts

[`10-ops/backup/alerts.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/10-ops/backup/alerts.yaml)
adds two rules to Prometheus:

- `StacdBackupStale`: no successful run in 26 hours. This also catches a job
  that has stopped running at all, which an alert on failures would never see.
- `StacdBackupJobFailed`: a backup Job failed.

## Restoring

- **Files:** copy them back from `/backups/ssd_tier_backup/.snap/<date>/...` on
  a mount of `cephfs-hdd`.
- **A database:** `pg_restore` from `/backups/postgres/<date>/<database>.dump`.

## Alternatives we tested

**A host cron job with rsync.** Before CephFS, a script on one node copied the
shared filesystem, through that node's host mount, into dated folders on a
local hard disk. After a reboot the mount did not come back. rsync then could
not read its source and exited with code 23 ("some files not transferred"),
which the script counted as a success. For 35 days every "backup" was an empty
folder, and the 10-day retention deleted the last copies with data. Nothing
alerted. The checks in the current job (exit code exactly 0, a minimum file
count, no sudden drop) and the 26-hour staleness alert exist because of this.

**Ceph's snapshot scheduler.** Ceph's MGR `snap_schedule` module was set up to
take the nightly source snapshot. It never fired, with nothing in its log, so
the job now takes and removes its own snapshot.
