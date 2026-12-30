# Restoring a database

The replicas protect against a broken node, not against a mistake: a wrong `DELETE`
reaches them within milliseconds. For that there are the dumps of the [nightly
backup](../architecture/backups.md). This page brings a database back from one of them.

A dump holds the state at about 03:30 IST of its day. Everything written after that is lost if
the whole database is replaced. So the dump is always restored **next to** the live
database first. Then it can be inspected, and it is still possible to take only what is
missing.

The commands run on a node that has `kubectl` and mounts CephFS. Set these once in the
terminal:

```bash
DATE=<YYYY-MM-DD>
DB=<database>            # for example grafana
OWNER=<role>             # the owner of that database

PRIMARY=$(kubectl get pods -n storage -o name \
  -l cnpg.io/cluster=postgres-ha,cnpg.io/instanceRole=primary)
in_pod() { kubectl exec -i -n storage "$PRIMARY" -c postgres -- "$@"; }
```

`in_pod` runs a command inside the pod of the primary, as the superuser `postgres`. The
owners are listed under [Databases and roles](index.md#databases-and-roles).

## 1. Choose a dump

There is one folder per day, with one file per database. How far back they go is described
under [What is kept](../architecture/backups.md#what-is-kept).

```bash
ls /mnt/cephfs-hdd/backups/postgres/
ls -l /mnt/cephfs-hdd/backups/postgres/$DATE/
```

If a mistake was noticed late, the newest dump already contains it. Choose the last day
before it happened.

## 2. Copy it into the pod

```bash
in_pod sh -c 'cat > /var/lib/postgresql/data/restore.dump' \
  < /mnt/cephfs-hdd/backups/postgres/$DATE/$DB.dump
```

Check that it is complete and readable. This prints the number of tables in it:

```bash
in_pod pg_restore --list /var/lib/postgresql/data/restore.dump </dev/null \
  | grep -c 'TABLE DATA'
```

## 3. Restore it next to the live database

This does not touch the live database, and the applications keep running:

```bash
in_pod createdb -O "$OWNER" "${DB}_restore" </dev/null
in_pod pg_restore --exit-on-error -d "${DB}_restore" \
  /var/lib/postgresql/data/restore.dump </dev/null
in_pod vacuumdb --analyze-only "${DB}_restore" </dev/null
```

`pg_restore` prints nothing when all went well. With `--exit-on-error` it stops at the
first problem instead of going on with an incomplete database.

## 4. Look at it

Compare some tables with the live database, for example:

```bash
for d in "$DB" "${DB}_restore"; do
  in_pod psql -d "$d" -c 'select count(*) from <table>' </dev/null
done
```

Then decide:

- **Only some rows or one table are missing:** go on with step 5.
- **The whole database has to go back to that day:** go on with step 6.

## 5. Take back single rows

Copy the rows from the restored database into the live one. Write the condition so that it
matches only the missing rows:

```bash
in_pod psql -d "${DB}_restore" \
  -c "copy (select * from <table> where <condition>) to stdout" </dev/null > rows.txt

wc -l rows.txt          # is this the expected number?

in_pod psql -d "$DB" -c "copy <table> from stdin" < rows.txt
```

If one of the rows still exists, nothing is copied and an error is shown. If other tables
refer to the rows, copy the rows that are referred to first. Then go to step 7.

## 6. Replace the whole database

**Stop the applications that use it.** Note the number of replicas first, to set the same
number again afterwards:

| Database | Stop |
|---|---|
| `corestack_db` | `corestack-backend-api` and `corestack-backend-worker` in `corestack` |
| `airflow` | `airflow-webserver` and `airflow-scheduler` in `corestack` |
| `stacd_catalog` | `airflow-webserver` and `airflow-scheduler` in `corestack` |
| `grafana` | `monitoring-grafana` in `monitoring` |

```bash
kubectl get deploy -n <namespace>
kubectl scale deploy <name> <name> -n <namespace> --replicas=0
```

Wait until nothing is connected any more. This has to print `0`:

```bash
in_pod psql -At -c \
  "select count(*) from pg_stat_activity where datname = '$DB'" </dev/null
```

**Swap the two databases.** The old one is only renamed, so it is still there if something
is wrong:

```bash
in_pod psql -d postgres -1 \
  -c "alter database \"$DB\" rename to \"${DB}_old\"" \
  -c "alter database \"${DB}_restore\" rename to \"$DB\"" </dev/null
```

`-1` makes sure that either both names change or none.

**Start the applications again** and check that they work:

```bash
kubectl scale deploy <name> <name> -n <namespace> --replicas=<number>
kubectl get pods -n <namespace>
```

To go back, stop them again and swap the names the other way round.

The files on CephFS are backed up in the same night as the databases. If they have to
match the restored database, for example the STAC catalog and `stacd_catalog`, restore
them from [the snapshot of the same date](../architecture/backups.md#restoring).

## 7. Clean up

Remove the dump from the pod, because it takes up space on the database volume:

```bash
in_pod rm /var/lib/postgresql/data/restore.dump </dev/null
```

When everything has worked for some days, delete the databases that are no longer needed:

```bash
in_pod psql -l </dev/null                    # which ones are there
in_pod dropdb "${DB}_restore" </dev/null     # after step 5
in_pod dropdb "${DB}_old" </dev/null         # after step 6
```

## If all instances are lost

1. Make sure that the password Secrets exist in the `storage` namespace. The dumps do not
   contain passwords.
2. Apply [`03-database/postgres-cnpg.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/03-database/postgres-cnpg.yaml).
   The operator creates a new cluster with all roles and empty databases.
3. Stop the applications as in step 6, so that they do not write into the empty databases.
4. For each database, do step 2, and restore directly into it:

    ```bash
    in_pod pg_restore --exit-on-error -d "$DB" \
      /var/lib/postgresql/data/restore.dump </dev/null
    ```

5. Start the applications again.

## Practising

Steps 1 to 4 do not change anything that is in use, so they can be practised at any time.
Do this now and then with one of the databases. It shows that the dumps can really be
restored, and how long it takes. Finish with step 7.
