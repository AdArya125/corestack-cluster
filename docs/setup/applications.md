# Applications

This page starts the applications in the order in which they need each other. They find
their files on CephFS, their records in PostgreSQL, and each other by name.

The helper `pw` comes from the page [Database](database.md#2-create-the-passwords), and
`$CODE` from [Registry and images](registry-and-images.md#3-get-the-code-of-the-backend).
Set them again in a new terminal.

## 1. RabbitMQ

```bash
kubectl apply -f 04-rabbitmq/rabbitmq.yaml
kubectl rollout status deployment/rabbitmq -n corestack
```

## 2. GeoServer

Choose a password for its administrator, and fill it in everywhere at once. The backend
needs the same one:

```bash
GSPASS=$(openssl rand -hex 16)
fill GEOSERVER_PASSWORD "$GSPASS"
fill GEOSERVER_BASIC_AUTH "$(printf 'admin:%s' "$GSPASS" | base64 -w0)"
unset GSPASS

kubectl apply -f 07-geoserver/geoserver.yaml
kubectl rollout status deployment/geoserver -n corestack
```

On the first start, GeoServer fills its empty data folder. The password is now in the
files in `~/cluster`. Keep this folder readable only for yourself:

```bash
chmod -R go-rwx ~/cluster
```

## 3. Settings of the backend

The backend reads most of its settings from the file `nrm_app/.env` in the code folder. It
comes with a template:

```bash
cp $CODE/installation/docker/env.template $CODE/nrm_app/.env
chmod 600 $CODE/nrm_app/.env
```

The template is made for Docker Compose, where the services have other names. Change these
lines:

| Setting | Value here | Why |
|---|---|---|
| `SECRET_KEY` | a new random text, for example from `openssl rand -hex 32` | protects the logins |
| `DEBUG` | `False` | with `True`, errors show internal details |
| `DB_NAME`, `DB_USER` | `corestack_db`, `corestack_admin` | as in the database |
| `DB_PASSWORD` | the output of `pw corestack-admin` | |
| `DB_HOST` | `127.0.0.1` | each pod forwards this to [the primary](../architecture/backend.md#startup) |
| `CELERY_BROKER_URL` | `amqp://guest:guest@rabbitmq.corestack.svc.cluster.local:5672//` | the cluster uses RabbitMQ, not Redis |
| `CELERY_RESULT_BACKEND` | remove the line | the same reason |
| every path that begins with `/app` | begin it with `/core-stack-backend` | there the code is mounted |

The settings that are also in the manifests, such as the address of GeoServer, can stay as
they are. The manifests win.

The other lines are logins for external services. What they are for is described in the
[installation
guide](https://github.com/core-stack-org/core-stack-backend/blob/main/installation/INSTALLATION.md)
of the backend. A line must not be missing, even if it stays empty.

**Google Earth Engine.** Fill in the project and the bucket, and create the key with which
the backend protects stored logins:

```bash
fill GEE_PROJECT <project>
fill GCS_BUCKET <bucket>
fill FERNET_KEY "$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
```

!!! warning "Keep the `FERNET_KEY`"

    Without it, the stored Earth Engine logins cannot be read any more. Save it in a safe
    place outside of the cluster, and never change it.

## 4. Backend

```bash
kubectl apply -f 05-backend/api.yaml -f 05-backend/worker.yaml
kubectl rollout status deployment/corestack-backend-api -n corestack
```

The first start takes some minutes, because each node has to download the large image. If
the pods do not become ready because the tables are still missing, go on with the next
command as soon as one of them is `Running`.

Create the tables and the first user. The installer of the backend does both:

```bash
read -rp 'Name of the first user: ' BUSER
read -rsp 'Password: ' BPASS; echo

kubectl exec -i -n corestack deploy/corestack-backend-api -- env \
  DJANGO_SUPERUSER_USERNAME="$BUSER" DJANGO_SUPERUSER_PASSWORD="$BPASS" \
  PATH=/opt/conda/envs/corestackenv/bin:/usr/local/bin:/usr/bin:/bin \
  bash /core-stack-backend/installation/docker/database-init.sh
```

Prepare GeoServer for the layers. This creates the workspaces and styles that the backend
expects:

```bash
kubectl exec -i -n corestack deploy/corestack-backend-api -- env \
  STYLES_DIR=/core-stack-backend/installation/geoserver/styles \
  PATH=/opt/conda/envs/corestackenv/bin:/usr/local/bin:/usr/bin:/bin \
  bash /core-stack-backend/installation/docker/geoserver-init.sh
```

Restart the worker, so that it starts with the finished database:

```bash
kubectl rollout restart deployment/corestack-backend-worker -n corestack
```

The backend also needs base data and an Earth Engine login before it can compute layers.
This is described in its installation guide. [Data the backend
expects](../architecture/backend.md#data-the-backend-expects) lists what is easily
forgotten.

## 5. Airflow

Airflow calls the backend with a token. Log in as the user from above, and store the token
directly in the Secret of Airflow, together with the login for the database:

```bash
TOKEN=$(printf '{"username":"%s","password":"%s"}' "$BUSER" "$BPASS" \
  | kubectl exec -i -n corestack deploy/corestack-backend-api -- \
      curl -s --noproxy '*' -H 'Content-Type: application/json' -d @- \
      http://localhost:8000/api/v1/auth/login/ \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["access"])')

DSN="postgresql://airflow:$(pw airflow)@postgres-ha-rw.storage.svc.cluster.local:5432/airflow"

kubectl create secret generic airflow-credentials -n corestack \
  --from-literal=postgres-password="$(pw airflow)" \
  --from-literal=sql-alchemy-conn="$DSN" \
  --from-literal=probe-dsn="$DSN" \
  --from-literal=admin-password="$(openssl rand -hex 16)" \
  --from-literal=auth-token="$TOKEN"

kubectl create secret generic stacd-db-credentials -n corestack --from-literal=stacd-db-conn=\
"postgresql+psycopg2://stacd:$(pw stacd)@postgres-ha-rw.storage.svc.cluster.local:5432/stacd_catalog"

unset TOKEN DSN BUSER BPASS
```

Start the scheduler and the webserver together. The webserver only becomes ready when a
scheduler is working:

```bash
kubectl apply -f 06-airflow/
kubectl rollout status deployment/airflow-scheduler -n corestack
kubectl rollout status deployment/airflow-webserver -n corestack
```

Airflow creates its tables by itself. The name of its administrator is `admin`, and this
shows the password:

```bash
kubectl get secret airflow-credentials -n corestack \
  -o jsonpath='{.data.admin-password}' | base64 -d; echo
```

The token is valid for 90 days. On this cluster, a [monthly
job](../architecture/token-rotation.md) renews it. Its manifest is not in this repository.
Without such a job, the token has to be replaced by hand before it expires.

## 6. Routes

```bash
kubectl apply -f 08-ingress-nginx/routes.yaml
kubectl get ingress -A
```

The file also has the routes of Grafana and the Ceph dashboard. They answer with 503 until
the [next page](monitoring-and-backup.md) is done.

## Check

```bash
kubectl get pods -n corestack -o wide       # all ready, the copies on different nodes
```

Ask for every application through every node:

```bash
for path in airflow/health geoserver/web/ stac/ stacd/; do
  curl --noproxy '*' -s -o /dev/null -w "$path %{http_code}\n" http://192.168.100.<N>/$path
done
```

`200` and `302` are good. Other answers are explained under [Status
codes](../integration/checklist.md#status-codes).

Then open `http://<PUBLIC_HOST>/airflow` in a browser and log in.

**The backend answers inside the cluster.** It has no route of its own:

```bash
kubectl exec -n corestack deploy/airflow-scheduler -- \
  curl -s --noproxy '*' -o /dev/null -w '%{http_code}\n' http://corestack-api-service/
```
