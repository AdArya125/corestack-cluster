# Building the Ceph cluster

This page builds a Ceph cluster on machines that have an operating system and the storage
network. Kubernetes is not needed yet. The versions here are Ceph 20.2.4 on Ubuntu 22.04.

Everything runs as root. The first machine becomes the **admin host**, where the `ceph`
commands are entered later.

| Before starting | Why |
|---|---|
| at least three machines with an empty disk each | the pieces of 2+1 need three hosts |
| final host names | Ceph uses them exactly as `hostname` prints them, and they are hard to change later |
| storage network with [jumbo frames](../architecture/nodes-and-networks.md#jumbo-frames) working | MONs lose each other when large packets are dropped |
| the same time on all machines | the MONs need clocks that agree within a fraction of a second |

## 1. Prepare every machine

Do step 1 of [Adding the node to
Ceph](../adding-a-node/adding-to-ceph.md#1-prepare-the-host-new-node) on each of them:
podman, LVM, the proxy for podman, and `ceph-common`.

On the first machine, also install `cephadm`, in the same version:

```bash
VERSION=20.2.4
sudo curl -fsSL -o /usr/local/sbin/cephadm \
  https://download.ceph.com/rpm-$VERSION/el9/noarch/cephadm
sudo chmod 755 /usr/local/sbin/cephadm
```

The file is a Python program. It also runs on Ubuntu, although it is in a folder for
another distribution.

## 2. Start the cluster on the first machine

```bash
sudo cephadm --image quay.io/ceph/ceph:v$VERSION bootstrap \
  --mon-ip 192.168.100.<N> \
  --cluster-network 192.168.100.0/24 \
  --skip-monitoring-stack
```

- `--mon-ip` is the address of this machine on the storage network. The network of this
  address also becomes the one for clients.
- `--image` sets the version. Without it, `cephadm` takes the one it was built for.
- `--skip-monitoring-stack` leaves out Ceph's own Prometheus and Grafana. The cluster has
  its own, and both would want port 9100 for `node-exporter`.

At the end, the command prints the address and the first password of the Ceph dashboard.

**Do not let Ceph take disks by itself.** Without this, it can use every empty disk it
finds, also on machines that are added later:

```bash
sudo ceph orch apply osd --all-available-devices --unmanaged=true
```

## 3. Allow keys that the kernel can use

Ceph 20 creates AES-256 keys. The CephFS client in the Linux kernel 6.8 cannot use them,
and mounting fails with `error 524`. The older AES-128 keys have to be allowed next to
them:

```bash
sudo ceph mon set auth_allowed_ciphers aes,aes256k
```

Only the keys of the two CephFS clients are made this way, see [Connecting Kubernetes and
the nodes](connecting.md#access-keys). All Ceph daemons use AES-256. Ceph now shows three
warnings that begin with `AUTH_INSECURE`. They are expected here and can be hidden:

```bash
sudo ceph health mute AUTH_INSECURE_KEYS_ALLOWED --sticky
sudo ceph health mute AUTH_INSECURE_KEYS_CREATABLE --sticky
sudo ceph health mute AUTH_INSECURE_CLIENT_KEY_TYPE --sticky    # after creating the keys
```

`--sticky` keeps a warning hidden when its details change.

## 4. Add the other machines

For each machine, do steps 2 and 3 of [Adding the node to
Ceph](../adding-a-node/adding-to-ceph.md#2-let-cephadm-log-in). Then list them:

```bash
sudo ceph orch host ls
```

**A second admin host.** The key for the `ceph` command is only on hosts with the label
`_admin`, at first only the first machine. Give it to one more, so that Ceph can still be
managed when the first is down:

```bash
sudo ceph orch host label add <host> _admin
```

**Without sudo.** To let a group of users run `ceph`, set the owner and the mode of the
key file. `cephadm` then keeps them that way:

```bash
sudo ceph orch client-keyring set client.admin label:_admin 0:<group number> 640
```

The group number has to mean the same group on all admin hosts. Everyone in it has full
control over Ceph.

## 5. MONs and MGRs

```bash
sudo ceph orch apply mon --placement="<host 1>,<host 2>,<host 3>"
sudo ceph orch apply mgr --placement=2
sudo ceph -s
```

The MONs are tied to named hosts, because the clients have their addresses in their
settings. How many there should be is explained under [Choosing the
role](../adding-a-node/role.md#why-the-number-has-to-be-odd). The MGRs may run on any
host.

## 6. Memory for the OSDs

By default, `cephadm` gives the OSDs 70% of the memory of a machine, because it assumes
that the machine does nothing else. Nodes that also run Kubernetes need a smaller share.
Kubernetes does not see what Ceph uses, and would place pods in memory that is already
taken.

```bash
sudo ceph config set mgr mgr/cephadm/autotune_memory_target_ratio 0.2
```

`cephadm` divides this share between the OSDs of each machine, after taking off what the
other Ceph daemons need. An OSD should not get less than 4 GiB. More memory makes reading
faster, because the OSD keeps more in its cache.

## 7. Add the disks

Each disk becomes an OSD, with a **device class** that decides its tier. Choose the names
now, because the rules refer to them. This cluster uses `nvme-tier1` and `hdd`.

An own name such as `nvme-tier1`, instead of the one that Ceph would choose, has a reason.
If another kind of fast disk is added later, it gets its own class, and Ceph does not
start to move existing data to it.

Prepare and add the disks as described under [Prepare the
disks](../adding-a-node/adding-to-ceph.md#4-prepare-the-disks-new-node) and [Add the
disks](../adding-a-node/adding-to-ceph.md#5-add-the-disks).

Then create the rule that keeps three full copies on the fast disks, and make it the
default for new pools:

```bash
sudo ceph osd crush rule create-replicated \
  replicated-nvme-tier1 default host nvme-tier1

sudo ceph osd crush rule dump replicated-nvme-tier1 | grep rule_id
sudo ceph config set global osd_pool_default_crush_rule <rule_id>
```

Ceph has a small pool of its own, `.mgr`. Move it to the rule as well, so that it does not
spread over the slow disks:

```bash
sudo ceph osd pool set .mgr crush_rule replicated-nvme-tier1
```

## 8. Check it

```bash
sudo ceph -s              # HEALTH_OK, all MONs in quorum, all OSDs up and in
sudo ceph osd tree        # each disk under its host, with the right class
sudo ceph versions        # one version for all daemons
```

The cluster now has disks but no filesystem. Go on with [Filesystems and
tiers](filesystems.md).

## Dashboard and metrics

```bash
sudo ceph mgr module enable prometheus

sudo ceph config set mgr mgr/dashboard/url_prefix ceph-dashboard
sudo ceph config set mgr mgr/dashboard/standby_behaviour error
sudo ceph config set mgr mgr/dashboard/standby_error_status_code 503
sudo ceph config set mgr mgr/dashboard/ssl false
sudo ceph config set mgr mgr/dashboard/server_port 8080
sudo ceph mgr module disable dashboard
sudo ceph mgr module enable dashboard
```

The dashboard is then reached through the ingress. The settings make it work under a
sub-path and let the ingress skip the waiting MGR, see
[Ingress](../architecture/ingress.md#how-the-routes-work). Two manifests contain the
addresses of the MGR hosts:

- [`02-ceph/dashboard.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/dashboard.yaml)
  for the dashboard
- [`09-monitoring/ceph-scrape.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/09-monitoring/ceph-scrape.yaml)
  for the metrics
