# Troubleshooting

## How to start

**1. How large is the problem?** This saves the most time. Is it one pod, all pods on one
node, one service, or everything?

```bash
kubectl get nodes
kubectl get pods -A -o wide | grep -vE 'Running|Completed'
```

| What is affected | Look first at |
|---|---|
| one pod or one service | [the pod](../integration/checklist.md#when-it-does-not-work): its events and its log |
| everything on one node | [the node](#a-node-is-not-ready), its network, its clock, its disk |
| everything that stores files | [Ceph](../storage/maintenance.md#is-everything-all-right) |
| everything that uses the database | [PostgreSQL](../database/failover-and-maintenance.md#checking-the-state) |
| everything that needs the internet | [the proxy](#the-proxy-does-not-let-anything-through) |
| all pages from outside, but not from a node | the host name, or the node it points at |
| `kubectl` itself | the control plane, or the node that the API address points at |

**2. What has changed?** Most problems begin with a change: an update, a restart, a new
manifest. These show the last ones:

```bash
kubectl get events -A --sort-by=.lastTimestamp | tail -30
kubectl get pods -A --sort-by=.metadata.creationTimestamp | tail -15
uptime                     # on each node: was it restarted?
```

**3. Understand, then act.** Restarting a pod often helps, and destroys the traces. Save
its log first:

```bash
kubectl logs <pod> -n <namespace> --previous > before.log
kubectl describe pod <pod> -n <namespace> > describe.txt
```

## A node is not ready

`kubectl describe node <node>` shows under `Conditions` what is wrong:

| Condition | Meaning |
|---|---|
| all are `Unknown` | the node does not report any more. It is off, cut off from the network, or its kubelet has stopped |
| `DiskPressure` is `True` | the system disk is nearly full, see [Disk space](disk-space.md) |
| `MemoryPressure` is `True` | memory is running out. `kubectl top pods -A --sort-by=memory` shows who uses it. Ceph uses memory too, but is not in this list |
| `Ready` is `False` | the message next to it gives the reason, often the container runtime or the pod network |

If the node can be reached with `ssh`:

```bash
systemctl status kubelet containerd
sudo journalctl -u kubelet --since "30 min ago" | tail -50
ip -br addr                         # do both cards have their address?
```

If it cannot be reached, try its address on the **other** network. If that works, only one
card has a problem. If neither works, somebody has to go to the machine.

**All nodes are not ready at the same time.** Then it is probably the node network, and
not the nodes. If their addresses come from DHCP, check whether they still have them.

What happens by itself while a node is away is described under [When something
fails](../how-it-works/failures.md#a-node-fails).

## Network

### Small things work, large ones hang

`ping` and short requests work, but copying files hangs, Ceph MONs leave the quorum, or a
page loads only partly. Then large packets are lost on the way. Test every pair of nodes:

```bash
ping -M do -s 8972 -c 3 192.168.100.<other node>
```

If this fails, a card or the switch is not set to [jumbo
frames](../architecture/nodes-and-networks.md#jumbo-frames). It can happen after work on
the switch.

### The storage network is slow

It reaches only about 1 Gbit/s. Then the traffic probably takes the wrong card. The
hardware address shown here has to belong to the 10GbE card of the other node:

```bash
ip neigh show 192.168.100.<other node>
```

If it belongs to the other card, the [ARP
settings](../architecture/nodes-and-networks.md#host-settings-the-network-depends-on) are
missing on that node. Set them, and forget the learned address:

```bash
sudo ip neigh flush dev <10GbE card>
```

### Names are not found, or only sometimes

Errors such as `Temporary failure in name resolution`, or requests that take exactly some
seconds longer. Look at CoreDNS. Its pods have to be ready, on different nodes:

```bash
kubectl get pods -n kube-system -l k8s-app=kube-dns -o wide
```

If names are only missing on one node, the pods there cannot reach CoreDNS on another
node. Then it is a problem of the pod network.

### A pod answers, but its Service does not

On one node, a request to the address of the pod works, and one to the address of the
Service does not. Then the rules of kube-proxy on this node are out of date. Restart it
there:

```bash
kubectl get pods -n kube-system -l k8s-app=kube-proxy -o wide
kubectl delete pod -n kube-system <kube-proxy pod of this node>
```

### 502 errors that come and go

If they only concern pods on one node, NetworkManager may be removing the routes to them.
`nmcli device status` must show all `cali...` devices as `unmanaged`. If not, the file
[`calico.conf`](../architecture/nodes-and-networks.md#host-settings-the-network-depends-on)
is missing on this node.

## The clocks differ

Many parts compare times from different nodes. If one clock is a minute off, this looks
like something else entirely. For example, Airflow reports `The scheduler does not appear
to be running`, although it is.

On every node:

```bash
timedatectl | grep synchronized       # yes
date -u
```

The line `NTP service: active` says nothing about this. It only means that the program
runs. Which server to use is described under
[Time](../adding-a-node/preparing-the-os.md#2-time).

## The proxy does not let anything through

Pods do not start because images or packages cannot be downloaded. Typical messages are
`302 Moved Temporarily` while pulling an image, or `Clearsigned file isn't valid, got
'NOSPLIT'` from `apt`. In both cases the proxy sends its login page instead of the file,
because the login of this node has ended.

Only a real download proves that the proxy works:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -x http://<PROXY>/ \
  http://archive.ubuntu.com/ubuntu/dists/jammy/InRelease       # 200
```

Log in again on the node, see [Outbound
access](../adding-a-node/preparing-the-os.md#1-outbound-access). Pods in
`CrashLoopBackOff` only try again every five minutes. Delete them to start them at once.

**To test without the proxy,** all of these variables have to be removed, in lower and
upper case. Otherwise some programs still use it:

```bash
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY
```

## Pods

[The pod does not run](../integration/checklist.md#the-pod-does-not-run) explains each
status. Some cases that only the operator can solve:

| Problem | Cause and solution |
|---|---|
| a pod stays in `Terminating` | its node is gone, or its program hangs while reading a file. If the node is gone for good: `kubectl delete pod <pod> -n <namespace> --grace-period=0 --force`. Never do this for a database while its node may still be running |
| `too many open files`, although the program opens few | the limit for the whole node is reached. Check `sysctl fs.inotify.max_user_instances`, which has to be 1024 |
| a pod waits for a volume: `Multi-Attach`, or `volume node affinity conflict` | a local volume is on another node. The pod can only run there |
| after a change, pods of the new version stay `Pending` | with one pod per node, there is no free node for an additional one. Wait until an old one has stopped, or look whether a node is missing |
| `OOMKilled` while copying files | written data that is not yet on the disks counts as memory. Raise the limit |

## Airflow

| Problem | Cause and solution |
|---|---|
| the page shows 503 | the webserver is not ready until a scheduler has given a sign of life. Look at the scheduler pods |
| a pipeline does not appear | wait 15 seconds, then look for a red message at the top of the page. It shows an error in the file |
| all steps fail at once with 401 | the token for the backend is no longer valid. Start the [rotation](../architecture/token-rotation.md#if-it-breaks) by hand |
| a step is `running` for hours, and the backend does nothing | its backend pod was lost, see [A pipeline that is running](../how-it-works/failures.md#a-pipeline-that-is-running) |
| a step is skipped and not failed | the backend has answered 400 or 404. The reason is in the log of the step |
| the schedulers restart | the database was not reachable for a moment. They start again by themselves |

## A program cannot be stopped

A process that ignores even `kill -9` waits for the kernel, usually for a disk, a network
folder or the firmware. It has the state `D`:

```bash
ps -eo state,pid,etime,comm | awk '$1=="D"'
```

Some of them for a moment are normal. If the same one is there for minutes, find out what
it waits for:

```bash
sudo cat /proc/<pid>/stack
```

Names with `ceph` in the output point to
[Ceph](../storage/maintenance.md#common-problems). If it is the firmware or a driver, only
a restart of the node helps. This happened here with the fan sensors of the Dell machines,
which is why this [driver is switched off](../architecture/monitoring.md#node-exporter).

A load far above the number of CPUs, while the CPUs are nearly idle, is a sign of such
processes.

## System services on the nodes

```bash
systemctl --failed
```

| Service | Cause and solution |
|---|---|
| `logrotate` | two rules for the same file, often after an update of `ceph-common`. `sudo logrotate -d /etc/logrotate.conf` names it. See [Prepare the host](../adding-a-node/adding-to-ceph.md#1-prepare-the-host-new-node) |
| `ceph-...` | a Ceph daemon. `ceph orch ps` shows it, `ceph orch daemon restart <name>` starts it again |

## Asking for help

If it stays unclear, collect this before changing anything else, and write down the time
at which it began:

```bash
kubectl get nodes,pods -A -o wide > pods.txt
kubectl get events -A --sort-by=.lastTimestamp > events.txt
ceph -s > ceph.txt; ceph health detail >> ceph.txt
```
