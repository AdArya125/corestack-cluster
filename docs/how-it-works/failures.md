# When something fails

Most failures need no action. This page shows what the cluster does by itself, in which
order and how fast, and where a person is still needed.

## A program stops

The node notices this at once and starts the container again in the same pod. If it keeps
stopping, the pause before the next try grows up to five minutes. This is shown as
`CrashLoopBackOff`.

A program can also hang without stopping. If the pod has a liveness check, this is found
too: after several wrong answers, the container is restarted.

Requests meanwhile go to the other pods of the service. A service with a single pod, such
as GeoServer, cannot be reached until it is ready again.

## A pod is deleted

The Deployment notices that one is missing and creates a new one, possibly on another
node. The new pod has a different name and address. Services and nginx [learn about it by
themselves](request.md#only-ready-pods-get-requests).

## A node fails

Nobody tells the cluster that a node has lost its power. Each part notices it in its own
way, when something does not answer any more. The times follow from the settings of the
cluster, so in a real case they are only approximate:

| After about | What happens |
|---|---|
| 0 seconds | requests to pods on this node get no answer. nginx gives up after 5 seconds and tries another pod |
| 10 to 80 seconds | access to CephFS, which may have paused, goes on. [Why it can take so long](../storage/performance.md#what-happens-when-a-part-fails) |
| 50 seconds | Kubernetes marks the node as `NotReady`. Its pods get no more requests |
| a few minutes | if the primary of PostgreSQL was there, [a replica has taken over](../database/failover-and-maintenance.md#when-an-instance-fails). Writing was not possible until then |
| 6 minutes | Kubernetes gives up waiting for the pods of the node and replaces them |
| 10 minutes | Ceph starts to rebuild the missing pieces, if there are [enough other storage nodes](../adding-a-node/role.md#storage-hosts) |
| 15 minutes | Prometheus raises the alert `KubeNodeNotReady` |

The five minutes before pods are replaced are on purpose. A node that only restarts is
back before, and nothing has to move.

**What is replaced and what is not:**

| Kind of pod | After the 6 minutes |
|---|---|
| single pods with their data on CephFS: GeoServer, the registry | start on another node, with the same files |
| single pods without data: RabbitMQ, Grafana | start on another node. Jobs waiting in RabbitMQ are lost |
| one per node: backend, Airflow | [stay `Pending`](scheduling.md#one-per-node). The copies on the other nodes do the work |
| tied to a disk: PostgreSQL, Prometheus | wait for their node. The other copies go on |

**What does not move by itself.** If the public host name points at the node that failed,
the services still run, but users cannot reach them under this name. The same goes for
`kubectl`, if the address of the Kubernetes API is on that node.

When the node is back, its pods start again, PostgreSQL and Ceph catch up, and the
`Pending` pods get their place. [Bringing the node
back](../adding-a-node/draining.md#bringing-the-node-back) lists what to check.

## How many nodes can fail

With three nodes, one. Three parts need more than half of their members, or two of three
pieces: the control plane of Kubernetes, the MONs of Ceph, and the files on CephFS. If a
second node fails, they stop until one is back. They do this to protect the data: a
minority cannot know whether the others are down or only cut off. Nothing that was stored
is lost by this alone.

More nodes change these numbers, but not for all parts in the same way, see [Choosing the
role](../adding-a-node/role.md).

## A pipeline that is running

Airflow and the backend are separate, so it depends on which side fails. This is what
happens to a step that is running at that moment:

| What fails | What happens to the step | What to do |
|---|---|---|
| the backend pod stops or restarts | the connection breaks, and the step fails at once | start a new run with `resume_exec` |
| the node of the backend pod loses its power | nobody closes the connection, so the step does not notice. It goes on waiting until its limit of two hours | mark it as failed in the Airflow page, then `resume_exec` |
| the scheduler pod that runs it | another scheduler notices after about 5 minutes that there is no sign of life, and marks the step as failed | `resume_exec` |
| PostgreSQL changes its primary | schedulers lose their connection and start again. Running steps can fail | look at the run afterwards, and if needed `resume_exec` |
| CephFS pauses | the step waits and goes on | nothing |
| the proxy or Earth Engine cannot be reached | the backend reports an error, and the step fails | try again later with `resume_exec` |

**Airflow does not repeat a failed step by itself.** A step can take hours and use a lot
of computing time, so a person should look at the reason first.

**The backend does not know that nobody is waiting any more.** If only the scheduler
failed, it still finishes the layer. The result is there, but was not recorded. For layers
from Earth Engine, the next run finds the finished images and uses them, so most of the
time is not lost.

**No step is run twice at the same time by mistake.** Its state is in the database, and
only one scheduler can change it.

### On the way through the load balancer

For requests that go through the [load balancer](../architecture/load-balancer.md), some
of these cases end better, because it can ask the pod what has happened:

| What fails | What happens to the request |
|---|---|
| the pod, before it got the request | it goes to another pod. The caller notices nothing |
| the connection, after the layer was finished | the stored answer is fetched. The caller notices nothing |
| the pod, while it is working | the request fails after less than a minute, and not only after two hours. It is not repeated |
| the pod registry | running requests go on. Waiting ones stay in the queue until the registry is back, and new ones are refused |
| the load balancer itself | waiting and running requests end with an error for the caller, because the queues are in its memory. A new pod starts with empty queues |

## What a person has to do

The cluster restarts, moves and repairs. It does not:

- **repair hardware.** A broken disk or node has to be replaced, see [Replacing a
  disk](../storage/maintenance.md#replacing-a-disk)
- **continue pipelines** that failed
- **undo mistakes.** A wrong delete is copied to all replicas at once. For this there are
  [backups](../database/restoring.md)
- **free space.** When a disk or volume is full, somebody has to decide what can go

To see whether everything is well again after a failure, use the [final
checks](../adding-a-node/draining.md#final-checks).
