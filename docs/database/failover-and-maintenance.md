# Failover and maintenance

The operator keeps the [database](index.md) running without help: it replaces a failed
primary, brings instances back, and restarts them one at a time after a change. This page
explains what it does, what the applications notice, and what has to be done by hand.

## When an instance fails

**A replica fails.** The applications do not notice, because they use the primary. The
operator restarts the replica, and it catches up from the primary.

**The primary fails.** The operator chooses the replica that is furthest ahead and
promotes it. Then it points `postgres-ha-rw` to the new primary. The old primary comes
back as a replica.

In a test on this cluster, where the pod of the primary was deleted, this took about three
minutes. Nearly all of that time passes before the operator decides to act. The promotion
itself takes a few seconds. No writes are possible in between.

**A node fails.** The instance on it cannot move, because its data is on that node's disk.
It stays down until the node is back, and the others carry on. If it was the primary, the
failover above takes place.

**All nodes restart.** The instances start again from their own disks, and the operator
puts the cluster together again. Nothing has to be done.

**The operator itself is down.** The databases go on working, but no failover happens
until it is back. Kubernetes restarts it by itself.

## What the applications notice

During a failover, all connections to the old primary break.

| Application | What it does |
|---|---|
| backend API and worker, GeoServer | kept running in the test. Requests that need the database fail or wait until the new primary is there |
| Airflow scheduler | stops, and its [startup script](../architecture/airflow.md#scheduler) starts it again within seconds, until the database answers |
| Airflow webserver | not ready until a scheduler has a fresh heartbeat |

Transactions from the last moment before the failure [can be lost](index.md#replication).

## Checking the state

```bash
kubectl get cluster -n storage
kubectl get pods -n storage -l cnpg.io/cluster=postgres-ha -L cnpg.io/instanceRole -o wide
```

`READY` has to equal `INSTANCES`, and the status is `Cluster in healthy state`. Then check
that every replica [is `streaming`](index.md#replication).

After a failover, also look at the applications:

```bash
kubectl get pods -n corestack
```

The reason for a failover is in the log of the operator:

```bash
kubectl logs -n cnpg-system deploy/cnpg-controller-manager --since=1h \
  | grep -iE 'failover|switchover|primary'
```

## Changing the primary on purpose

A planned change is called a switchover. It is much shorter than a failover and loses no
data, because the old primary first finishes and hands over everything. It is useful
before work on the node of the primary.

It needs CloudNativePG's [plugin for
kubectl](https://cloudnative-pg.io/documentation/current/kubectl-plugin/):

```bash
kubectl cnpg promote postgres-ha <new primary> -n storage
```

`<new primary>` is the name of one of the replicas, for example `postgres-ha-2`. For a
drain this is not required: the operator moves the primary by itself while the [node is
drained](../adding-a-node/draining.md).

There is no need to move the primary back afterwards. All instances are equal.

## Changing settings

Settings of PostgreSQL are under `postgresql.parameters` in
[`03-database/postgres-cnpg.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/03-database/postgres-cnpg.yaml).
Do not use `ALTER SYSTEM` or edit files in the pods.

```bash
kubectl diff -f postgres-cnpg.yaml
kubectl apply -f postgres-cnpg.yaml
```

Many settings take effect at once. Others need a restart of PostgreSQL. This tells which
kind a setting is, with `$PRIMARY` set as on the [main
page](index.md#databases-and-roles):

```bash
kubectl exec -n storage "$PRIMARY" -c postgres -- psql -c \
  "select name, setting, context from pg_settings where name = '<setting>'"
```

If `context` is `postmaster`, the operator restarts the instances by itself: first the
replicas, one at a time, and the primary last. The same happens when the memory or CPU
limits change. While the primary restarts, there are no writes for a short time, so apply
such a change at a quiet time.

## Updating PostgreSQL

**Within the same major version,** for example from 16.x to a later 16.y, change
`imageName` in the manifest and apply it. The operator replaces the instances in the same
order: replicas first, the primary last.

Use a tag with the complete version, such as `postgresql:16.15`. A tag with only the major
version, such as `postgresql:16`, stands for whatever is newest at the moment. A node that
downloads it later then gets a newer version than the others, and an update cannot be
started by changing the manifest, because the name stays the same. This shows what each
instance really runs:

```bash
for pod in $(kubectl get pods -n storage -l cnpg.io/cluster=postgres-ha -o name); do
  kubectl exec -n storage "$pod" -c postgres -- postgres --version
done
```

**To a new major version,** the format of the files changes. Test this with a copy of the
data first, and take a fresh [dump](../architecture/backups.md) of every database right
before.

## Updating the operator

Install the manifest of the new release over the old one, in the way the release notes
describe:

```bash
kubectl apply --server-side -f <manifest of the new release>
```

Afterwards the operator also restarts the instances one after another, because each of
them runs a small part of the operator. Check in the release notes that the version
supports the Kubernetes version of the cluster.

## Building a replica again

If the files of a replica are damaged, or it cannot catch up any more, it is easier to
replace it than to repair it.

!!! danger "Only for a replica"

    This gives up the data of that instance. Check first that it is not the primary, and that the primary is healthy.

```bash
kubectl get pods -n storage -l cnpg.io/cluster=postgres-ha -L cnpg.io/instanceRole
kubectl delete pvc/postgres-ha-<n> pod/postgres-ha-<n> -n storage
```

The operator creates a new instance with the next free number and copies all data from the
primary. The old files are kept on the node, because of the
[StorageClass](index.md#storage). They belong to a volume that is now `Released`:

```bash
kubectl get pv | grep Released
```

When the new replica is `streaming` and nothing from the old one is needed, delete that
volume and its folder on the node.
