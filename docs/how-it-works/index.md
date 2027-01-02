# How it works

The [Architecture](../architecture/index.md) pages describe each part of the cluster. This
section shows how the parts work together: what happens from the moment a user clicks
something until the result is stored, and what happens when a part is missing.

| Page | Question it answers |
|---|---|
| [A request](request.md) | How does a request get from a browser to a pod, and how do pods reach each other? |
| [A pipeline run](pipeline-run.md) | What does each part of the cluster do during a real job? |
| [How work is spread](scheduling.md) | Who decides where something runs, and how much runs at once? |
| [Sharing the backend](load-balancing.md) | How do the load balancer and the pod registry share long requests between the pods? |
| [What runs by itself](automatic-jobs.md) | Which jobs run without anyone starting them, and by which rules? |
| [When something fails](failures.md) | What happens in the first seconds and minutes, and what has to be done by hand? |

How the storage was chosen, with the measurements, is described under [Alternatives we
tested](../storage/alternatives/index.md).

## The ideas behind it

The same few ideas appear on all of these pages.

**No node is special.** Each one accepts requests from outside, and most pods can run on
any of them. Adding a node gives all of them more room.

**Programs and data are apart.** A pod keeps nothing that matters. Files are on
[CephFS](../storage/index.md) and records in [PostgreSQL](../database/index.md), and both
can be reached from every node. That is why a pod can be stopped on one node and started
on another.

**Names instead of addresses.** Pods come and go, and their addresses change. Programs use
the name of a Service, and the cluster finds a pod that is ready.

**The wanted state is written down.** A manifest says "three copies, one per node".
Kubernetes compares this with what is there all the time, and corrects the difference.
Nobody has to notice that a pod has stopped.

**Several copies take over for each other.** For some parts all copies work at once, such
as the backend. For others one leads and the rest wait, such as the database. After a
failure, the first kind goes on, and the second kind needs a moment to choose a new
leader.
