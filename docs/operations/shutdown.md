# Switching off and on

For planned work on the power supply or the room, the whole cluster is switched off. This
takes about half an hour. For a single node, see [Draining a
node](../adding-a-node/draining.md).

## Switching off

**1. Tell the users,** and check that nothing is running: no pipeline in Airflow, and no
backup.

**2. Check that the cluster is healthy,** with [the short
check](checking.md#the-short-check). A cluster that is already damaged may not come back.

**3. Stop the applications,** so that nothing writes to the storage any more. Write down
the numbers of copies first:

```bash
kubectl get deploy -n corestack -o custom-columns=NAME:.metadata.name,COPIES:.spec.replicas \
  --no-headers > ~/copies.txt
cat ~/copies.txt

kubectl scale deploy --all -n corestack --replicas=0
kubectl scale deploy registry -n registry --replicas=0
kubectl get pods -n corestack          # wait until none is left, except completed jobs
```

PostgreSQL and Prometheus do not need this. They can handle being stopped.

**4. Tell Ceph not to repair anything,** because all disks are about to disappear:

```bash
ceph osd set noout
ceph osd set norebalance
```

**5. Switch off the nodes.** First those that are only workers, then the control-plane
nodes, and the Ceph admin host last. On each one:

```bash
sudo umount /mnt/cephfs /mnt/cephfs-hdd
sudo shutdown -h now
```

With the last two or three nodes, do not wait long between them. As soon as more than half
of the control-plane nodes are off, `kubectl` and `ceph` do not answer any more. This is
normal.

## Switching on

**1. The network first:** the switches have to run before the nodes start.

**2. Switch on all nodes,** shortly after one another. Each part waits for the others, so
the order does not matter. After some minutes:

```bash
kubectl get nodes          # all Ready
ceph -s                    # all MONs in quorum, all OSDs up
```

If `kubectl` does not answer, fewer than half of the control-plane nodes are up. Look at
the machines.

**3. Check network and time** on every node, because both can be wrong after a start:

```bash
ping -M do -s 8972 -c 3 192.168.100.<other node>
timedatectl | grep synchronized
```

If the nodes have to log in to a proxy, check this
[too](troubleshooting.md#the-proxy-does-not-let-anything-through). The backend needs it to
start.

**4. Let Ceph work normally again,** when all OSDs are `up`:

```bash
ceph osd unset norebalance
ceph osd unset noout
ceph -s                    # HEALTH_OK, all PGs active+clean
```

**5. Check the database:**

```bash
kubectl get cluster -n storage          # READY equals INSTANCES
```

**6. Start the applications again,** with the numbers from before:

```bash
kubectl scale deploy registry -n registry --replicas=1

while read -r name copies; do
  kubectl scale deploy "$name" -n corestack --replicas="$copies"
done < ~/copies.txt

kubectl get pods -n corestack -w
```

**7. Do the short check again,** and open the pages from outside.

## After a power failure

The nodes start by themselves if the BIOS is set to do so. Nobody had time to do the steps
above, so do the second half of this page carefully:

1. Steps 2 to 5 of [Switching on](#switching-on). Ceph and PostgreSQL repair what was
   interrupted. This can take some minutes longer than usual. If the flags of Ceph were
   not set, there is nothing to unset.
2. Look for pods that do not start, and for [nodes that are not
   ready](troubleshooting.md#a-node-is-not-ready).
3. Look for pipelines that were interrupted. Airflow marks their steps as failed after
   some minutes, and they have to be [started
   again](../how-it-works/failures.md#a-pipeline-that-is-running).
4. Check whether the last backup was completed. If not, [start one by
   hand](backup-and-restore.md#when-the-backup-fails).
