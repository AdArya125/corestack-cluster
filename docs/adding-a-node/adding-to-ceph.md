# Adding the node to Ceph

This page adds a node's disks to the storage cluster and mounts CephFS on the node. Do it
after the node has [joined Kubernetes](joining-kubernetes.md).

Pods on the node can already use CephFS volumes without this. Add the node to Ceph if it
has disks for storage, if it should run a MON, or if CephFS should be mounted on the node
itself.

Ceph runs outside Kubernetes. `cephadm` manages its daemons as containers on the hosts,
over SSH. The `ceph` commands run on the Ceph admin host, and the steps marked "new node"
on the machine being added.

Start only when the storage is healthy, and at a quiet time, because Ceph will copy data
to the new disks:

```bash
ceph -s      # HEALTH_OK, and all PGs active+clean
```

## 1. Prepare the host (new node)

**Install podman and LVM.** `cephadm` runs its containers with podman. It cannot use the
containerd that Kubernetes uses.

```bash
sudo apt-get install -y podman lvm2
```

**Give podman the proxy,** if the node needs one to download images. Create
`/etc/containers/containers.conf`:

```toml
[engine]
env = [
  "HTTP_PROXY=http://<PROXY>/",
  "HTTPS_PROXY=http://<PROXY>/",
  "NO_PROXY=localhost,127.0.0.1,192.168.100.0/24,<NODE_SUBNET>",
]
```

**Install the Ceph client tools** in the version that the cluster runs. `ceph versions` on
the admin host shows it.

```bash
curl -fsSL https://download.ceph.com/keys/release.asc \
  | sudo gpg --dearmor --yes -o /etc/apt/trusted.gpg.d/ceph.release.gpg
echo "deb https://download.ceph.com/debian-<version>/ $(lsb_release -sc) main" \
  | sudo tee /etc/apt/sources.list.d/ceph.list
sudo apt-get update
sudo apt-get install -y ceph-common
```

**Switch off a log rule that appears twice.** The `ceph-common` package and `cephadm` both
bring a rule for the same log file. `logrotate` then fails every night. `cephadm` rotates
the logs itself, so the other rule is not needed:

```bash
sudo mv /etc/logrotate.d/ceph-common /etc/logrotate.d/ceph-common.disabled
```

## 2. Let cephadm log in

`cephadm` connects to every host as `root`, with its own SSH key. Show the public key on
the admin host:

```bash
ceph cephadm get-pub-key
```

On the new node, add that line to root's authorized keys:

```bash
sudo install -d -m 700 /root/.ssh
echo '<public key>' | sudo tee -a /root/.ssh/authorized_keys
```

Then test it from the admin host. This also checks that the host has what `cephadm` needs:

```bash
ceph cephadm check-host <new-host-name> 192.168.100.<N>
```

## 3. Add the host

Use the host name exactly as `hostname` prints it on the new node, with the same upper and
lower case, and its address on the storage network:

```bash
ceph orch host add <new-host-name> 192.168.100.<N> cephfs-client
ceph orch host ls
```

`cephfs-client` is a label. Hosts that have it get the key for mounting CephFS, which step
6 needs.

Adding a host does not touch its disks. Ceph only uses disks that are named in a service
specification. The only daemon that starts by itself is `crash`, which collects crash
reports.

## 4. Prepare the disks (new node)

!!! danger "This erases the disk"

    Check the disk's name, size and serial number against the
    [list made earlier](before-you-start.md#disks). It must not be the boot disk, and
    nothing on it may be mounted.

Always use the name under `/dev/disk/by-id/`:

```bash
DISK=/dev/disk/by-id/<disk>
lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINT "$DISK"
```

A new, empty disk needs nothing more. If it has partitions or an old filesystem, remove
them. Ceph does not list a disk that has a partition table, even an empty one:

```bash
sudo wipefs -a "$DISK"-part*       # only if it has partitions
sudo sgdisk --zap-all "$DISK"
sudo wipefs -a "$DISK"
```

Then check on the admin host that Ceph sees the disk as free. `AVAILABLE` has to be `Yes`:

```bash
ceph orch device ls <new-host-name> --refresh
```

A disk that belonged to a Ceph cluster before can still be refused with `Has BlueStore
device label`. Ceph writes copies of that label at several places on the disk, so clearing
the start is not enough. `ceph-bluestore-tool show-label --dev <disk>` lists where they
are.

## 5. Add the disks

Each disk becomes one OSD. The **device class** decides which storage tier it joins:

| Disk | Device class | Used by |
|---|---|---|
| NVMe | `nvme-tier1` | `cephfs`, and the metadata of `cephfs-hdd` |
| hard disk | `hdd` | file data of `cephfs-hdd` |

Every pool is limited to one class. If the class is missing or misspelled, the OSD starts
but no pool uses it. A new kind of disk that should form its own tier gets a new class,
with its own pools.

Write one entry per disk in a file, for example `osd-<new-host-name>.yaml`:

```yaml
service_type: osd
service_id: nvme-node<N>          # any unique name
placement:
  hosts: [<new-host-name>]
spec:
  crush_device_class: nvme-tier1
  data_devices:
    paths: [/dev/disk/by-id/<disk>]
---
service_type: osd
service_id: hdd-node<N>
placement:
  hosts: [<new-host-name>]
spec:
  crush_device_class: hdd
  data_devices:
    paths: [/dev/disk/by-id/<disk>]
```

Look at what Ceph would do first. The first dry run may only say that it is still
preparing, so run it again after a minute:

```bash
ceph orch apply -i osd-<new-host-name>.yaml --dry-run
```

It must list only the intended disks on the new host. Then apply it:

```bash
ceph orch apply -i osd-<new-host-name>.yaml
```

**Watch the data move.** Ceph now moves part of the existing data to the new disks. If all
hosts have disks of the same size, going from *i* to *i* + 1 hosts moves about 1 / (*i* +
1) of the data in that tier. The files stay available meanwhile, but the storage network
is busier.

```bash
ceph osd tree        # the new host with its OSDs, all up
ceph -s              # finished when all PGs are active+clean again
ceph osd df tree     # how full each OSD is
```

**Disks of different sizes.** With exactly as many hosts as an object has pieces (three
for 2+1), every host stores the same amount, so the smallest host sets the limit for the
tier. The rest of a larger disk would stay unused. It can be split with LVM instead, and
Ceph is then given a logical volume, such as `/dev/<volume group>/<volume>`, in place of
the disk. With more hosts, Ceph can use uneven sizes better.

## 6. Mount CephFS on the node

This is optional. It gives administrators access to the files from the node itself.
Because of the label from step 3, `cephadm` has already placed `ceph.conf` and the key in
`/etc/ceph/`:

```bash
sudo ls -l /etc/ceph/ceph.client.host.keyring
```

Add one line per filesystem to `/etc/fstab`. `ceph fsid` prints the cluster's id, and
`ceph mon dump` the addresses of the MONs:

```text
host@<CEPH_FSID>.cephfs=/ /mnt/cephfs ceph mon_addr=<MON_IP_1>/<MON_IP_2>/<MON_IP_3>,noatime,_netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=60 0 0
host@<CEPH_FSID>.cephfs-hdd=/ /mnt/cephfs-hdd ceph mon_addr=<MON_IP_1>/<MON_IP_2>/<MON_IP_3>,noatime,_netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=60 0 0
```

With `nofail` and `x-systemd.automount` the node also boots when Ceph is down. The
filesystem is mounted when it is first opened:

```bash
sudo mkdir -p /mnt/cephfs /mnt/cephfs-hdd
sudo systemctl daemon-reload
sudo systemctl start mnt-cephfs.automount 'mnt-cephfs\x2dhdd.automount'

ls /mnt/cephfs /mnt/cephfs-hdd
findmnt -t ceph
```

`df` shows the raw size of the whole cluster for these mounts. The space that is really
left is under `MAX AVAIL` in `ceph df`.

## 7. MON, MGR and MDS

**MON.** A new host gets none unless it is asked for. Whether it should have one follows
from [the role](role.md#the-rule). To change the MONs, give the complete list of hosts:

```bash
ceph orch apply mon --placement="<host 1>,<host 2>,<host 3>,<host 4>,<host 5>"
ceph mon stat
```

Clients have the MON addresses in their own settings. Add the new ones there too: in
[`02-ceph/csi-values.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/csi-values.yaml)
for Kubernetes, and in `/etc/fstab` on every node that mounts CephFS.

**MGR and MDS.** Their number is fixed, but some of them may run on any host. They stay
where they are as long as they work, and Ceph can move one to the new host later, for
example when another host is taken out. If a MGR runs on the new host, add its address in
two places, or the dashboard and the metrics stop working when that MGR becomes active:

- the EndpointSlice in
  [`02-ceph/dashboard.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/02-ceph/dashboard.yaml)
- the targets in
  [`09-monitoring/ceph-scrape.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/09-monitoring/ceph-scrape.yaml)

See where everything runs with:

```bash
ceph orch ps
```
