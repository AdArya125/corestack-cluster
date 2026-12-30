# Database

All relational data of the cluster is in one PostgreSQL cluster, `postgres-ha`. It is
managed by [CloudNativePG](https://cloudnative-pg.io/), an operator that runs PostgreSQL
as Kubernetes pods. It copies every change from a primary to its replicas, and promotes a
replica when the primary fails.

| Setting | Value |
|---|---|
| Operator | CloudNativePG 1.30.1, in the namespace `cnpg-system` |
| PostgreSQL | version 16 |
| Name and namespace | `postgres-ha` in `storage` |
| Instances | 3: one primary and two replicas |
| Replication | streaming, asynchronous |
| Storage | a node-local volume per instance, StorageClass `local-path-retain` |
| Memory | 1 Gi requested, 4 Gi limit, 1 GB of it for `shared_buffers` |
| Connections | up to 300 |
| Manifest | [`03-database/postgres-cnpg.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/03-database/postgres-cnpg.yaml) |

## Instances

Each instance is a pod with a complete copy of all databases. One of them is the primary
and takes all writes. The others are replicas that follow it and can answer read-only
queries.

The instances prefer to run on different nodes, so with at least as many nodes as
instances, a node that fails takes only one of them down. PostgreSQL does not need a
majority of instances: as long as one is left and Kubernetes works, the databases can be
used.

What happens when one fails is described under [Failover and
maintenance](failover-and-maintenance.md). This shows the instances and which one is the
primary:

```bash
kubectl get cluster -n storage
kubectl get pods -n storage -l cnpg.io/cluster=postgres-ha -L cnpg.io/instanceRole -o wide
```

## Connecting

The operator creates three Services:

| Service | Leads to | Use it for |
|---|---|---|
| `postgres-ha-rw` | the primary | everything that writes, so all applications |
| `postgres-ha-ro` | the replicas | read-only work that should not load the primary, such as the nightly backup |
| `postgres-ha-r` | any instance | read-only work that does not care which one |

The full address is `postgres-ha-rw.storage.svc.cluster.local`, port 5432. When another
instance becomes the primary, the operator points `postgres-ha-rw` at it, so applications
need no new settings. They only have to connect again.

There is no route from outside the cluster. [Connecting a new service](connecting-a-service.md)
shows how to add a database for another application.

## Databases and roles

Every application has its own database, owned by its own role:

| Database | Role | Used by |
|---|---|---|
| `corestack_db` | `corestack_admin` | the [backend](../architecture/backend.md) |
| `airflow` | `airflow` | [Airflow](../architecture/airflow.md): DAG runs, task states, users |
| `stacd_catalog` | `stacd` | STACD: algorithms, datasets, executions |
| `grafana` | `grafana` | [Grafana](../architecture/monitoring.md#grafana): users and settings |
| `juicefs` | `juicefs` | nothing any more. It was created together with the cluster, and that setting cannot be changed later |

One more role, `backup`, can read every database but write to none. The [nightly
backup](../architecture/backups.md) uses it, and [Restoring a database](restoring.md) shows how to bring one back.

Databases and roles are both declared in the manifest, not created by hand:

- **Roles** are listed under `managed.roles`. The password of each comes from a Secret in
  the `storage` namespace, `pg-<role>-credentials`. When the Secret changes, the operator
  sets the new password in the database. The application has its own copy of the password,
  which has to be changed too.
- **Databases** are `Database` objects. Deleting such an object does not delete the
  database itself.

**The superuser** `postgres` cannot log in over the network. Administrative work is done
inside the pod of the primary:

```bash
PRIMARY=$(kubectl get pods -n storage -o name \
  -l cnpg.io/cluster=postgres-ha,cnpg.io/instanceRole=primary)
kubectl exec -it -n storage "$PRIMARY" -c postgres -- psql
```

## Storage

Each instance keeps its data on the disk of its own node, not on CephFS. PostgreSQL makes
many small writes and waits for each one to be safely on disk. A local disk does this much
faster than a network filesystem. CephFS would also add nothing, because replication
already keeps a copy on every node with an instance.

- **An instance is tied to its node.** If the node is down, the instance waits for it
  instead of starting elsewhere.
- **Deleting the cluster object keeps the files.** This is why the volumes use
  `local-path-retain`. With the default StorageClass, `local-path`, the files would be
  deleted together with their volumes.
- **The volume size is not a limit.** `local-path` volumes are plain folders on the node's
  boot disk. The 10 Gi in the manifest is not enforced, so what counts is the free space
  of that disk.

## Replication

The primary sends its changes to the replicas as they happen. Replication is asynchronous:
a transaction counts as saved as soon as the primary has written it, without waiting for a
replica. Writes are fast, and they go on when a replica is down.

The price is a small gap. The replicas are normally a few milliseconds behind. If the
primary's node fails suddenly, transactions from that last moment can be lost.

See how far each replica is behind, with `$PRIMARY` set as [above](#databases-and-roles):

```bash
kubectl exec -n storage "$PRIMARY" -c postgres -- psql -c \
  "select application_name, state, sync_state, replay_lag from pg_stat_replication"
```

There has to be one line per replica, each with the state `streaming`.

## Connections

An instance accepts up to 300 connections. Each one costs memory, so the number is chosen
to fit the memory limit of the pod. Every additional Airflow or backend pod uses some
more, which matters when the [number of replicas
grows](../adding-a-node/workloads.md#one-copy-per-node). Count the current ones with:

```bash
kubectl exec -n storage "$PRIMARY" -c postgres -- psql -c \
  "select datname, count(*) from pg_stat_activity group by 1 order by 2 desc"
```

Clients can connect with or without TLS. The operator creates the certificates and renews
them.

## The full file

??? example "manifests/03-database/postgres-cnpg.yaml"

    ```yaml
    --8<-- "manifests/03-database/postgres-cnpg.yaml"
    ```
