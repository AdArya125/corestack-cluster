# What runs by itself

Much of the work in the cluster is not started by anyone. This page lists it, and explains
the rules of the two jobs that matter most: the nightly backup and the monthly change of
the token.

| How often | What | Done by |
|---|---|---|
| all the time | compare what runs with what should run, and correct it | Kubernetes, and the operators of PostgreSQL and Prometheus |
| every few seconds | check whether each pod is alive and ready | the node it runs on |
| every 15 seconds | look for new or changed pipelines | Airflow schedulers |
| every 30 seconds | collect metrics and check the alert rules | Prometheus |
| in the background | read stored data again and compare it with its checksums | Ceph |
| every night, 03:30 IST | [backup](#the-nightly-backup) | CronJob `stacd-backup` |
| on the 1st of a month, 08:30 IST | [new token](#the-monthly-token) for Airflow | CronJob `corestack-token-rotation` |
| before they expire | new certificates for PostgreSQL | its operator |

## CronJobs

The two timed jobs are CronJobs of Kubernetes. At the given time, Kubernetes creates a pod
on any node. The pod does its work and ends. Kubernetes keeps the last few runs, so that
it can be seen how they ended.

```bash
kubectl get cronjob -A
kubectl get jobs -n corestack
kubectl describe job -n corestack <name>
```

The backup writes its log to a file, `/mnt/cephfs-hdd/backups/logs/backup-<date>.log`.

If the cluster is down at that moment, the run is not lost at once. The backup still
starts if the cluster is back within an hour. After that, it waits for the next night.

## The nightly backup

[Backups](../architecture/backups.md) describes what is saved and where. The idea behind
it has three parts.

**Freeze, then copy.** Copying all files takes minutes, and programs go on writing
meanwhile. So the job first takes a snapshot, which costs no time, and copies from that.
All files in the copy are from the same moment.

**Copy only what changed, but keep every night.** On the hard disks there is one full
copy. Each night it is brought up to date, and then a snapshot of it is taken. The
snapshot of a night shows all files as they were, but only the changed ones need space.

**Check before deleting.** Old backups are only removed when the new one has passed all
checks. If something goes wrong for a week, the last good backups are still there.

### Which backups are kept

A backup is kept if at least one of these rules wants it:

| Rule | Keeps |
|---|---|
| daily | the newest 14 |
| weekly | the newest one of each week, for the last 8 weeks that have one |
| monthly | the newest one of each month, for the last 6 months that have one |

An example from this cluster: there was a good backup on 39 nights from 24 November to 2
January. On the morning of 2 January, 18 of them are left:

| Kept because of | Backups |
|---|---|
| daily | 20 December to 2 January, every night |
| weekly | 29 November, 6 December, 13 December (the Sundays) |
| monthly | 30 November |

So the closer a day is, the more exactly it can be restored. A file that was deleted
yesterday can be brought back as it was the night before. For something from three months
ago, there is one state per month.

Two things follow from the rules:

- There are never more than 14 + 8 + 6 = 28 backups, and usually fewer, because one backup
  often fulfils several rules.
- A mistake has to be noticed within two weeks to get back the state of a certain day.

## The monthly token

The steps of a pipeline call the backend, and the backend only answers if the request has
a valid token. A token is valid for 90 days. Nobody should have to remember this, so a job
replaces it every month. [Token rotation](../architecture/token-rotation.md) describes the
job in detail.

There are two tokens. The **access token** is sent with every request. The **refresh
token** is only used to get a new pair, and only once.

```text
1st of the month
   |  read the current refresh token from the database of the backend
   |  send it to the backend, and get a new pair
   |  check that the database knows the new one
   |  put the new access token into a Secret
   v  restart Airflow, so that it reads the Secret
```

**Why monthly, if it is valid for 90 days?** Two runs in a row can fail, and the token
still works. There is time to notice and repair it.

**Why ask the database every time?** The job could also remember the last token. But if it
stopped halfway, its memory would be wrong, and the next run would use a token that is no
longer valid. The database always knows which one is current. So each run repairs what the
one before may have left unfinished.

!!! warning "Airflow restarts on the 1st of a month at 08:30 IST"

    A step of a pipeline that is running at that moment is cut off and fails. Do not start
    long runs shortly before.

## Checking that they ran

```bash
kubectl get cronjob -A                                # LAST SCHEDULE
kubectl get jobs -n corestack                         # COMPLETIONS has to be 1/1
tail -3 /mnt/cephfs-hdd/backups/logs/success.log      # one line for each good backup
```

Prometheus raises an alert when no backup has succeeded for 26 hours. This also catches
the case that the job does not run at all, where there would be no failure to report.
