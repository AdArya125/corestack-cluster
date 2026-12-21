# GeoServer

GeoServer serves the map layers the backend produces, over WMS and WFS, and
gives a web admin page for them. It runs the same image as the upstream
backend's `docker-compose.yml`, `docker.osgeo.org/geoserver:2.25.2`.
[`07-geoserver/geoserver.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/07-geoserver/geoserver.yaml)

| Setting | Value |
|---|---|
| Replicas | 1, `Recreate` strategy |
| Data directory | `/opt/geoserver_data`, on the `geoserver-data` CephFS volume |
| Java heap | 512 MB at start, up to 1536 MB (`INITIAL_MEMORY`, `MAXIMUM_MEMORY`) |
| Pod memory | 768 Mi requested, 2 Gi limit |
| Inside the cluster | `http://geoserver.corestack.svc.cluster.local:8080/geoserver` |
| Outside | `/geoserver` on any node |

GeoServer keeps its whole configuration (workspaces, stores, layers, styles) as
files in its data directory. One replica writes it, and the `Recreate` strategy
makes sure an old and a new pod never write it at the same time during a
rollout. Because the directory is on CephFS, the pod can start on any node and
find everything as it was.

## How the backend uses it

The backend publishes each layer it computes through GeoServer's REST API, at
`GEOSERVER_URL`, logging in with `GEOSERVER_USERNAME` and `GEOSERVER_PASSWORD`.
Those must match the admin login GeoServer is started with
(`GEOSERVER_ADMIN_USER`, `GEOSERVER_ADMIN_PASSWORD`). If they differ, layer
generation fails at the publish step.

## Health checks

The readiness and liveness probes call `/geoserver/rest/about/version.json`
with the admin login in an `Authorization` header. The web admin page cannot be
used for this: it keeps redirecting a client that has no session cookie.
GeoServer takes a while to start, so readiness starts checking after 45 seconds
and liveness after 90.
