# Load balancer

The load balancer shares the work between the backend pods. It knows which pods are free,
gives each request to exactly one of them, and keeps the others waiting in order.

It was built for this cluster, together with the [pod registry](pod-registry.md), which
tells it the state of every pod.

!!! info "Where it is used"

    The load balancer runs next to the direct way to the backend. The pipelines that
    produce layers call `corestack-api-service` directly. The pipeline `minitest9_lb_test`
    goes through the load balancer, and sends the same kind of requests. [Using it for a
    pipeline](#using-it-for-a-pipeline) describes how to move one over.

## Why a Service is not enough

A Kubernetes Service gives each connection to a [random
pod](../how-it-works/request.md#from-pod-to-pod). This is fine for short requests. A
request for a layer can take an hour, and the Service does not know whether a pod is still
busy with the one before:

- It sends a request to a busy pod, although another one is free.
- The request then waits inside the pod, where nobody can see it.
- There is no order. Who came first may be served last.

The load balancer adds what is missing: the state of each pod, and a queue.

## The parts

| Part | What it does | Runs as |
|---|---|---|
| load balancer | takes requests, keeps the queues, sends each request to a free pod | Deployment `lb` in `lb-testbed-9`, one copy |
| [pod registry](pod-registry.md) | knows the state of every backend pod, and reserves them | Deployment `scheduler-monitor` in `pod-registry-9`, one copy |
| state sidecar | a small container in each backend pod, in front of the backend. It lets one request through at a time and reports free or busy | second container of the pod, port 8090 |

Two services are behind it:

| Service | Pods | What it is |
|---|---|---|
| `corestack` | `corestack-lb-backend-9` in `corestack` | a copy of the [backend API](backend.md) with the same image and code, one worker, and the sidecar |
| `corestack-new` | `backend` in `corestack-new-9` | a newer version of the backend with its own database and GeoServer |

These pods do not belong to `corestack-api-service`. Requests that reach a pod on another
way than through its sidecar would make it busy without the registry knowing.

## How a request is handled

<div class="arch-diagram">
--8<-- "docs/assets/diagrams/load-balancer.svg"
</div>

1. **The request arrives.** The caller sends it to the load balancer as it would to the
   backend, and waits for the answer.
2. **Is the API known?** The last part of the address, such as `change_detection`, is the
   name of the API. The registry says which service handles it. A request for an unknown
   API is refused.
3. **Into the queue.** Each service has its own queue. The request goes to the end.
4. **Reserve a pod.** The routing policy asks the registry for a free pod of this service.
   The registry picks the one whose last request was the longest ago, and marks it as busy
   in the same step.
5. **Out of the queue.** Only now, with a pod reserved, the first request is taken out of
   the queue.
6. **To the pod.** The request goes to the sidecar of this pod, which reports busy and
   passes it on to the backend.
7. **The answer.** When the backend has finished, its answer goes back to the caller
   unchanged. The sidecar reports free.

If no pod is free in step 4, nothing happens. The request stays in the queue.

### When the routing policy runs

The load balancer does not look again and again whether something can be done. The routing
policy only runs when something has happened:

- **a request was put into a queue,** or
- **a pod became free.** The registry sends this as an event over a connection that is
  always open.

So a waiting request starts within a moment after a pod becomes free. Every free pod also
reports itself every 5 seconds. If an event was lost, the next report makes up for it.

### Two at the same time

Two pods can become free at the same moment, and the routing policy then runs twice at
once. Two rules prevent that they get in each other's way:

- **One at a time for each queue.** A lock lets only one of them take requests out of a
  queue.
- **Reserving is one step.** Finding a free pod and marking it as busy cannot be
  interrupted. A pod is never given to two requests.

The sidecar is a third safeguard. If a second request reached a busy pod anyway, it would
refuse it, and the request would go back to the front of the queue.

## The states of a request

```text
QUEUED  ->  ASSIGNED  ->  RUNNING  ->  COMPLETED
   ^            |            |
   +- not delivered          +- pod lost  ->  FAILED
```

| State | Meaning |
|---|---|
| `QUEUED` | waits for a free pod |
| `ASSIGNED` | a pod is reserved, and the request is on its way |
| `RUNNING` | the pod has confirmed that it works on it |
| `COMPLETED` | the backend has answered. The answer itself can still be an error of the backend |
| `FAILED` | the pod was lost, or the request could not be delivered three times |
| `EXPIRED` | waited too long in the queue |
| `REJECTED` | unknown API, or the queue is full |
| `CANCELLED` | taken out of the queue before it started |

Each attempt has a number. If a late answer arrives for an attempt that was already given
up, it is ignored.

## When something goes wrong

The important question is always the same: **has the pod started to work or not?** If not,
the request can safely be sent again. If it has, a layer may be half finished, and sending
it again could do damage.

The sidecar makes it possible to find out. It remembers the number of each request it has
received, and keeps the answers of the last 100.

| What happens | What the load balancer does |
|---|---|
| the pod cannot be reached | the request goes back to the front of the queue. The pod gets no work for 30 seconds |
| the connection breaks before the request arrived | asks the sidecar. It does not know the request, so it goes back to the front of the queue |
| the connection breaks after the work was done | asks the sidecar, and gets the stored answer. The layer is not computed again |
| the connection breaks while the pod is working | asks the sidecar, and waits until it has finished |
| the pod disappears while it is working | the request fails with status 502. It is not sent again |
| the pod is stopped in an orderly way | it takes no new work, but may finish the running request, as far as the time limit for stopping a pod allows |
| no event arrives because the connection to the registry broke | connects again and looks through all queues |

**A lost request fails visibly** instead of being repeated in secret. The pipeline sees
the error, and a person can decide. For an API that can safely run twice,
`"rerun_on_failure": true` in the
[mapping](pod-registry.md#which-service-handles-which-api) allows the load balancer to
repeat it.

These cases were produced on purpose on the cluster, with real layers:

| Test | Result |
|---|---|
| 8 requests at once, 2 pods | all successful at the first attempt, never two on one pod |
| request lost on the way to the pod | sent again, successful, computed once |
| answer lost on the way back | stored answer used, successful, computed once |
| idle pod deleted by force | its request went to another pod, all successful |
| busy pod deleted by force | its request failed with 502 after 38 seconds, the others were successful |
| busy pod deleted normally | finished its request first |

## What the caller gets

A successful answer is exactly that of the backend: status, headers and content. Some
headers are added, such as `X-LB-Pod` (the pod), `X-LB-Queue-Wait` (seconds in the queue)
and `X-LB-Attempts`.

Errors of the load balancer itself always have a status of 500 or above:

| Status | Reason |
|---|---|
| 502 | unknown API, or the pod was lost |
| 503 | the queue is full, the request waited too long, or the registry cannot be reached |
| 504 | no result within the total time limit |

This is on purpose. Airflow [skips a
step](../how-it-works/pipeline-run.md#when-a-step-does-not-succeed) on 400 and 404, and a
problem of the load balancer must not look like "no data for this place".

## Settings

| Setting | Value | Meaning |
|---|---|---|
| `QUEUE_MAX_PER_SERVICE` | 50 | requests that can wait for one service |
| `PROXY_QUEUE_TTL_SECONDS` | 3000 | longest time in the queue |
| `PROXY_TIMEOUT_SECONDS` | 7300 | longest time for one request on a pod |
| `MAX_ATTEMPTS` | 3 | how often a request is sent if it was not delivered |
| `TCP_KEEPALIVE_SECONDS` | 60 | keeps a connection alive on which nothing is sent for a long time |

Airflow waits two hours for a request. The time in the queue counts as well. Because a
request leaves the queue after 50 minutes at the latest, it gets a clear error long before
Airflow gives up.

The queues are kept in the memory of the load balancer. If it restarts, the waiting
requests end with an error, and the callers have to send them again.

## Watching it

These only read. `queues` shows what waits and what runs, `jobs` the last requests with
their history, and `stats` how many ended in which way:

```bash
LB=/api/v1/namespaces/lb-testbed-9/services/lb:8080/proxy
kubectl get --raw $LB/queues | python3 -m json.tool
kubectl get --raw $LB/jobs | python3 -m json.tool
kubectl get --raw $LB/stats
```

The state of the pods comes from the [registry](pod-registry.md#watching-it).

## Using it for a pipeline

An algorithm calls the address that is stored for it in the STACD catalog. To send its
requests through the load balancer, the address changes, and nothing else. The request and
the answer stay the same:

```text
direct:         http://corestack-api-service/api/v1/<api>/
load balancer:  http://lb.lb-testbed-9.svc.cluster.local:8080/proxy/api/v1/<api>/
```

Before moving a pipeline:

1. **Every API that it calls must be in the
   [mapping](pod-registry.md#which-service-handles-which-api).** Others are refused.
2. **There must be enough pods with a sidecar.** Each of them handles one request at a
   time. A pod behind `corestack-api-service` handles eight, so the number of pods has to
   match the number of layers that should run at once.
3. **Try one algorithm first,** and compare its results and times with the direct way.
