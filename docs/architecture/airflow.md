# Airflow

Airflow 2.10.4 runs the pipelines. The image,
`aditya671/corestack-stacd-airflow:k8s`, bundles Airflow with STACD: an Airflow
plugin and tools that turn a YAML description of a pipeline into a DAG, record
what each run produces in a catalog, and publish that catalog as
[STAC](https://stacspec.org/) with two browser apps.

| | Webserver | Scheduler |
|---|---|---|
| Replicas | 3, one per node | 3, one per node |
| Serves | Airflow UI, STACD browser, STAC browser, catalog | runs the DAGs |
| Manifest | [`06-airflow/webserver.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/webserver.yaml) | [`06-airflow/scheduler.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/scheduler.yaml) |

Both use `LocalExecutor` and share their settings through the ConfigMap in
[`06-airflow/config.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/06-airflow/config.yaml).
The `:k8s` tag is reused for every rebuild, so both pull with
`imagePullPolicy: Always`.

## Webserver

Each webserver pod runs four servers, all behind `airflow-service`:

| Port | Server | Route |
|---|---|---|
| 8080 | Airflow UI | `/airflow` |
| 8081 | STACD browser (static files) | `/stacd` |
| 8082 | STAC browser (static files) | `/stac`, and `/js`, `/css`, `/img` |
| 8002 | STAC catalog server | `/catalog` |

At startup it runs `airflow db migrate`, merges the two browsers' asset folders,
writes each browser's `config.js`, and starts the browser and catalog servers.
A background step then creates the `admin` user and the STACD roles, stores the
backend token as the Airflow Variable `CORESTACK_AUTH_TOKEN`, and syncs DAG
permissions. The [Ingress](ingress.md) page explains the asset merge and the
`config.js` injection.

The webserver only reports ready once a scheduler has written a heartbeat to
the Airflow database in the last 30 seconds, so the UI is only served while
something can actually run the DAGs.

## Scheduler

With `LocalExecutor`, each task runs as a subprocess of the scheduler that
picked it up, so the schedulers are where the work happens. Several schedulers
can run at once because they coordinate through row locks in the Airflow
database. The concurrency limits:

| Setting | Value | Applies to |
|---|---|---|
| `AIRFLOW__CORE__PARALLELISM` | 64 | running tasks, per scheduler |
| `AIRFLOW__CORE__MAX_ACTIVE_TASKS_PER_DAG` | 32 | running tasks of one DAG |
| `AIRFLOW__CORE__MAX_ACTIVE_RUNS_PER_DAG` | 24 | active runs of one DAG |

These limits, not the replica count, decide how much runs at once. Each
scheduler pod is allowed 4 GiB and one CPU for that reason.

- **Restart on database loss.** A scheduler exits when its database connection
  drops, for example during a Postgres failover. With
  `AIRFLOW_SCHEDULER_AUTO_RESPAWN=true`, the startup script restarts it within
  about five seconds instead of leaving the pod to Kubernetes' crash-loop
  back-off.
- **Health checks** look for the pod's own heartbeat in the Airflow database:
  readiness within 30 seconds, liveness within 60.
- **A PodDisruptionBudget** keeps at least one scheduler running while nodes
  are drained.

## Storage and databases

Everything the pods share is on the `stacd-data` CephFS volume:

| Folder on the volume | Mounted at | Holds |
|---|---|---|
| `airflow_dags` | `/opt/airflow/dags` | the DAG files |
| `airflow_logs` | `/opt/airflow/logs` | task logs, so any webserver can show the log of a task run by any scheduler |
| `stacd_catalog_data` | `/opt/airflow/stacd_catalog` | the STAC catalog files |
| `airflow_db` | `/opt/airflow/airflow_db_mount` | an older SQLite copy of the STACD catalog |

Two databases on the CloudNativePG cluster:

- `airflow`: Airflow's metadata (DAG runs, task state, users).
- `stacd_catalog`: the STACD catalog, used through `STACD_DB_CONN`. Every pod
  reads and writes the same catalog.

Connection strings and the admin password come from the Secrets
`airflow-credentials` and `stacd-db-credentials`.

## Adding a pipeline

A pipeline is uploaded as YAML through the STACD admin page in the Airflow UI.
STACD generates the DAG file into `airflow_dags`. The schedulers rescan that
folder every 15 seconds (`AIRFLOW__SCHEDULER__DAG_DIR_LIST_INTERVAL`), down
from Airflow's default of 300, so a new upload appears within a few seconds.

DAG tasks call the backend API with the bearer token in `CORESTACK_AUTH_TOKEN`.
A monthly job keeps that token valid; see [Token rotation](token-rotation.md).

## Alternatives we tested

**One `airflow standalone` pod.** Airflow first ran as a single webserver pod
started with `airflow standalone`, which also starts a scheduler inside the same
container. The separate scheduler Deployment existed but had 0 replicas, so one
pod was a single point of failure for both the UI and every DAG run. It was
split into the webserver and scheduler Deployments described above.

**The STACD catalog in SQLite.** STACD keeps its catalog in a SQLite file by
default, and each pod copied that file at startup and then wrote to its own
copy. With more than one replica, the copies drifted apart. Moving the catalog
to the `stacd_catalog` database on Postgres is what made it possible to run
three of each.
