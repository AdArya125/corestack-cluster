# Passwords and certificates

Most passwords are stored twice: where they are checked, and where they are used. Both
have to be changed, and the programs that use them have to be restarted, because they read
a password only when they start.

## Where each one is

| Login or key | Checked by | Stored in | How to change it |
|---|---|---|---|
| Airflow, user `admin` | Airflow | Secret `airflow-credentials`, `admin-password` | [below](#airflow) |
| Grafana, user `admin` | Grafana | its database, and the Secret `grafana-admin-credentials` | [below](#grafana) |
| GeoServer, user `admin` | GeoServer | the manifests of GeoServer and the backend | [below](#geoserver) |
| roles of PostgreSQL | PostgreSQL | a Secret in `storage`, and one where the application runs | [Changing the password](../database/connecting-a-service.md#changing-the-password) |
| container registry | registry | Secret `registry-htpasswd`, and a pull Secret in each namespace | [below](#container-registry) |
| token of Airflow for the backend | backend | Secret `airflow-credentials`, `auth-token` | [Token rotation](../architecture/token-rotation.md#if-it-breaks) |
| Ceph dashboard, user `admin` | Ceph | Ceph | [below](#ceph) |
| key of the CephFS driver | Ceph | Secret `csi-cephfs-secret` | [below](#ceph) |
| `FERNET_KEY` of the backend | | the manifests of the backend | **never change it.** The stored Earth Engine logins could not be read any more |

To see a value from a Secret:

```bash
kubectl get secret <secret> -n <namespace> -o jsonpath='{.data.<key>}' | base64 -d; echo
```

A good new password comes from `openssl rand -hex 16`. Letters and digits only avoid
problems in addresses and scripts.

## Changing one value in a Secret

This is used several times below. It asks for the value, so that it does not end up in the
history of the terminal:

```bash
set_secret() {   # namespace, secret, key
  read -rsp "New value for $3: " V; echo
  kubectl patch secret "$2" -n "$1" --type merge \
    -p "{\"stringData\":{\"$3\":\"$V\"}}"
  unset V
}
```

## Airflow

The webserver sets the password of `admin` each time it starts:

```bash
set_secret corestack airflow-credentials admin-password
kubectl rollout restart deployment/airflow-webserver -n corestack
```

The page is away for a moment, because all webservers restart at once. Running pipelines
are not affected. Other users change their password in the Airflow page.

## Grafana

The Secret is only used when Grafana starts with an empty database. Later changes of it
have no effect. So change the password in Grafana, under the profile of the user, and then
store the same one in the Secret, so that it can be found again:

```bash
set_secret monitoring grafana-admin-credentials admin-password
```

## GeoServer

The password is in three manifests: `07-geoserver/geoserver.yaml`, `05-backend/api.yaml`
and `05-backend/worker.yaml`. In the first one it is also in the two health checks, as
`base64` of `admin:<password>`:

```bash
printf 'admin:%s' '<password>' | base64 -w0
```

Change all of them, and apply the three files. Until all pods have restarted, no layers
can be published. So do this when no pipeline is running.

## Container registry

Create a new login as described under
[Credentials](../architecture/registry.md#credentials), replace both Secrets, and restart
the registry:

```bash
kubectl create secret generic registry-htpasswd -n registry \
  --from-file=htpasswd --dry-run=client -o yaml | kubectl apply -f -
kubectl rollout restart deployment/registry -n registry
```

Every namespace that pulls images has its own pull Secret. This lists them:

```bash
kubectl get secret -A --field-selector type=kubernetes.io/dockerconfigjson
```

Running pods are not affected. A missing change only shows when a node has to pull an
image again.

## Ceph

**The dashboard.** The password is read from a file:

```bash
read -rsp 'New password: ' V; echo
printf '%s' "$V" > /tmp/pw; unset V
ceph dashboard ac-user-set-password admin -i /tmp/pw
rm /tmp/pw
```

**The key of the CephFS driver** cannot be exchanged in one step, because every mounted
volume uses it. Work with a second key for a while:

1. Create a new key with another name, such as `client.csi-new`, and with [the same
   rights](../storage/connecting.md#access-keys).
2. Put its name and key into the Secret `csi-cephfs-secret` in `ceph-csi-cephfs`. The
   Secret has four entries: `userID`, `userKey`, `adminID` and `adminKey`.
3. Drain the nodes one after the other, and restart them. Each one then mounts its volumes
   with the new key.
4. When all nodes are done, delete the old key with `ceph auth rm client.csi`. If a volume
   is still mounted with it, its pods lose access at once.

## Certificates of Kubernetes

They are valid for one year, and are renewed by every [update of
Kubernetes](updates.md#kubernetes). If there was none for a year, they expire, and
`kubectl` and the control plane stop working. The pods keep running.

See when they expire, on every control-plane node:

```bash
sudo kubeadm certs check-expiration
```

Without root, this shows the one of the API server:

```bash
echo | openssl s_client -connect 192.168.100.<N>:6443 2>/dev/null \
  | openssl x509 -noout -enddate
```

To renew them without an update, on each control-plane node, one after the other:

```bash
sudo kubeadm certs renew all
```

The running parts still have the old ones and must be restarted. They are started from
files in a folder, so moving the files away stops them, and moving them back starts them
again:

```bash
sudo mkdir /etc/kubernetes/stopped
sudo sh -c 'mv /etc/kubernetes/manifests/*.yaml /etc/kubernetes/stopped/'
sleep 30
sudo sh -c 'mv /etc/kubernetes/stopped/*.yaml /etc/kubernetes/manifests/'
sudo rmdir /etc/kubernetes/stopped
```

Wait until the node is `Ready` and its etcd is `Running` again before going on with the
next one. At last, copy the new `admin.conf` to `~/.kube/config`, as after an update.

The certificates of the kubelets are renewed automatically. So are those of PostgreSQL, by
its operator.

## If a password has become known

1. Change it, and restart what uses it.
2. Find out where it was visible: a chat, a log, a screenshot, a Git commit. Deleting a
   commit is not enough, because copies exist. Only a changed password is safe.
3. Look at the logs for logins that nobody can explain.
