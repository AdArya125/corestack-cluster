# A pipeline run

A pipeline is a good example of how the cluster works, because it uses nearly every part
of it. It runs for a long time, on several nodes at once, and leaves results in several
places.

This page follows one real run. The pipeline, `cs_5_year_dag_1`, computes map layers for
one tehsil and the years 2017 to 2023: land use, how it changed, and the health of trees.
What the layers mean is not important here. The question is what each part of the cluster
does.

## The parts

| Part | Its role in the run |
|---|---|
| [ingress-nginx](../architecture/ingress.md) | brings the user to the Airflow page |
| [Airflow webserver](../architecture/airflow.md#webserver) | shows the page, and writes the order to start into the database |
| [PostgreSQL](../database/index.md) | keeps the state of the run. All Airflow pods look there |
| [Airflow schedulers](../architecture/airflow.md#scheduler) | decide what runs next, and run it |
| [backend API](../architecture/backend.md) | does the computing |
| Google Earth Engine | computes the large images, outside of the cluster |
| [GeoServer](../architecture/geoserver.md) | publishes the finished layers as maps |
| [CephFS](../storage/index.md) | holds the pipeline file, the code of the backend, the logs and the layers |

Airflow and the backend share the work in a simple way: Airflow knows the order, and the
backend knows how to compute. For each step, Airflow sends one HTTP request and waits for
the answer.

## 1. The pipeline is defined

A pipeline is described in three YAML files: which algorithms there are, which address
each one has, and which datasets they read and write. They are uploaded in the Airflow
page, under **STACD > Initialize Workflow**.

STACD, a plugin in Airflow, finds the order from the datasets: an algorithm that needs a
dataset runs after the one that makes it. From this it writes a Python file, which Airflow
calls a DAG.

**In the cluster:** one webserver pod writes the file to the folder `airflow_dags` on
CephFS. All schedulers have this folder mounted and look into it every 15 seconds. So a
file written by one pod is known to all of them shortly after, on every node, without
being copied.

## 2. A user starts the run

The pipelines have no timetable. A user fills in the state, district, block and years in
the Airflow page and starts the run.

**In the cluster:** the request goes [through the ingress](request.md) to any of the
webserver pods. That pod does not start anything itself. It writes a row into the
`airflow` database: "this run is wanted". Then its work is done.

## 3. The schedulers share the steps

Every scheduler looks into the same database again and again for steps that are ready to
run. The one that finds a step first marks the row as its own, and the others leave it
alone. The database makes sure that two of them never take the same one.

These are the steps of the run, in order. Each algorithm is followed by a short step that
records the dataset it made:

```text
determine_execution_path
└─ Pan_India_MWS                      (existing dataset, looked up)
   └─ Admin_Boundary                  → Admin_Boundary_Asset
      └─ MWS_Layer                    → MWS_Boundaries
         └─ LULC_Algorithm            → LULC_Raster
            └─ Change_Detection       → Change_Detection_Asset
               ├─ Change_Detection_Vector → Change_Detection_Vector_Asset
               └─ Tree_Health_Raster      → Tree_Health_Raster_Asset
                  └─ Tree_Health_Vector   → Tree_Health_Vector_Asset
```

And this is where they ran. There was one scheduler on each of the three nodes, called A,
B and C here:

| Step | Scheduler | Started after | Took |
|---|---|---|---|
| `determine_execution_path`, `Pan_India_MWS` | A | 0 min | under 1 s each |
| `Admin_Boundary` | B | 0 min | 19 s |
| `Admin_Boundary_Asset` | A | 0 min | under 1 s |
| `MWS_Layer` | B | 0 min | 14 s |
| `MWS_Boundaries` | C | 1 min | under 1 s |
| `LULC_Algorithm` | B | 1 min | 1 min 58 s |
| `LULC_Raster` | A | 3 min | under 1 s |
| `Change_Detection` | B | 3 min | 17 min 20 s |
| `Change_Detection_Asset` | B | 20 min | under 1 s |
| `Change_Detection_Vector` | B | 20 min | 2 min 17 s |
| `Tree_Health_Raster` | B | 20 min | 26 min 20 s |
| `Change_Detection_Vector_Asset` | B | 22 min | under 1 s |
| `Tree_Health_Raster_Asset` | C | 46 min | under 1 s |
| `Tree_Health_Vector` | B | 46 min | 1 min 1 s |
| `Tree_Health_Vector_Asset` | A | 47 min | under 1 s |

One run, 16 steps, three nodes. Nobody decided this beforehand. That B got most of the
long steps is chance, and another run looks different. Two steps ran at the same time
where the order allowed it, after `Change_Detection`. Between two steps there was a pause
of at most one second.

## 4. A step calls the backend

Take `LULC_Algorithm`. The scheduler starts it as a process in its own pod, and the
process does this:

1. It looks up the address of the algorithm in the `stacd_catalog` database. It can be
   changed there without touching the pipeline.
2. It sends a request to `http://corestack-api-service/api/v1/lulc_clip/`, with the place
   and the years. A token in the request shows the backend that it comes from Airflow.
3. It waits for the answer, for up to two hours.

**In the cluster:** the name `corestack-api-service` leads to [one of the backend
pods](request.md#from-pod-to-pod), on any node. From now on, the step on one node waits
for a pod that may be on another.

This is the direct way. There is a second one through the [load
balancer](../architecture/load-balancer.md), which first looks for a free pod and lets the
request wait in a queue if there is none. [Sharing the backend](load-balancing.md) shows
the same kind of request on that way.

## 5. The backend computes

One of the eight workers in that pod takes the request and keeps it until the layer is
finished. It checks the token, and then computes in one of two ways:

| `compute` | Where the computing happens | What the cluster does |
|---|---|---|
| `gee` (default) | on Google Earth Engine | sends the jobs through the proxy and asks once a minute whether they are finished |
| `local` | in the backend pod | reads the base data from CephFS and uses the CPU and memory of this node |

The run on this page used Earth Engine. This is why it took 47 minutes, although the
cluster had little to do.

For the land use layer, the worker then:

1. cuts the tehsil out of the image for all of India, for each year, as a job on Earth
   Engine. If the result is already there from an earlier run, this is skipped;
2. writes an entry for each layer into the database `corestack_db`;
3. lets Earth Engine export each year as an image file to Google Cloud Storage;
4. fetches the files and hands them to GeoServer, if the request asks for it and the
   tehsil is marked as active;
5. answers with the ids of the new layers.

**In the cluster:** the code for this is not in the image of the pod. All backend pods
read it from [the same folder on
CephFS](../architecture/backend.md#the-code-comes-from-cephfs), so they always run the
same version.

## 6. The result is recorded

The step receives the answer and writes into `stacd_catalog` what was run, with which
version and with which result. The ids go to the next step through the database, which may
run on another node.

The short step after it enters the new dataset, with a version number and the id of the
run. So it can be found out later which run and which algorithm made a layer.

## Where everything ends up

| What | Where | Which node has it |
|---|---|---|
| state of the run and of each step | PostgreSQL, `airflow` | all, as copies |
| versions, results and their origin | PostgreSQL, `stacd_catalog` | all, as copies |
| list of layers in the backend | PostgreSQL, `corestack_db` | all, as copies |
| log of each step | CephFS, `airflow_logs` | all, in pieces |
| published layers | CephFS, data directory of GeoServer | all, in pieces |
| computed images | Earth Engine and Google Cloud Storage | none, outside of the cluster |

Nothing is left in the pods. All of them could be deleted after the run, and nothing would
be lost. During the next night, [the backup](automatic-jobs.md#the-nightly-backup) copies
the databases and files to the hard disks.

Because the logs are on CephFS, the Airflow page can show the log of any step, no matter
which scheduler ran it and whether that pod still exists.

## When a step does not succeed

The answer of the backend decides:

| Answer | The step is | Meaning |
|---|---|---|
| 2xx | successful | the layer was computed |
| 400 | skipped | the request was not valid, for example a wrong parameter |
| 404 | skipped | there is no data for this place or these years |
| anything else | failed | the computation failed, or the token was refused |
| no answer within two hours, or no connection | failed | the backend took too long or could not be reached |

- **A failed step is not repeated.** What depends on it does not run. Other branches go
  on.
- **A skipped step does not stop the run.** Its dataset is not recorded, but later steps
  still run.

To continue a failed run, start a new one for the same place and years with
`execution_type` set to `resume_exec`. It begins with the algorithms that failed. Images
that Earth Engine had already finished are used again.

What happens when a node or a pod fails in the middle of a run is described under [When
something fails](failures.md#a-pipeline-that-is-running).

## Following a run

In the Airflow page, the **Graph** view shows the state of every step, and **Logs** what
it did. From a node, these show the same from the side of the cluster:

```bash
# the schedulers and the backend, with their nodes
kubectl get pods -n corestack -o wide \
  -l 'app in (airflow-scheduler,corestack-backend-api)'

# how busy they are
kubectl top pods -n corestack -l 'app in (airflow-scheduler,corestack-backend-api)'

# the log files of a pipeline
ls /mnt/cephfs/corestack/stacd/airflow_logs/dag_id=<pipeline>/
```
