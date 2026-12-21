# Ingress

All HTTP traffic from outside the cluster comes in through one ingress-nginx
controller. Every route lives in one file,
[`manifests/08-ingress-nginx/routes.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/08-ingress-nginx/routes.yaml),
so the whole table can be read in one place and path clashes are easy to spot.

## The controller

| Setting | Value |
|---|---|
| Image | `registry.k8s.io/ingress-nginx/controller:v1.14.3` |
| Runs as | a DaemonSet: one pod on every node, control-plane nodes included |
| Network | `hostNetwork: true`, listening on ports 80 and 443 of every node address |
| IngressClass | `nginx`, the cluster default |
| Manifest | [`manifests/08-ingress-nginx/controller.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/08-ingress-nginx/controller.yaml) |

There is no cloud load balancer on bare metal, so each node takes traffic on
its own address. Any node can serve any route, and a new node starts answering
as soon as its controller pod is running.

A DaemonSet also fits `hostNetwork` better than a Deployment. During a rolling
update a Deployment starts the new pod before stopping the old one. On a single
node, the new pod can never bind ports 80 and 443 while the old one holds them,
and the rollout gets stuck. A DaemonSet replaces the pod on each node in turn,
so that cannot happen.

## Routing table

| Path | Service | Port | What it serves |
|---|---|---|---|
| `/airflow` | `airflow-service` | 8080 | Airflow UI |
| `/stac` | `airflow-service` | 8082 | STAC browser |
| `/stacd` | `airflow-service` | 8081 | STACD browser |
| `/js`, `/css`, `/img` | `airflow-service` | 8082 | files shared by the two browsers |
| `/catalog` | `airflow-service` | 8002 | STAC catalog JSON |
| `/geoserver` | `geoserver` | 8080 | GeoServer: web admin, REST API, WMS/WFS |
| `/grafana` | `monitoring-grafana` | 80 | Grafana |
| `/ceph-dashboard` | `ceph-dashboard` | 8080 | Ceph dashboard |

`airflow-service` fronts the Airflow webserver pods, which serve four things on
four ports: the Airflow UI, the two browsers and the catalog. All routes are
plain HTTP and match on the path only, not on the host name.

## How the routes work

**`/stac`, `/stacd` and `/catalog` strip their prefix.** These three use a regex
path such as `/stac(/|$)(.*)` with `rewrite-target: /$2`, so the backend sees
`/index.html` rather than `/stac/index.html`.

**The browsers' shared files are served from the site root.** Both browser apps
were built to load some of their files from `/js/...`, `/css/...` and `/img/...`
at the root of the site, not under `/stac` or `/stacd`. A URL like
`/js/6886.e3b86874.js` says nothing about which app asked for it. At startup
the webserver pods merge the two apps' `js`, `css` and `img` folders, which is
safe because their file names carry content hashes and never collide. One route
then serves the merged set for both apps.

**The browsers get their configuration through an injected script tag.** The
built apps have their catalog address hard-coded to
`http://localhost:8002/catalog.json`, and can only be told otherwise through a
`config.js` file that their `index.html` never loads. The webserver writes a
`config.js` for each app at startup, and the `/stac` and `/stacd` routes add the
missing `<script>` tag to the page with an nginx `sub_filter`:

```yaml
nginx.ingress.kubernetes.io/configuration-snippet: |
  sub_filter '<title>STAC Browser</title>' '<title>STAC Browser</title><script src="/stac/config.js"></script>';
  sub_filter_once off;
  proxy_set_header Accept-Encoding "";
```

`Accept-Encoding` is cleared so the backend sends uncompressed HTML, which
`sub_filter` needs in order to find the `<title>` tag. The same snippet also
stops browsers from caching `env.js`.

**Snippets have to be switched on.** ingress-nginx ignores
`configuration-snippet` unless the controller's ConfigMap allows it:

```yaml
allow-snippet-annotations: "true"
annotations-risk-level: "Critical"
```

Since ingress-nginx 1.12 the second key is needed too, because snippets are
rated Critical and are dropped below that level. Snippets can inject any nginx
configuration, so this is only reasonable where only the cluster's admins can
create Ingress objects.

**The catalog allows cross-origin reads.** `/catalog` sets CORS headers so web
pages on other sites can fetch the catalog JSON.

**Upload and time limits.** The Airflow and browser routes accept request bodies
up to 500 MB and wait up to 300 seconds for a response, for DAG uploads and slow
catalog pages. `/geoserver` has no body size limit.

**Grafana is served from a sub-path.** Grafana itself is configured with
`root_url` ending in `/grafana/` and `serve_from_sub_path`, so the route passes
the path through unchanged.

**The Ceph dashboard runs outside Kubernetes.** It is part of the Ceph MGR
daemons on the hosts. The route points at a Service without a selector, backed
by a hand-written EndpointSlice that lists the MGR hosts. Only the active MGR
serves the dashboard and the standby answers 503, so the route tells nginx to
move on to the next endpoint on a 503:

```yaml
nginx.ingress.kubernetes.io/proxy-next-upstream: "error timeout http_503 non_idempotent"
nginx.ingress.kubernetes.io/proxy-next-upstream-tries: "2"
```

A second, exact-match route redirects `/ceph-dashboard` to `/ceph-dashboard/`,
because the dashboard returns 404 without the trailing slash.

## Adding a route

Add the new Ingress to `routes.yaml`, under its own comment header, and add its
path to the table at the top of the file. [Adding a service](../integration/index.md)
walks through the whole process for a new service.

Before applying, check the new path against every existing one, as plain text.
Kubernetes says a `Prefix` path matches whole path segments, but ingress-nginx
turns every path of a host into a regular expression as soon as one Ingress on
that host uses `use-regex` or `rewrite-target`, and the `/stac` routes do. All
routes here share the same (empty) host, so `/airflow` also matches
`/airflowxyz`, and a new `/geo` route would compete with `/geoserver`.

## The full file

??? example "manifests/08-ingress-nginx/routes.yaml"

    ```yaml
    --8<-- "manifests/08-ingress-nginx/routes.yaml"
    ```
