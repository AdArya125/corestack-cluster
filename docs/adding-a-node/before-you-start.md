# Before you start

What the new machine needs, and what to settle before any software is installed. Do
this after [choosing the role](role.md). Host name, addresses and disks are hard to
change once the node is part of the cluster.

## The machine

| Part | Needed | On the current nodes |
|---|---|---|
| OS | the same Ubuntu release as the other nodes | Ubuntu 22.04, kernel 6.8 |
| CPU and memory | similar to the other nodes, because they all run the same kinds of pods | 24 cores, 128 GB |
| Boot disk | holds the OS, container images and node-local volumes | 2 TB NVMe |
| Data disks | only for a Ceph storage host | one 2 TB NVMe and one 20 or 24 TB hard disk |
| Network cards | two: one for the node network and one for the storage network | 1GbE and 10GbE |
| GPU | optional | one NVIDIA GPU |

Memory needs the most care on a storage host. Ceph runs one OSD per data disk, outside
Kubernetes, and each one keeps a large cache in memory. On the current nodes an NVMe
OSD uses about 24 GiB and a hard-disk OSD about 14 GiB. Kubernetes does not take this
into account when it places pods.

## Host name

The host name has to be unique, and it should be written in lower case.

- **Kubernetes** turns the host name into lower case and uses it as the node name. Two
  machines whose names differ only in upper and lower case count as the same node, and
  the second one cannot join.
- **Ceph** uses the host name exactly as written. With a name that is all lower case,
  Kubernetes and Ceph show the same name.

Machines of the same model often arrive with the same name, so check it even on a new
one:

```bash
hostname
```

To change it:

```bash
sudo hostnamectl set-hostname <new-host-name>
```

This works at once, without a reboot. Then open `/etc/hosts` and put the new name on the
line that starts with `127.0.1.1`.

If the machine was copied from the disk image of another node, its machine ID is a copy
as well. Compare it with the other nodes, and generate a new one if it matches any of
them:

```bash
cat /etc/machine-id
```

## Network

Each node is on two networks, described under
[Nodes and networks](../architecture/nodes-and-networks.md#two-networks).

**Node network.** Connect the 1GbE card to the institution's LAN. The address comes from
DHCP, and it becomes the node's address in Kubernetes. It must not change after the node
has joined, so ask the network team to reserve it for this machine.

**Storage network.** Connect the 10GbE card to the same switch as the other nodes. Two
things have to be arranged:

1. **A free address** in `192.168.100.0/24`. The nodes are numbered in the order they
   joined, so node *i* has `192.168.100.i`, and the next one gets *i* + 1. Check from an
   existing node that nothing answers on it yet:

    ```bash
    ping -c 3 192.168.100.<N>
    ```

2. **Jumbo frames on the switch port.** The storage network runs at MTU 9000. If the new
   port is still at 1500, small packets get through and large ones are lost, which is
   hard to recognise later.

Find out which card is which. The speed is in Mbit/s, so the 10GbE card shows `10000`.
A card without a cable shows an error or `-1`:

```bash
ip -br link
cat /sys/class/net/<card>/speed
```

**Outbound access.** Packages and images are downloaded through the institution's HTTP
proxy. Have a login for it ready.

## Login user

Setting up the node needs a user who can log in over SSH and use `sudo`.

```bash
sudo -v     # asks for the password, and prints nothing more if sudo is allowed
id          # shows the user and group numbers
```

If `sudo` is refused, add the user to the `sudo` group from an account that has it, then
log in again:

```bash
sudo usermod -aG sudo <user>
```

**Give this user the same user and group numbers as on the other nodes.** CephFS stores
only the numbers of a file's owner, not the names. If a number belongs to someone else
on the new node, that user owns the files there. Choose the numbers when the user is
created, because changing them later means changing the owner of every file.

## Disks

List the disks and decide what each one is for. In the `ROTA` column, 1 is a hard disk
and 0 is an NVMe disk or SSD:

```bash
lsblk -o NAME,SIZE,ROTA,TYPE,FSTYPE,MOUNTPOINT
ls -l /dev/disk/by-id/
```

- **Boot disk.** The one with `/` mounted on it. It is never given to Ceph.
- **Disks for Ceph.** Normally Ceph takes the whole disk, and everything on it is erased.
  Check that nothing on it is mounted or still needed.
- **Anything else.** If it is not clear what a partition is for, leave it alone until
  someone knows.

Write down the `/dev/disk/by-id/` name of every disk that goes to Ceph. It contains the
model and serial number, so it always means the same disk. Names such as `/dev/nvme0n1`
can change from one boot to the next.

New disks should be about the same size as the disks already in that storage tier. Each
piece of an object goes to a different host, so a host with much larger disks than the
others cannot always fill them.

## GPU

If the machine has an NVIDIA GPU, install the driver and reboot before going further.
The node preparation script sets up GPU access for containers only when this command
works:

```bash
nvidia-smi
```

If Secure Boot is on, the driver's kernel module has to be signed, or it will not load.

## Values for the next steps

The following pages use these values, so collect them now:

| Value | Example |
|---|---|
| Role | worker, storage host |
| Host name | `<new-host-name>` |
| Node-network address | `<NODE_IP>` |
| Storage-network address | `192.168.100.<N>` |
| Name of the 1GbE card | `<1GbE card>` |
| Name of the 10GbE card | `<10GbE card>` |
| Disks for Ceph | `/dev/disk/by-id/<disk>` |
