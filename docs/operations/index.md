# Operations

This section is for the people who keep the cluster running. It starts from a task or a
problem. Where another section already describes the steps, the link leads there.

## What do you want to do

| Task | Page |
|---|---|
| see whether everything is well | [Checking the cluster](checking.md) |
| find out why something does not work | [Troubleshooting](troubleshooting.md) |
| get a deleted file or database back | [Backup and restore](backup-and-restore.md) |
| install updates | [Updates](updates.md) |
| change a password, a key or a certificate | [Passwords and certificates](passwords-and-certificates.md) |
| switch the whole cluster off and on | [Switching off and on](shutdown.md) |
| make room on a disk | [Disk space](disk-space.md) |
| take one node out of service | [Draining a node](../adding-a-node/draining.md) |
| add a node | [Adding a node](../adding-a-node/index.md) |
| replace a disk | [Replacing a disk](../storage/maintenance.md#replacing-a-disk) |
| move the primary of PostgreSQL, or change its settings | [Failover and maintenance](../database/failover-and-maintenance.md) |
| update or remove an application | [Updating and removing](../integration/updating-and-removing.md) |

## What has to be done regularly

The cluster [does much by itself](../how-it-works/automatic-jobs.md). These things need a
person:

| How often | Task |
|---|---|
| every day | [the short check](checking.md#the-short-check), which takes a minute |
| on the 1st of a month | see whether the [new token](../how-it-works/automatic-jobs.md#the-monthly-token) was created |
| every month | [updates of the operating system](updates.md#the-operating-system), one node after the other |
| every month | look at the [free space](disk-space.md) of the nodes and of Ceph |
| every three months | [practise a restore](../database/restoring.md#practising) |
| every three months | update [Kubernetes](updates.md#kubernetes) to the newest small version |
| once a year, before they expire | the [certificates of Kubernetes](passwords-and-certificates.md#certificates-of-kubernetes). An update of Kubernetes renews them too |

## Before every change

1. **Is the cluster healthy?** Do [the short check](checking.md#the-short-check). Repair
   first, change later. Two problems at once are much harder to understand.
2. **Is anything running?** Look for pipelines in Airflow, and keep away from the nightly
   backup at 03:30 IST.
3. **What will change?** `kubectl diff -f <file>` shows it. Stop if it lists more than
   expected.
4. **What is the way back?** Know it before starting.
5. **One thing at a time,** then check again.

Changes to running objects with `kubectl edit` or `kubectl patch` are lost when the
manifest is applied the next time. So change the manifest.
