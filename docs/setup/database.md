# Database

One PostgreSQL cluster holds all databases. An operator runs it, and the manifest
describes it. What it does is explained in the section [Database](../database/index.md).

## 1. Install the operator

```bash
kubectl apply --server-side -f \
  https://raw.githubusercontent.com/cloudnative-pg/cloudnative-pg/release-1.30/releases/cnpg-1.30.1.yaml
kubectl rollout status deployment/cnpg-controller-manager -n cnpg-system
```

`--server-side` is needed, because some of the definitions are too large for a normal
`apply`.

## 2. Create the passwords

Each role gets a password in a Secret in the namespace `storage`. Nobody has to know them:

```bash
for role in juicefs corestack_admin airflow stacd grafana backup; do
  kubectl create secret generic "pg-${role//_/-}-credentials" -n storage \
    --type=kubernetes.io/basic-auth \
    --from-literal=username="$role" \
    --from-literal=password="$(openssl rand -hex 24)"
  kubectl label secret "pg-${role//_/-}-credentials" -n storage cnpg.io/reload=true
done
```

`juicefs` belongs to a storage system that is not used any more. It is in the manifest
because every cluster needs a first database, and the name cannot be changed later. In a
new cluster it can have another name. Then change it everywhere in the manifest and in
this command.

The applications need some of these passwords as well. This small helper reads one of
them, and the next pages use it. It does not print anything by itself:

```bash
pw() { kubectl get secret "pg-$1-credentials" -n storage \
  -o jsonpath='{.data.password}' | base64 -d; }
```

## 3. Create the cluster

First set `imageName` in the file to a [complete
version](../database/failover-and-maintenance.md#updating-postgresql), such as
`postgresql:16.15`, so that all instances run the same one. Then apply it:

```bash
kubectl apply -f 03-database/postgres-cnpg.yaml
kubectl get cluster -n storage -w          # Ctrl+C when it is healthy
```

The operator starts one instance first, and then copies it to the others. This takes a few
minutes.

## Check

```bash
kubectl get cluster -n storage             # READY equals INSTANCES
kubectl get pods -n storage -o wide        # three instances on different nodes
kubectl get database -n storage            # APPLIED is true for all four
```

**The roles have their passwords.** This list has to contain all six:

```bash
kubectl get cluster postgres-ha -n storage \
  -o jsonpath='{.status.managedRolesStatus.byStatus}{"\n"}'
```

**The replicas follow the primary.** There have to be two lines with `streaming`:

```bash
PRIMARY=$(kubectl get pods -n storage -o name \
  -l cnpg.io/cluster=postgres-ha,cnpg.io/instanceRole=primary)
kubectl exec -n storage "$PRIMARY" -c postgres -- psql -c \
  "select application_name, state from pg_stat_replication"
```

**A failover works.** Now is the best time to try it, because nothing uses the database
yet. Delete the primary, and watch another instance take over:

```bash
kubectl delete -n storage "$PRIMARY"
kubectl get pods -n storage -l cnpg.io/cluster=postgres-ha -L cnpg.io/instanceRole -w
```

It can take [a few
minutes](../database/failover-and-maintenance.md#when-an-instance-fails).
