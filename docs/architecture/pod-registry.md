# Pod registry

The pod registry knows what is going on in the cluster at this moment: which nodes and
pods there are, what they have reserved and use, and which backend pods are free. The
[load balancer](load-balancer.md) asks it before it sends a request anywhere.

It has nothing to do with the [container registry](registry.md), which stores images.

| Setting | Value |
|---|---|
| Runs as | Deployment `scheduler-monitor` in the namespace `pod-registry-9`, one copy |
| Address | `http://scheduler-monitor.pod-registry-9.svc.cluster.local:8080` |
| Data | in memory only |
| Rights in the cluster | may read nodes and pods, and nothing else |

## Where its data comes from

Three collectors bring the data together:

| Collector | Source | How |
|---|---|---|
| Kubernetes | nodes, pods, and the CPU, memory and GPUs they have reserved | asks the Kubernetes API every 10 seconds |
| metrics | the CPU and memory that are really used | asks Prometheus every 10 seconds |
| pod state | free or busy, for each backend pod | the pods report it themselves |

The first two give the overview of the cluster. If Prometheus is down, the registry goes
on without the real use.

The third works the other way round. Asking every pod again and again would always be a
little late. So each pod reports a change at the moment it happens.

## The state of a backend pod

A [sidecar](load-balancer.md#the-parts) in each backend pod sends its state to the
registry: when it is ready, when a request starts, when it ends, and when the pod is
stopped. In addition, it sends a sign of life every 5 seconds.

| State | Meaning | Gets requests |
|---|---|---|
| `FREE` | ready, no work | yes |
| `BUSY` | works on a request, or is reserved for one | no |
| `UNKNOWN` | no sign of life for 15 seconds, or could not be reached by the load balancer | no |
| `TERMINATING` | is being stopped | no |

**A dead pod is found in two ways.** It either reports nothing for 15 seconds, or the load
balancer tries to reach it and fails. In the second case, the load balancer tells the
registry, and the pod gets no requests for 30 seconds.

**The sidecar checks the backend too.** It only reports while the backend accepts
connections. If the backend stops, the signs of life stop too, and the pod becomes
`UNKNOWN`.

**Nothing has to be stored.** If the registry restarts, it knows no pods at first. After 5
seconds, all of them have reported again.

## Reserving a pod

Between choosing a pod and the moment the request arrives there, a little time passes. In
this time, the pod still reports free, and a second request could get it as well.

So the registry marks it as busy itself, in the same step in which it is chosen. This
reservation is valid for 10 seconds. Normally the pod reports busy before that, and its
own report then counts. If the request never arrives, the reservation ends by itself and
the pod is free again.

Each report has a number that goes up. An old report that arrives late, such as a "free"
that was sent before the reservation, cannot undo it.

Among several free pods, the one is chosen whose last request is the longest ago. So the
work is spread evenly.

## Which service handles which API

The registry also holds the list of APIs. It is in the ConfigMap `api-mappings`:

```json
{
  "apis": {
    "change_detection": {"service": "corestack", "predicted_seconds": 1800}
  },
  "services": {
    "corestack": {"port": 8090, "path": "/"}
  }
}
```

| Field | Meaning |
|---|---|
| name of the API | the last part of the address, without slashes |
| `service` | the group of pods that handles it |
| `predicted_seconds` | how long a request is expected to take. Only used to show when a pod should be free again |
| `rerun_on_failure` | `true` if a request may be [repeated](load-balancer.md#when-something-goes-wrong) after its pod was lost. Without it, it is not |
| `port` | the port of the sidecar |

To add an API, add a line and apply the ConfigMap. The registry notices the change by
itself within about a minute.

## What it offers

| Address | Answer |
|---|---|
| `/status` | all nodes and pods with what they have, reserve and use |
| `/services` | the backend pods of each service with their state |
| `/resolve/<api>` | the service that handles an API |
| `/events/stream` | an open connection on which the registry reports pods that became free |
| `/metrics` | the same numbers for Prometheus |
| `/claim`, `/release`, `/quarantine` | used by the load balancer to reserve a pod, give it back, or take it out for a while |
| `/events/pod-state` | used by the sidecars to report their state |

## Watching it

```bash
REG=/api/v1/namespaces/pod-registry-9/services/scheduler-monitor:8080/proxy
kubectl get --raw $REG/services | python3 -m json.tool
```

In Grafana, the dashboard **Pod Registry** shows the capacity, reservation and use of each
node. Its numbers come from a second copy of the registry in the namespace `pod-registry`,
which Prometheus reads.
