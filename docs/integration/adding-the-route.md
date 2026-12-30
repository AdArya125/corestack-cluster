# Adding the route

A route makes a service reachable from outside, under its own path on the host name of the
cluster. The [Ingress](../architecture/ingress.md) page explains the controller and the
existing routes.

!!! warning "A route opens the service to everyone who can reach the cluster"

    The ingress does not ask for a login. The service has to check its users itself. A
    service that is only used by other services needs no route.

## 1. Choose the path

See which paths are taken. Look at the cluster and not only at `routes.yaml`, because it
can also have routes for tests:

```bash
kubectl get ingress -A -o custom-columns=\
NAMESPACE:.metadata.namespace,NAME:.metadata.name,PATHS:.spec.rules[*].http.paths[*].path
```

The new path must not begin with an existing one, and no existing one may begin with the
new one. The controller compares only the beginning of the text:

| New path | Existing path | Result |
|---|---|---|
| `/geo` | `/geoserver` | wrong addresses such as `/geodata` end up at the new service |
| `/airflow-tools` | `/airflow` | works, but only as long as the new route exists. After that, its requests go to Airflow |
| `/reports` | none similar | good |

A path that ends in `(/|$)(.*)`, as in the second form below, matches only the whole word.
That is why `/stac` and `/stacd` can exist side by side.

Upper and lower case make no difference. Longer paths are tried first. If two routes have
exactly the same path, the older one is used and the new one is ignored.

## 2. Write the route

Add it to
[`08-ingress-nginx/routes.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/08-ingress-nginx/routes.yaml)
under its own comment header, and add the path to the table at the top of the file. The
Ingress has to be in the **same namespace as the Service**.

Which form is right depends on what the service expects.

### The service knows its path

The service receives the address as the browser sent it, such as `/<path>/items`. Use this
whenever the service has a setting for a base path. Links and redirects that it creates
are then correct by themselves:

```yaml
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: <service>-ingress
  namespace: <namespace>
spec:
  ingressClassName: nginx
  rules:
    - http:
        paths:
          - path: /<path>
            pathType: Prefix
            backend:
              service:
                name: <service>
                port:
                  number: 80
```

### The service expects to be at the root

The controller removes the path, so the service sees `/items` instead of `/<path>/items`:

```yaml
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: <service>-ingress
  namespace: <namespace>
  annotations:
    nginx.ingress.kubernetes.io/use-regex: "true"
    nginx.ingress.kubernetes.io/rewrite-target: /$2
spec:
  ingressClassName: nginx
  rules:
    - http:
        paths:
          - path: /<path>(/|$)(.*)
            pathType: ImplementationSpecific
            backend:
              service:
                name: <service>
                port:
                  number: 80
```

This is fine for an API. For a website it is often not enough. Only the request is
changed, not the content of the pages, so links such as `/login` in them still lead out of
`/<path>/`.

## 3. Limits

These apply to every route unless it sets something else:

| Limit | Default | Annotation | If it is exceeded |
|---|---|---|---|
| size of a request, such as an upload | 1 MB | `proxy-body-size` | 413 |
| time without any data from the service | 60 s | `proxy-read-timeout` | 504 |
| time without any data to the service | 60 s | `proxy-send-timeout` | 504 |

The full name begins with `nginx.ingress.kubernetes.io/`. The values are text, so they
need quotes:

```yaml
  annotations:
    nginx.ingress.kubernetes.io/proxy-body-size: "500m"
    nginx.ingress.kubernetes.io/proxy-read-timeout: "300"
```

`"0"` as the size means no limit. The times are in seconds. WebSockets work without any
setting, but the connection is closed after 60 seconds of silence, so raise both times for
them.

For work that takes many minutes, a longer timeout is not a good solution. It is better if
the service answers at once, does the work in the background, and lets the client ask for
the result.

## 4. Apply it

```bash
kubectl diff -f routes.yaml
kubectl apply -f routes.yaml
```

The difference must only show the new route.

The controller takes over the change within seconds, on every node. Nothing checks the
annotations when they are applied. If one of them makes the configuration of nginx
invalid, `kubectl` reports no error. nginx keeps the last valid configuration, and later
changes to other routes have no effect either. So look at the log after every change:

```bash
kubectl logs -n ingress-nginx -l app.kubernetes.io/name=ingress-nginx \
  --since=5m --tail=-1 | grep -E 'emerg|Error|^[EW][0-9]{4}'
```

It should print nothing about the new route. The line `does not have any active Endpoint`
means that no pod of that Service is ready. If it does, take the route out again and apply
the file:

```bash
kubectl delete ingress <service>-ingress -n <namespace>
```

## 5. Test it

From a node, for each node of the cluster:

```bash
curl --noproxy '*' -i http://192.168.100.<N>/<path>/
```

`--noproxy '*'` is needed where the terminal uses a proxy. Otherwise the request does not
go to the node directly.

Then open `http://<PUBLIC_HOST>/<path>/` in a browser, from outside the cluster. For a
website, open the developer tools of the browser and check in the network view that no
file is missing.

Also check that a neighbour with a similar name still works.

If the answer is an error, the [table of status codes](checklist.md#status-codes) shows
where it comes from.
