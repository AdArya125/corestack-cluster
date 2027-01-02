# Backend

The backend is the upstream
[core-stack-backend](https://github.com/core-stack-org/core-stack-backend), a
Django application. It computes map layers with Google Earth Engine, stores the
results in Earth Engine assets and Google Cloud Storage, and publishes them to
GeoServer. Airflow's DAGs call its API to run each step.

It runs as two Deployments from the same image, plus RabbitMQ:

| | API | Worker |
|---|---|---|
| Runs | gunicorn, 8 workers, port 8000 | Celery, queue `nrm` |
| Replicas | 3, one per node | 3, one per node |
| Reached through | `corestack-api-service` (ports 80 and 8000) | RabbitMQ |
| Manifest | [`05-backend/api.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/api.yaml) | [`05-backend/worker.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/worker.yaml) |

The API has no ingress route. Airflow and other pods call it inside the cluster,
either through `corestack-api-service` or through the [load
balancer](load-balancer.md).

## Layers are computed in the API

`LAYER_GENERATION_SYNC_MODE` is `True`, so a layer request is computed inside
the gunicorn worker that received it rather than queued for Celery. That is why
the API runs 8 gunicorn workers per pod: with one, a single long request, such
as one waiting on Earth Engine, would block every other request sent to that
pod. The request timeout is about two hours (`--timeout 7300`).

Each idle gunicorn worker uses about 0.5 GiB, and one heavy request has been
measured at up to 3.8 GiB. The Celery workers are mostly idle in this mode.

## The code comes from CephFS

The image holds the Python environment, not the code that runs. The code lives
in the `corestack_code` folder of the `stacd-data` volume on CephFS, mounted at
`/core-stack-backend` in every pod, together with the settings file
`nrm_app/.env`. All six pods run the same copy.

- The API runs gunicorn with `--reload --reload-engine poll`, so it picks up a
  changed file without a restart. Polling is needed because file-change events
  are not delivered across clients of a network filesystem.
- The worker has no reload. Restart it after changing the code:
  `kubectl rollout restart deployment/corestack-backend-worker -n corestack`.
- The worker sets `workingDir: /core-stack-backend`. The image's own working
  directory, `/app`, holds an older copy of the code from the image build, and
  Celery imports from the working directory first.

## Startup

Each pod's startup command:

1. installs `socat` through the HTTP proxy;
2. forwards `localhost:5432` to the Postgres primary
   (`postgres-ha-rw.storage.svc.cluster.local`). The backend's `DB_HOST`
   defaults to `127.0.0.1` and is not set, so it connects to localhost;
3. links `/var/tmp/core-stack-data` to the `data` folder on the code volume;
4. starts gunicorn (API) or Celery (worker) from the CephFS code.

## The image

The image is built from the upstream Dockerfile at a fixed commit, from a clean
`git archive` so that nothing untracked in the working copy ends up in it. One
small layer is added on top
([`Dockerfile.geopandas1`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/05-backend/image/Dockerfile.geopandas1)):
upstream pins geopandas 0.14, but the code calls `GeoDataFrame.union_all()`,
which needs geopandas 1.0 or later.

The result is pushed to the cluster's own [registry](registry.md) with a tag
made of the commit and the patch, for example `fd6672b7-gpd114`. Tags are never
reused and `latest` is never used, so every node runs exactly the same image.

## Configuration

Set in the manifests:

| Variable | Purpose |
|---|---|
| `LAYER_GENERATION_SYNC_MODE` | compute layers in the API request (see above) |
| `GEOSERVER_URL`, `GEOSERVER_USERNAME`, `GEOSERVER_PASSWORD` | where and how layers are published; must match [GeoServer](geoserver.md)'s admin login |
| `GEE_DEFAULT_ACCOUNT_ID`, `GEE_HELPER_ACCOUNT_ID` | which stored Earth Engine service account to use (rows in the backend's database) |
| `GEE_STORAGE_PROJECT`, `GCS_BUCKET_NAME` | Earth Engine project and Cloud Storage bucket for outputs |
| `FERNET_KEY` | key that encrypts the stored Earth Engine credentials. It must never change, or the stored credentials can no longer be read. |
| `CELERY_BROKER_URL` (worker) | RabbitMQ address |
| `http_proxy`, `NO_PROXY`, ... | outbound proxy, and the cluster ranges that bypass it |

Everything else, including the database credentials, is in `nrm_app/.env` on
the code volume.

## Data the backend expects

- Some modules look up datasets by name in the `computing_dataset` table.
  Upstream ships no fixture for these rows, so a new database needs them loaded
  before those pipelines can run.
- Layer mappings are loaded with upstream's `manage.py load_layer_mappings`.

## RabbitMQ

RabbitMQ (`rabbitmq:3.13-alpine`) is the Celery broker: one pod, no persistent
storage, since the queue only holds tasks in flight. It uses RabbitMQ's default
`guest` account, and the worker's `CELERY_BROKER_URL` matches it.
[`04-rabbitmq/rabbitmq.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/04-rabbitmq/rabbitmq.yaml)
