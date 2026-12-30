# Deploying a backend

This page runs a service that answers HTTP requests. The [image](preparing-the-image.md)
is in the registry. A worker without a port works the same way, without the Service and
the readiness check.

## The manifest

This is a complete starting point. Save it as
`manifests/<number>-<service>/<service>.yaml` and take out what the service does not need:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: <service>
  namespace: <namespace>
  labels:
    app: <service>
spec:
  replicas: 2
  selector:
    matchLabels:
      app: <service>
  template:
    metadata:
      labels:
        app: <service>
    spec:
      imagePullSecrets:
        - name: corestack-registry
      # spread the pods over the nodes
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: <service>
          matchLabelKeys: [pod-template-hash]
      securityContext:
        runAsNonRoot: true
        fsGroup: 10001
      containers:
        - name: <service>
          image: localhost:31500/<service>:<tag>
          imagePullPolicy: IfNotPresent
          ports:
            - name: http
              containerPort: 8000
          env:
            - name: LOG_LEVEL
              value: info
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef:
                  name: <service>-db
                  key: DATABASE_URL
          readinessProbe:
            httpGet:
              path: /ready
              port: http
            periodSeconds: 5
            timeoutSeconds: 3
          livenessProbe:
            httpGet:
              path: /health
              port: http
            initialDelaySeconds: 30
            periodSeconds: 20
            timeoutSeconds: 5
          resources:
            requests:
              cpu: 100m
              memory: 256Mi
            limits:
              memory: 1Gi
---
apiVersion: v1
kind: Service
metadata:
  name: <service>
  namespace: <namespace>
  labels:
    app: <service>
spec:
  selector:
    app: <service>
  ports:
    - name: http
      port: 80
      targetPort: http
```

`app: <service>` connects the parts. The Deployment, the Service and later the monitoring
find the pods or the Service by this label, so it has to be the same everywhere.

## Number of pods

With two or more pods on different nodes, the service survives the loss of a node, and
updates cause no interruption. The `topologySpreadConstraints` rule keeps them apart.
`matchLabelKeys` makes it count only the pods of the same version, so that an update is
not blocked by the old ones.

One pod per node is the most that is useful for most services. More nodes later do not add
pods by themselves, see [Workloads on a new
node](../adding-a-node/workloads.md#one-copy-per-node).

**If only one copy may run,** for example because it writes to files that must not have
two writers, set:

```yaml
spec:
  replicas: 1
  strategy:
    type: Recreate
```

`Recreate` stops the old pod before it starts the new one. The default does it the other
way round, and two copies would run for a moment during every update. The service is not
reachable during that time.

## Settings and secrets

Plain settings go directly into `env`. Passwords, keys and tokens go into a Secret, and
the Deployment only names it, like `DATABASE_URL` above. Create the Secret by command, so
that the value is never in a file:

```bash
read -rsp 'API key: ' KEY; echo
kubectl create secret generic <service>-secrets -n <namespace> \
  --from-literal=API_KEY="$KEY"
unset KEY
```

The Secret for the database is described under [Connecting a new
service](../database/connecting-a-service.md#4-give-the-service-its-connection). Write
down in the header of the manifest which Secrets it needs, because they are not in the
repository.

A pod reads its environment only when it starts. After changing a Secret, [restart the
service](updating-and-removing.md#changing-settings).

## Memory and CPU

**The memory request** is what Kubernetes sets aside when it chooses a node. Set it to
what the service uses normally. Without it, a pod can be put on a node that is nearly
full.

**The memory limit** is the most it may use. Above that, the container is killed and
started again. Set it above the highest normal use. Files that the program writes count
too, until they are on the disk.

**The CPU request** is its share when the node is busy. A **CPU limit** slows the program
down, even when the node has nothing else to do. Leave it out unless the service has to be
held back.

Start with an estimate, then measure under real use and adjust:

```bash
kubectl top pods -n <namespace> --containers
kubectl top nodes
```

## Health checks

The [readiness check](preparing-the-image.md#what-the-image-has-to-do) decides whether a
pod gets requests. The liveness check restarts a pod that hangs. If they are commands
instead of HTTP addresses, use `exec` in place of `httpGet`:

```yaml
          readinessProbe:
            exec:
              command: ["/app/check-ready"]
```

If the service takes long to start, add a `startupProbe`. The liveness check waits until
it has succeeded. This one allows five minutes:

```yaml
          startupProbe:
            httpGet:
              path: /health
              port: http
            periodSeconds: 10
            failureThreshold: 30
```

If one request keeps the program busy for a long time, a liveness check with a short
timeout can kill a pod that is only working. Give the program more than one worker
process, or raise `timeoutSeconds` and `failureThreshold`.

## Internet access

If the nodes reach the internet only through a proxy, the pods do too. Set it only for a
service that needs the internet:

```yaml
            - name: HTTPS_PROXY
              value: http://<PROXY>/
            - name: HTTP_PROXY
              value: http://<PROXY>/
            - name: NO_PROXY
              value: localhost,127.0.0.1,.svc.cluster.local,10.96.0.0/12,10.244.0.0/16
```

Some programs only read the names in lower case. In that case set `https_proxy`,
`http_proxy` and `no_proxy` as well.

**`NO_PROXY` is needed for requests inside the cluster.** The proxy does not know the
names of the cluster, so such a request comes back with an error such as 503.
`.svc.cluster.local` covers all of them, as long as the service uses the full names. A
short name like `geoserver` has to be listed itself.

## GPU

A service that computes on a GPU needs two more settings:

```yaml
    spec:
      runtimeClassName: nvidia
      containers:
        - name: <service>
          resources:
            limits:
              nvidia.com/gpu: 1
```

The pod gets a whole GPU for as long as it runs, even when it is idle. Other pods that ask
for one wait in `Pending` until a GPU is free. This also applies to updates: use
`strategy: Recreate`, or the new pod may wait for the GPU of the old one. See
[GPUs](../architecture/gpu.md).

## Starting it

```bash
kubectl apply -f <service>.yaml
kubectl rollout status deployment/<service> -n <namespace>
kubectl get pods -n <namespace> -l app=<service> -o wide
```

All pods have to be `Running` and ready, on different nodes. If not, see
[Troubleshooting](checklist.md#when-it-does-not-work).

**Check the Service.** This lists the addresses of the pods behind it. If the list is
empty, the labels do not match or no pod is ready:

```bash
kubectl get endpointslices -n <namespace> -l kubernetes.io/service-name=<service>
```

**Send a request.** This opens a tunnel from the node to the service:

```bash
kubectl port-forward -n <namespace> svc/<service> 18000:80
```

In a second terminal on the same node:

```bash
curl --noproxy '*' -i http://127.0.0.1:18000/health
```

Other services in the cluster reach it at
`http://<service>.<namespace>.svc.cluster.local`. If it is only used inside the cluster,
it is finished here and gets no route. The backend API works like this.
