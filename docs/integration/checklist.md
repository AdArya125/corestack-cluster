# Checklist and troubleshooting

## Checklist

**Image**

- all packages are installed in the image, nothing at the start
- built from a clean commit, no keys or `.env` files in it
- the tag names the version, not `latest`
- it does not run as root

**Deployment**

- memory request and limit are set
- readiness and liveness checks are set, and liveness does not depend on other services
- two or more pods on different nodes, or `Recreate` if only one may run
- passwords and keys are in Secrets, not in the manifest
- `storageClassName` is set for every claim

**Route**

- the path does not begin like another one
- the service asks for a login, or is meant to be open to everyone
- it answers through every node
- the log of the ingress controller shows no error

**Operation**

- the database is in the list of the backup
- the files are in the backup, or it is accepted that they are not
- the metrics arrive in Prometheus
- the manifests are in the repository, without secrets
- the needed Secrets are listed in the header of the manifest

**Try it out**

- delete one pod: the service goes on working, and a new pod starts
- restart all pods: the data is still there
- install an update and go back to the version before

```bash
kubectl delete pod <pod> -n <namespace>
kubectl rollout restart deployment/<service> -n <namespace>
```

## When it does not work

Go from the inside to the outside: first the pod, then the Service, then the route. These
three commands show most causes:

```bash
kubectl get pods -n <namespace> -l app=<service> -o wide
kubectl describe pod <pod> -n <namespace>          # the events at the end
kubectl logs <pod> -n <namespace> --previous       # without --previous if it runs
```

### The pod does not run

| Status | Common causes |
|---|---|
| `ImagePullBackOff`, `ErrImagePull` | wrong name or tag; `imagePullSecrets` or the Secret is missing in this namespace; the node is not set up for the [registry](../architecture/registry.md#every-node-pulls-from-localhost) |
| `Pending` | not enough free memory or CPU for the request; more pods than nodes allow; no free GPU; the claim is not `Bound` |
| `CreateContainerConfigError` | a Secret or ConfigMap, or a key in it, does not exist |
| `CrashLoopBackOff` | the program stops: see its log with `--previous` |
| `OOMKilled` in `describe` | it needed more memory than the limit |
| `Running`, but `0/1` ready | the readiness check fails: wrong port or path, or something it needs is not reachable |
| restarts again and again after some time | the liveness check fails, often during long work or a slow start |
| `ContainerCreating` for minutes | a large image is being pulled, or a volume cannot be mounted: see the events |

### Status codes

First find out who answered. `curl -i` shows it: the page of the ingress controller ends
with the word `nginx`. Another page comes from a service, and that may be the wrong one:

```bash
curl --noproxy '*' -i http://192.168.100.<N>/<path>/
```

| Code | Meaning |
|---|---|
| 404 from nginx | no route fits: the path is wrong, or the Ingress was not accepted |
| 404 from the service | the route works, but the service does not know the address. Often the [path is passed on or removed](adding-the-route.md#2-write-the-route) the wrong way |
| 404 from another service | the path begins like that of the other service |
| 413 | the request is larger than `proxy-body-size` |
| 502 | the pod was reached but did not answer properly: wrong port, it listens on `127.0.0.1`, or it crashed during the request |
| 503 | no ready pod, or the Ingress names a Service or port that does not exist |
| 504 | the service took longer than `proxy-read-timeout` |

A frontend image is also nginx. Its log shows whether a request arrived there.

### Other problems

| Problem | Common cause |
|---|---|
| a call to another service fails with 503 or a page of the proxy | the name is not covered by [`NO_PROXY`](deploying-a-backend.md#internet-access) |
| calls to the internet hang | the proxy is not set, or the program only reads the variables in lower case |
| `Permission denied` on a volume | [`fsGroup`](storage.md#creating-a-volume) is missing |
| files are missing on a mounted volume | wrong `subPath` |
| the page is empty, and the browser reports 404 for scripts | the [path is not set](adding-a-frontend.md#1-set-the-path) in the build |
| works after opening the start page, but 404 when reloading | `try_files` is missing in the [nginx configuration](adding-a-frontend.md#2-build-the-image) |
| an update has no effect | the same tag was used again, and the nodes still have the old image |
| login to the database fails | the password was changed in only [one of the two places](../database/connecting-a-service.md#changing-the-password) |

If a route does not work at all, look at the [log of the ingress
controller](adding-the-route.md#4-apply-it).
