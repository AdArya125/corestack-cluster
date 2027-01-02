# Sharing the backend

Many requests for layers can come at once, and each one keeps a backend pod busy for
minutes or hours. This page shows how the [load
balancer](../architecture/load-balancer.md) and the [pod
registry](../architecture/pod-registry.md) share such requests between the pods, with a
real run as the example.

The pipelines that produce layers call the backend
[directly](pipeline-run.md#4-a-step-calls-the-backend). This run used the pipeline
`minitest9_lb_test`, which sends the same kind of requests through the load balancer.

## The question

Airflow sent 12 requests at the same moment. There were two backend pods, A and B, and
each works on one request at a time. So 2 could start, and 10 had to wait. Who decides
which one comes next, and where it goes?

## What happened

| Place in the queue | Pod | Waited | Worked on |
|---|---|---|---|
| 1 | A | 0 s | 12 s |
| 2 | B | 0 s | 12 s |
| 3 | A | 12 s | 4 s |
| 4 | B | 12 s | 9 s |
| 5 | A | 16 s | 10 s |
| 6 | B | 21 s | 12 s |
| 7 | A | 26 s | 9 s |
| 8 | B | 33 s | 13 s |
| 9 | A | 35 s | 11 s |
| 10 | A | 45 s | 10 s |
| 11 | B | 45 s | 6 s |
| 12 | B | 52 s | 8 s |

All 12 were successful. The last one was finished after one minute.

Three things can be seen in the table:

- **The order was kept.** They started exactly in the order in which they stood in the
  queue.
- **No pod had two requests, and no pod was idle** while others waited. Each request
  started at the moment when a pod became free. The third waited as long as the first was
  worked on.
- **The pods were not used in turn.** Requests 9 and 10 both went to pod A, because B was
  still busy. What counts is who is free, not whose turn it is.

## One request, step by step

This is the way of request 3:

| Time | What happens | Done by |
|---|---|---|
| 0 s | the request arrives. Its API is known and belongs to the service | load balancer, which asks the registry |
| 0 s | it is put into the queue | load balancer |
| 0 s | "is a pod free?" No, both are reserved for 1 and 2. It stays in the queue | registry |
| 12 s | pod A has finished request 1 and reports free | sidecar in pod A |
| 12 s | the registry sends the event "a pod became free" | registry |
| 12 s | pod A is reserved, and request 3 is taken out of the queue | load balancer and registry |
| 12 s | the request reaches pod A, which reports busy | sidecar |
| 16 s | the backend has finished. The answer goes back to Airflow, and pod A reports free | sidecar |

Between 0 and 12 seconds, nothing was done for this request. Nobody asked again and again
whether a pod is free. The report of pod A set everything in motion.

## Compared with the direct way

| Question | Direct, through the Service | Through the load balancer |
|---|---|---|
| Who chooses the pod? | the network rules on the node, [at random](request.md#from-pod-to-pod) | the registry, among the free ones |
| Where does a request wait? | inside a pod, where it cannot be seen | in a queue that can be looked at |
| In which order? | none | first come, first served |
| If the pod cannot be reached | the request fails | another pod is tried |
| If the answer is lost on the way | the request fails, although the work was done | the stored answer is fetched |
| How many at once for each pod? | eight, one for each worker | one |
| More requests than the pods can take | they wait until Airflow's limit of two hours | after 50 minutes in the queue, they end with a clear error |

The random choice costs time when requests are long. With the same 12 requests and two
pods that work on one at a time, choosing at random would take about 70 seconds on average
instead of 60, because one pod often gets more than its share while the other has nothing
to do. This is a calculation with the times from the table, not a measurement.

With one short request after another, there is no difference. Then a pod is always free.

## Watching a run

Start `minitest9_lb_test` in the Airflow page with more requests than there are pods. The
step `watch_load_balancer` writes down every two seconds what waits and what runs.
Shortened, it looks like this:

```text
+ 2.4s  queue=10  pods: A=busy  B=busy
+16.5s  queue=7   pods: A=busy  B=busy
+36.9s  queue=3   pods: A=busy  B=busy
+61.3s  queue=0   pods: A=free  B=free
```

The step `summary` shows the pod, the time in the queue and the result of every request.
How to look at the queues and the pods directly is described on the pages of the [load
balancer](../architecture/load-balancer.md#watching-it) and the [pod
registry](../architecture/pod-registry.md#watching-it).
