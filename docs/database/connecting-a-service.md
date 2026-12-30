# Connecting a new service

A new service gets its own database and its own role on the existing PostgreSQL cluster.
It does not need a PostgreSQL pod of its own. This page uses `<service>` for the name of
the role and `<database>` for the name of the database. They can be the same.

The service must be able to use PostgreSQL and take its connection settings from the
environment.

## 1. Create the password

The password is kept in a Secret in the `storage` namespace, where the operator reads it:

```bash
PASS=$(openssl rand -hex 24)

kubectl create secret generic pg-<service>-credentials -n storage \
  --type=kubernetes.io/basic-auth \
  --from-literal=username=<service> --from-literal=password="$PASS"

kubectl label secret pg-<service>-credentials -n storage cnpg.io/reload=true
```

Use a hexadecimal password as shown. Other random passwords can contain characters such as
`/` or `+`, which break the connection address in step 4. The label tells the operator to
react to later changes of the Secret.

Keep the terminal open. `$PASS` is needed again in step 4.

## 2. Declare the role and the database

Add both to
[`03-database/postgres-cnpg.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/03-database/postgres-cnpg.yaml).
The role goes into the list under `managed.roles` of the `Cluster` object:

```yaml
      - name: <service>
        ensure: present
        login: true
        createdb: false
        passwordSecret:
          name: pg-<service>-credentials
```

The database is a new object at the end of the file:

```yaml
---
apiVersion: postgresql.cnpg.io/v1
kind: Database
metadata:
  name: <service>-db        # lower case letters, digits and hyphens
  namespace: storage
spec:
  name: <database>
  owner: <service>
  cluster:
    name: postgres-ha
```

Look at the difference first. It must only add lines:

```bash
kubectl diff -f postgres-cnpg.yaml
kubectl apply -f postgres-cnpg.yaml
```

The running instances are not restarted by this.

## 3. Check that they exist

```bash
kubectl get database -n storage
kubectl get cluster postgres-ha -n storage \
  -o jsonpath='{.status.managedRolesStatus.byStatus}{"\n"}'
```

The new database has to show `true` under `APPLIED`, and the new role has to be in the
list `reconciled`.

## 4. Give the service its connection

A pod can only read Secrets of its own namespace, so the service needs a second Secret
there:

```bash
kubectl create secret generic <service>-db -n <namespace> \
  --from-literal=DATABASE_URL="postgresql://<service>:$PASS@postgres-ha-rw.storage.svc.cluster.local:5432/<database>"

unset PASS
```

In the Deployment of the service, pass it on as an environment variable:

```yaml
          env:
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef:
                  name: <service>-db
                  key: DATABASE_URL
```

Never write the address with the password into a manifest. In the repository, only an
example file with placeholders belongs under
[`manifests/secrets/`](https://github.com/AdArya125/corestack-cluster/tree/main/manifests/secrets).

## 5. Test the login

This pod logs in the way the service will, prints its role and database, and ends:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: db-test
  namespace: <namespace>
spec:
  restartPolicy: Never
  containers:
    - name: db-test
      image: postgres:16
      command: ["sh", "-c", "psql \"$DATABASE_URL\" -c 'select current_user, current_database()'"]
      env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef: {name: <service>-db, key: DATABASE_URL}
```

```bash
kubectl apply -f db-test.yaml
kubectl logs -n <namespace> db-test
kubectl delete -f db-test.yaml
```

## 6. Add the database to the backup

!!! warning "A new database is not backed up by itself"

    The nightly job dumps the databases in a fixed list.

Add `<database>` to `DBS` in
[`10-ops/backup/cronjob.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/10-ops/backup/cronjob.yaml)
and apply the file:

```bash
DBS="corestack_db stacd_catalog airflow grafana <database>"
```

The `backup` role can already read every database. The next morning, check that the dump
is there: `postgres/<date>/<database>.dump` in the [backup
folder](../architecture/backups.md#what-is-kept).

## What the service has to handle

- **Losing the connection.** When another instance becomes the primary, every open
  connection breaks, and new ones can fail for a few minutes. The service has to connect
  again by itself instead of stopping for good.
- **Silent connections.** A connection that is idle for a long time can be dropped by the
  network without either side noticing, and the service then hangs on it. TCP keepalives
  prevent this. For clients based on `libpq`, such as `psycopg2`, add them to the address:
  `?keepalives=1&keepalives_idle=30&keepalives_interval=10&keepalives_count=5`.
- **The number of connections.** All services share the [300
  connections](index.md#connections) of an instance. Use a connection pool with an upper
  limit, and count it for every pod of the service.
- **Reading from replicas.** `postgres-ha-ro` takes load off the primary, but can be a
  moment behind. Do not use it to read something that was only just written.

## Extensions

PostgreSQL extensions are declared in the `Database` object, and the operator installs
them. The role of the service is not a superuser and could install only some of them
itself.

```yaml
spec:
  extensions:
    - name: pg_trgm
```

This works for extensions that are part of the PostgreSQL image. This shows which ones
are, with `$PRIMARY` set as on the [main page](index.md#databases-and-roles):

```bash
kubectl exec -n storage "$PRIMARY" -c postgres -- psql -c \
  "select name from pg_available_extensions order by 1"
```

PostGIS is not among them. It needs a different image for the whole cluster.

## Bringing existing data

**From another PostgreSQL,** dump the old database and restore it as the new role, so that
the role owns everything:

```bash
pg_dump -Fc --no-owner --no-privileges -f old.dump "<old connection address>"
pg_restore --no-owner --no-privileges -d "<new connection address>" old.dump
```

**From SQLite or by copying rows,** the counters behind automatic ids stay at 1, although
the table already has rows. Reading works, and so does comparing the number of rows, but
the next insert fails with a duplicate key. Set the counter of every such table after the
copy:

```sql
select setval(pg_get_serial_sequence('<table>', '<id column>'),
              (select max(<id column>) from <table>));
```

Compare the exact number of rows of each table with `select count(*)`. Stop the service
while the data is copied, or rows written in the meantime are missing.

## Changing the password

Change it in both places, the database first:

1. Update `pg-<service>-credentials` in `storage`. The operator sets the new password in
   the database.
2. Update `<service>-db` in the namespace of the service.
3. Restart the service. Environment variables are only read when a pod starts.

Between the first and the last step, the service keeps its open connections but cannot
open new ones, so do this at a quiet time.
