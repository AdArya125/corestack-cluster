# How work is spread

Different parts decide where something runs. Each one answers a different question:

| Who decides | Question | How often |
|---|---|---|
| Kubernetes | On which node does a pod run? | when a pod is created |
| Airflow | Which scheduler runs a step, and when? | for every step of a pipeline |
| the network rules on each node | Which backend pod gets a request on the direct way? | for every connection |
| the load balancer | Which backend pod gets a request, and which request comes first? | when a request arrives or a pod becomes free |

## Kubernetes: which node gets a pod

When a pod is created, the Kubernetes scheduler goes through all nodes in two rounds.

**First it drops the nodes that are not possible:**

- not enough memory or CPU left for what the pod **requests**. What is really in use does
  not count, only the sum of all requests on the node
- the pod needs a GPU, and all GPUs of the node are taken
- its volume is on the disk of another node
- a rule forbids it, such as "one per node"
- the node is marked as not usable, for example while it is being
  [drained](../adding-a-node/draining.md)

**Then it rates the ones that are left** and takes the best. Among other things, nodes
with more free space and nodes that already have the image get more points.

If no node is left after the first round, the pod waits as `Pending` and is tried again
when something changes. `kubectl describe pod` shows for how many nodes each reason
applied.

**The decision is final.** A pod stays on its node until it ends. Kubernetes does not move
it when the node becomes busy, or when a better node is added.

### One per node

The backend and Airflow use the rule `topologySpreadConstraints` with `maxSkew: 1`. It
says: the number of copies on any two nodes may differ by one at most. So the first copies
each go to a node of their own, and only when every node has one, a second is allowed
somewhere.

It counts the nodes that exist, not those that work. If one of three nodes is down, its
copy is not started on one of the other two, because one node would then have two copies
and another none. It waits until the node is back. The remaining copies do the work
meanwhile.

### Pods without a request

If a pod does not say how much memory it needs, Kubernetes treats it as needing nothing.
It can then be placed on a node that is nearly full. When the memory of a node runs out,
such pods are also the first to be stopped. So every new service should have a [memory
request](../integration/deploying-a-backend.md#memory-and-cpu).

## Airflow: which scheduler runs a step

All schedulers do the same thing in a loop: look into the database for steps whose turn it
is, reserve some of them, and run them as processes in their own pod. The reservation is a
lock on the row in the database. This way they share the work without talking to each
other, and a scheduler that is added or missing needs no setting.

A step waits until all of these have room:

| Limit | Value | Counts |
|---|---|---|
| `PARALLELISM` | 64 | steps running in one scheduler |
| default pool | 128 | steps running in all schedulers together |
| `MAX_ACTIVE_TASKS_PER_DAG` | 32 | steps running for one pipeline, over all its runs |
| `MAX_ACTIVE_RUNS_PER_DAG` | 24 | runs of one pipeline at the same time |

Steps of a pipeline use very little in the scheduler itself, because they mostly wait for
the backend. So one scheduler can have many at once.

## The backend: which pod computes

Each backend pod has eight workers, and each worker handles one request from beginning to
end. So the backend can compute

> 8 × the number of backend pods

layers at once, 24 with three pods. This is less than Airflow may start. It is the real
limit when many pipelines run.

Each request goes to a [random pod](request.md#from-pod-to-pod). If all eight workers of
that pod are busy, the request waits there, even if another pod has a free one. The step
in Airflow does not see the difference between waiting and computing, and its limit of two
hours includes both.

**Through the load balancer,** requests do not go to a random pod. They wait in one queue
for all pods of the service, and each pod gets the next one when it is free. The order is
kept, and no pod is idle while something waits. These pods work on one request at a time,
so as many layers are computed at once as there are pods behind the load balancer. See
[Sharing the backend](load-balancing.md).

## What limits what

For many pipelines at the same time, in the order in which the limits are usually reached:

| Limit | How to see it | What helps |
|---|---|---|
| Google Earth Engine | jobs wait in its own queue | fewer runs at once |
| memory for local computing | `kubectl top nodes` | fewer runs at once, or another node |
| workers of the backend | steps are `running` in Airflow, but nothing new appears in the log of the backend | more backend pods, one for each node |
| limits of Airflow | steps stay `queued` or `scheduled` | raise the limits, after the backend has room |

Raising the limits of Airflow alone does not make anything faster. The requests then only
wait in the backend instead of in Airflow.

With another node, raise the number of backend and scheduler pods [by
one](../adding-a-node/workloads.md#one-copy-per-node). Each node then adds eight more
layers at once.
