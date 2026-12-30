# Adding a service

A service is anything that runs in containers and is used by people or by other programs:
an API, a website, a worker that takes jobs from a queue. This section goes from an image
to a running service with a route, storage, monitoring and backup.

## How a request reaches a service

```text
browser
  -> port 80 of a node          the host name points at a node address
  -> ingress-nginx              runs on every node, picks the route by the path
  -> a ready pod of the Service on any node, over the pod network
```

The [ingress controller](../architecture/ingress.md) compares the path of the request,
such as `/grafana/login`, with its routes. A route names a Service, and the Service stands
for all pods with a certain label. Only pods that report ready get requests.

It does not matter which node receives the request or on which node the pod runs. So a
service needs no fixed node, and no port of its own on the nodes.

Requests between services inside the cluster do not use the ingress. They go straight to
the Service by its [internal name](#what-is-already-there).

## What a service consists of

| Part | Needed | What it does |
|---|---|---|
| image in the [registry](../architecture/registry.md) | always | the program with everything it needs |
| Deployment | always | runs the pods and starts them again |
| Service | if something connects to it | a fixed name in front of the pods |
| Ingress | if it is used from outside | the route from a path to the Service |
| Secret | if it has passwords or keys | keeps them out of the manifests |
| PersistentVolumeClaim | if it stores files | storage that outlives the pod |
| database and role | if it stores records | its part of the PostgreSQL cluster |
| ServiceMonitor | if it has metrics | lets Prometheus collect them |

## The steps

1. [Preparing the image](preparing-the-image.md): what the image has to do, building it,
   and pushing it to the registry.
2. [Choosing storage](storage.md): where its files go.
3. [Connecting a new service](../database/connecting-a-service.md) in the Database
   section: its own database and role.
4. [Deploying a backend](deploying-a-backend.md): the Deployment and the Service.
5. [Adding a frontend](adding-a-frontend.md): the same for a website, with the extra
   points a sub-path brings.
6. [Adding the route](adding-the-route.md): making it reachable from outside.
7. [Monitoring and backup](monitoring-and-backup.md).
8. [Checklist and troubleshooting](checklist.md): the final checks, and what to look at
   when something does not work.

Leave out the steps that the service does not need. Later changes are described under
[Updating and removing](updating-and-removing.md).

## Names and namespace

The pages use these placeholders:

| Placeholder | Meaning |
|---|---|
| `<service>` | name of the service: lower case letters, digits and hyphens |
| `<namespace>` | the namespace it runs in |
| `<path>` | the first part of its address, without slashes |
| `<tag>` | the version of its image |

**Choose the namespace first,** because Secrets, volume claims and Ingress objects only
work inside their own namespace. Use `corestack` if the service works on the same files as
the backend and Airflow, since the claim of that volume is there. Give everything else its
own namespace. This keeps it apart from the others, and it can be removed as a whole.

```bash
kubectl create namespace <namespace>
```

**Put the manifests into the repository,** in a new folder with the next free number, such
as `manifests/<number>-<service>/`. The route is the exception: all routes are in
[`08-ingress-nginx/routes.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/08-ingress-nginx/routes.yaml).
Add the folder to the table in
[`manifests/README.md`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/README.md).

## What is already there

A new service can use these from inside the cluster:

| Service | Address |
|---|---|
| PostgreSQL | `postgres-ha-rw.storage.svc.cluster.local:5432` |
| RabbitMQ | `rabbitmq.corestack.svc.cluster.local:5672` |
| GeoServer | `http://geoserver.corestack.svc.cluster.local:8080/geoserver` |
| backend API | `http://corestack-api-service.corestack.svc.cluster.local` |

The pattern is `<service>.<namespace>.svc.cluster.local`. Within the same namespace the
first part alone is enough, but the full name works everywhere and is easier to exclude
from the [proxy](deploying-a-backend.md#internet-access).

RabbitMQ has no storage of its own, so jobs waiting in it are lost when its pod restarts.
A service that uses it has to be able to send them again, and should use a queue name that
nobody else uses.
