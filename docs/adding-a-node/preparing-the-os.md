# Preparing the OS

This turns a fresh Ubuntu machine into one that can join the cluster. The steps depend
on each other, so do them in this order, on the new machine. They use the values
collected under [Before you start](before-you-start.md#values-for-the-next-steps).

Two scripts do most of the work. Copy them to the new machine first:

- [`scripts/node-prep.sh`](https://github.com/AdArya125/corestack-cluster/blob/main/scripts/node-prep.sh)
- [`scripts/install-k8s-packages.sh`](https://github.com/AdArya125/corestack-cluster/blob/main/scripts/install-k8s-packages.sh)

## 1. Outbound access

Skip this step if the machine reaches the internet directly.

Packages and images are downloaded through the HTTP proxy, so the proxy has to work
before anything is installed. If it asks for a login, the login has to stay active for
as long as the node is in use, because containerd pulls images at any time.

A good way to do that is to run the login client as a systemd user service. A user
service stops when the user logs out, unless lingering is on:

```bash
sudo loginctl enable-linger <user>
loginctl show-user <user> -p Linger      # must print Linger=yes
```

Check the proxy with a real download:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -x http://<PROXY>/ \
  http://archive.ubuntu.com/ubuntu/dists/jammy/InRelease
```

It has to print `200`. A redirect such as `302` means that the proxy is sending its login
page instead. `apt` then fails with an error like `Clearsigned file isn't valid, got
'NOSPLIT'`.

## 2. Time

The clocks of all nodes have to agree. Many components decide whether another one is
alive by comparing times, so a clock that is a minute off can make a healthy service
look dead.

Ubuntu asks a public time server by default. If the network blocks that, set the
institution's own servers in `/etc/systemd/timesyncd.conf`:

```ini
[Time]
NTP=<NTP server> <second NTP server>
```

Then restart the service and check it:

```bash
sudo systemctl restart systemd-timesyncd
timedatectl
```

Look for `System clock synchronized: yes`. The line `NTP service: active` is not enough:
it only says that the client is running, not that it has reached a server.

## 3. Node preparation script

```bash
chmod +x node-prep.sh install-k8s-packages.sh

sudo MGMT_NIC=<1GbE card> CLUSTER_NIC=<10GbE card> \
     CLUSTER_IP=192.168.100.<N>/24 \
     PROXY_URL=http://<PROXY>/ NODE_SUBNET=<NODE_SUBNET> \
     ./node-prep.sh
```

Leave out the line with `PROXY_URL` if there is no proxy. `NODE_SUBNET` is the range of
the node network, which has to be reached without the proxy.

| What it sets up | Why |
|---|---|
| proxy variables in `/etc/environment`, and separately for containerd | containerd is a system service and does not read `/etc/environment` |
| swap off | kubelet does not start while swap is on |
| kernel modules `overlay` and `br_netfilter`, bridge and forwarding settings | containers need them, and pod traffic has to be filtered and routed by the host |
| `fs.inotify.max_user_instances = 1024` | all containers running as root share one limit, and the default of 128 is too low for a node with many pods |
| the 10GbE card: static address, MTU 9000 | it carries all pod and storage traffic |
| ARP settings on both cards | without them, storage traffic can go over the 1GbE network |
| NetworkManager ignores Calico's interfaces | otherwise it removes pod routes from time to time |
| `dell_smm_hwmon` blacklisted, on Dell machines | the driver can hang node-exporter |
| containerd, using the systemd cgroup driver | the container runtime. kubelet has to use the same cgroup driver |
| NVIDIA container toolkit, if `nvidia-smi` works | gives containers access to the GPU |

[Nodes and networks](../architecture/nodes-and-networks.md#host-settings-the-network-depends-on)
explains the network settings in more detail.

??? example "scripts/node-prep.sh"

    ```bash
    --8<-- "scripts/node-prep.sh"
    ```

Check the result:

```bash
swapon --show                               # prints nothing
sysctl net.ipv4.ip_forward                  # 1
systemctl is-active containerd              # active
ip -br addr show <10GbE card>               # UP, with 192.168.100.<N>/24
```

Then check the storage network against **every** existing node:

```bash
ping -M do -s 8972 -c 3 192.168.100.<other node>
```

If this fails but a normal `ping` works, large packets are being lost. See
[Jumbo frames](../architecture/nodes-and-networks.md#jumbo-frames).

Also check that the traffic really uses the 10GbE network. The hardware address (MAC) that
the new node has learned for the other node must belong to that node's 10GbE card:

```bash
# on the new node: the address after "lladdr"
ip neigh show 192.168.100.<other node>

# on the other node: must show the same address
ip -br link show <10GbE card>
```

Do not join the node until both checks pass.

## 4. Registry access

Images built for this cluster come from its own [registry](../architecture/registry.md),
which every node reaches as `localhost:31500`. containerd has to be told that it uses
plain HTTP:

```bash
# look for registry settings in /etc/containerd/certs.d
sudo sed -i '/\[plugins\..io\.containerd\.cri\.v1\.images.\.registry\]/{n
s#config_path = .*#config_path = "/etc/containerd/certs.d"#
}' /etc/containerd/config.toml

sudo mkdir -p "/etc/containerd/certs.d/localhost:31500"
sudo tee "/etc/containerd/certs.d/localhost:31500/hosts.toml" <<'TOML'
server = "http://localhost:31500"

[host."http://localhost:31500"]
  capabilities = ["pull", "resolve"]
TOML

sudo systemctl restart containerd
```

Check that containerd uses the setting. This has to print one line:

```bash
sudo containerd config dump | grep '/etc/containerd/certs.d'
```

The registry itself can only be reached after the node has joined.

`node-prep.sh` writes a new `config.toml` each time it runs. If it is ever run again,
repeat this step.

## 5. Firewall

The nodes do not run a host firewall, and one on the new node would block traffic from
the others. Check that Ubuntu's firewall is off:

```bash
sudo ufw status      # Status: inactive
```

## 6. Kubernetes packages

Install the same minor version that the cluster runs. On an existing node, `kubectl
version` shows it as `Server Version`. Then, on the new machine:

```bash
sudo K8S_VERSION=v1.35 ./install-k8s-packages.sh
```

This installs `kubelet`, `kubeadm` and `kubectl` and holds them with `apt-mark hold`, so
an `apt upgrade` does not move them. The last number of the version may be higher than on
the older nodes. That is fine as long as the minor version is the same.

??? example "scripts/install-k8s-packages.sh"

    ```bash
    --8<-- "scripts/install-k8s-packages.sh"
    ```

Check it:

```bash
kubeadm version -o short
apt-mark showhold         # kubeadm, kubectl and kubelet are listed
```

`kubelet` keeps restarting until the node joins the cluster. This is normal.

## 7. Reboot

Reboot once before joining, and repeat the checks of steps 1 to 3. This shows that the
settings survive a restart, while the node does not run anything yet.
