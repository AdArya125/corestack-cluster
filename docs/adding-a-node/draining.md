# Draining a node and final checks

Draining moves the pods off a node, so that it can be rebooted, repaired or [given another
role](joining-kubernetes.md#turning-a-worker-into-a-control-plane-node) without cutting
off work in the middle. The [final checks](#final-checks) at the end are for every node
that enters service: a new one, or one that comes back.

**Take down one node at a time.** Wait until everything is healthy again before starting
with the next one. The stored files and, with three members, etcd and the MONs can only do
without one node.

## What happens to the pods

| Workload | While the node is drained |
|---|---|
| backend API, backend worker, Airflow webserver, Airflow scheduler | the copy on this node stops, and the others carry on. With one copy per node it does not start elsewhere: the replacement stays `Pending` until the node is back |
| GeoServer, RabbitMQ, registry, Grafana, Alertmanager | start on another node, and are not available until they are up there |
| PostgreSQL | the instance waits for its node, because its data is on that node's disk. If it was the primary, another instance takes over |
| Prometheus | the replica waits for its node, for the same reason. The others keep collecting |
| per-node services (DaemonSets) | keep running until the node shuts down |

`Pending` pods are therefore normal during a drain.

Ceph is not affected by a Kubernetes drain. Its daemons run on the host itself and stop
only when the host does.

## Before draining

1. **The cluster is healthy:**

    ```bash
    kubectl get nodes                      # all Ready
    kubectl get cluster -n storage         # READY equals INSTANCES
    ceph -s                                # HEALTH_OK, all PGs active+clean
    ```

2. **No pipeline and no backup is running.** Airflow tasks run inside the scheduler pods, and
   a task that is cut off fails and is not retried. In the Airflow UI, check under
   **Browse > Task Instances** that nothing is `running` or `queued`. Also keep clear of the
   [nightly backup](../architecture/backups.md).

3. **Nothing exists only on this node.** Node-local volumes stay behind when their pod has to move.
   This lists them with the node they belong to:

    ```bash
    kubectl get pv -o custom-columns='CLAIM:.spec.claimRef.name,CLASS:.spec.storageClassName,NODE:.spec.nodeAffinity.required.nodeSelectorTerms[*].matchExpressions[*].values[*]'
    ```

    Volumes of PostgreSQL and Prometheus are fine, because other nodes have their own copies. For any
    other volume on this node, find out what uses it first.

4. **Ceph can do without the host:**

    ```bash
    ceph orch host ok-to-stop <host>
    ```

    If it answers that the active MGR runs there, enter `ceph mgr fail`, wait a few seconds
    and ask again.

5. **It is clear what else depends on the node's address.** If the public host name points at this
   node, users cannot reach the cluster while it is down. The same goes for the Kubernetes API if
   `kubectl cluster-info` shows this node's address. Plan a short interruption in both cases.

## Draining

```bash
kubectl drain <node> --ignore-daemonsets --delete-emptydir-data
```

The command first marks the node, so that no new pods are placed on it, and then removes
the pods one by one. `--delete-emptydir-data` is needed because some pods use temporary
volumes. Their content is lost, which is what those volumes are for.

These messages can appear:

| Message | What it means |
|---|---|
| `Cannot evict pod as it would violate the pod's disruption budget` | the pod is protected for now, and the command tries again by itself. For the PostgreSQL primary, this lasts until another instance has taken over, which can take a few minutes |
| `cannot delete Pods that declare no controller` | a pod was started by hand and would not come back. Find out whose it is. `--force` deletes it for good |

## During the work

If the host is going to be down for a while, tell Ceph not to rebuild its data elsewhere.
Otherwise it may start doing so [about ten minutes](role.md#storage-hosts) after the host
goes down:

```bash
ceph osd set noout
```

Then reboot or repair the node. File access can pause for some seconds when the host's
Ceph daemons stop.

While `noout` is set, `ceph -s` shows a warning. This is expected.

## Bringing the node back

1. Wait until the node is `Ready` and its OSDs are `up`:

    ```bash
    kubectl get nodes
    ceph osd tree
    ```

2. Allow Ceph to rebuild again, if `noout` was set:

    ```bash
    ceph osd unset noout
    ```

3. Allow pods on the node again. The `Pending` ones start now:

    ```bash
    kubectl uncordon <node>
    ```

4. Go through the final checks.

Pods that moved to another node stay there. This does no harm.

## Final checks

Do these for a new node after all the steps of this section, and for a node that comes
back.

**Kubernetes**

```bash
kubectl get nodes                                      # Ready, without SchedulingDisabled
kubectl get pods -A -o wide --field-selector spec.nodeName=<node>       # all ready
kubectl get pods -A --field-selector 'status.phase!=Running,status.phase!=Succeeded'
```

The last command has to print `No resources found`. A pod that is still `Pending` tells
why under `Events` in `kubectl describe pod`.

**Storage and database**

```bash
ceph -s                                # HEALTH_OK, all PGs active+clean
kubectl get cluster -n storage         # READY equals INSTANCES
```

If the node has a backend pod, check that shared files can be read there:

```bash
kubectl exec -n corestack <backend pod on the node> -- ls /core-stack-backend
```

**On the node itself**

```bash
timedatectl | grep synchronized                     # yes
ping -M do -s 8972 -c 3 192.168.100.<other node>    # for every other node
swapon --show                                       # prints nothing
uptime                                              # load is not unusually high
```

**From outside the node**

```bash
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' \
  http://192.168.100.<N>/airflow/health             # 200
```

**Monitoring.** In Grafana, open **Explore** and run this query. `kubelet` and
`node-exporter` have to show the value 1:

```text
up{instance=~"<NODE_IP>:.*"}
```
