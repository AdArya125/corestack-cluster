# Registry

The cluster has its own container registry, `registry:2.8.3`, for images built
here, such as the backend image. It is one pod with its images on CephFS, so it
can run on any node.
[`11-registry/registry.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/11-registry/registry.yaml)

| Setting | Value |
|---|---|
| Namespace | `registry` |
| Storage | PVC `registry-data`, 200 Gi, StorageClass `cephfs` |
| Address | NodePort 31500 on every node |
| Auth | htpasswd, for both push and pull |
| Memory limit | 8 Gi |

## Every node pulls from localhost

Images are named `localhost:31500/<name>:<tag>`. Because the Service is a
NodePort, `localhost:31500` reaches the registry from every node, and kube-proxy
forwards it to whichever node the registry pod is on. So the image name is the
same everywhere, and no node needs to know where the registry runs.

containerd has to be told once, on each node, that this registry speaks plain
HTTP:

```bash
# point containerd's CRI image plugin at /etc/containerd/certs.d
sudo sed -i '/\[plugins\..io\.containerd\.cri\.v1\.images.\.registry\]/{n
s#config_path = .*#config_path = "/etc/containerd/certs.d"#
}' /etc/containerd/config.toml

sudo mkdir -p "/etc/containerd/certs.d/localhost:31500"
printf 'server = "http://localhost:31500"\n\n[host."http://localhost:31500"]\n  capabilities = ["pull", "resolve"]\n' \
  | sudo tee "/etc/containerd/certs.d/localhost:31500/hosts.toml"

sudo systemctl restart containerd    # running containers keep running
```

## Credentials

A NodePort can also be reached from outside the cluster, so pulling needs a
login too. The credentials are created by command and never stored in the
repository:

```bash
PASS=$(openssl rand -base64 24 | tr -d '\n')

# the registry's password file
docker run --rm --entrypoint htpasswd httpd:2.4-alpine -Bbn <user> "$PASS" > htpasswd
kubectl -n registry create secret generic registry-htpasswd --from-file=htpasswd=htpasswd

# what pods in the corestack namespace pull with
kubectl -n corestack create secret docker-registry corestack-registry \
  --docker-server=localhost:31500 --docker-username=<user> --docker-password="$PASS"
```

Pods name the pull secret in their spec:

```yaml
imagePullSecrets:
  - name: corestack-registry
```

## Pushing an image

Build on a node, log in once, then tag and push:

```bash
docker login localhost:31500 -u <user>
docker tag corestack-backend:<tag> localhost:31500/corestack-backend:<tag>
docker push localhost:31500/corestack-backend:<tag>
```

Use a tag that names exactly what is in the image, such as a git commit, and
never `latest`, so every node runs the same thing.

The 8 Gi memory limit is set for large pushes. Data the registry has written to
CephFS but not yet flushed sits in the page cache, which counts toward the
pod's memory; pushing the 10 GB backend image went past a 1 Gi limit.
