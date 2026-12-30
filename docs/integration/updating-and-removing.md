# Updating and removing

## A new version

1. [Build and push](preparing-the-image.md#building-it) the image with a new tag.
2. Change the tag in the manifest and commit it.
3. Look at the difference and apply it:

    ```bash
    kubectl diff -f <service>.yaml
    kubectl apply -f <service>.yaml
    kubectl rollout status deployment/<service> -n <namespace>
    ```

Kubernetes starts a pod with the new version, waits until it is ready, and only then stops
an old one. If the new version never becomes ready, the old pods go on working, and
`rollout status` reports an error after ten minutes.

This only works with a [readiness check](deploying-a-backend.md#health-checks). Without
one, a pod counts as ready as soon as its process has started.

**Changes to the database.** For a moment the old and the new version run at the same time
and use the same tables. So a change must also work with the old version. Add a new column
first, and remove an old one only with the next update. Before a large change, take a dump
of the database.

## Going back

```bash
kubectl rollout undo deployment/<service> -n <namespace>
kubectl rollout status deployment/<service> -n <namespace>
```

This brings back the previous version at once. Then set the old tag in the manifest too,
or the next `kubectl apply` installs the broken version again. Changes to the database are
not undone by this.

## Changing settings

A setting in the manifest is changed like a new version: edit, `diff`, `apply`. The pods
are replaced one after another.

After a change to a Secret or ConfigMap, nothing happens by itself. Pods that read it as
environment variables have to be restarted:

```bash
kubectl rollout restart deployment/<service> -n <namespace>
```

Do not change the running objects with `kubectl edit`. The next `kubectl apply` of the
manifest can undo it, and nobody finds the change in the repository.

## Removing a service

The order matters: first the way in, then the service, then the data. Make sure that
nothing else uses it.

**1. The route.** Delete the block from `routes.yaml`, and the Ingress from the cluster.
`kubectl apply` does not delete what is missing in a file:

```bash
kubectl delete ingress <service>-ingress -n <namespace>
```

**2. The service itself:**

```bash
kubectl delete -f <service>.yaml
```

!!! warning "Check what is in the file first"

    `kubectl delete -f` deletes everything the file contains. If the claim of a
    `local-path` volume is in it, the data is gone at once.

**3. The files.** With `cephfs`, `cephfs-hdd` and `local-path-retain`, the data stays
after the claim is deleted. Wait until it is certain that nobody needs it. For the two
CephFS classes, note the name of the folder, then remove the volume and the folder. The
last command runs on the [Ceph admin
host](../storage/building.md#4-add-the-other-machines), and **it cannot be undone**:

```bash
PV=$(kubectl get pvc <service>-data -n <namespace> -o jsonpath='{.spec.volumeName}')
kubectl get pv "$PV" -o jsonpath='{.spec.csi.volumeAttributes.subvolumeName}{"\n"}'

kubectl delete pvc <service>-data -n <namespace>
kubectl delete pv "$PV"
ceph fs subvolume rm <file system> <subvolumeName> csi
```

`<file system>` is `cephfs` or `cephfs-hdd`, the same as the StorageClass.

**4. The database.** Take a last dump, and take the name out of `DBS` in the [backup
job](../architecture/backups.md), or the backup fails every night because it does not find
the database. Then set `ensure: absent` for the `Database` object in
[`03-database/postgres-cnpg.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/03-database/postgres-cnpg.yaml)
and apply it. When the database is gone, do the same for the role. Deleting only the
`Database` object leaves the database itself in place.

**5. What is left:** the Secrets in `<namespace>` and in `storage`, the ServiceMonitor,
alerts and dashboard. If the service had its own namespace and nothing else is in it,
delete the namespace:

```bash
kubectl get all,pvc,secret,configmap,ingress -n <namespace>
kubectl delete namespace <namespace>
```

Last, remove its folder from the repository.
