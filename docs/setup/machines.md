# Preparing the machines

Every machine is prepared in the same way, whether it is the first one or joins years
later. So the steps are described only once, in the section [Adding a
node](../adding-a-node/index.md). This page says which of them apply, and what is
different when there is no cluster yet.

## 1. Decide the roles

With three machines, all three become control-plane nodes, run a Ceph MON, and store data.
With more, see [Choosing the role](../adding-a-node/role.md#the-rule).

## 2. Names, addresses and disks

Go through [Before you start](../adding-a-node/before-you-start.md) for each machine, and
write down the values. Choose the addresses on the storage network in order:
`192.168.100.1` for the first node, `192.168.100.2` for the second, and so on.

There is no other node to compare with yet. So decide these things once and use them
everywhere:

- the name pattern of the machines, in lower case
- the login user, with the same user and group number on every machine
- the names of the two network cards, if the machines are of the same model

## 3. A name for the Kubernetes API

All nodes and all administrators reach the Kubernetes API under one address. It is written
into the certificates and settings of every node, and is hard to change afterwards. So use
a **name** and not the address of a machine. If the first node has to be replaced one day,
only the name has to point somewhere else.

Choose a name, for example `k8s-api`, and make it known on every machine. Either the DNS
of the institution has it, or each machine gets a line in `/etc/hosts`:

```bash
echo '<node address of the first node> k8s-api' | sudo tee -a /etc/hosts
```

## 4. Prepare the operating system

Do steps 1 to 7 of [Preparing the OS](../adding-a-node/preparing-the-os.md) on every
machine. Some remarks:

- **Step 3, the check of the storage network,** needs a second machine. Prepare all of
  them first, then test every pair.
- **Step 4, registry access,** can be done now, although there is no registry yet.
- **Step 6, the version,** is the newest of the chosen minor version, here `v1.35`. Use
  the same for all machines.

**Behind a proxy,** the name of the API must not go through it. `kubectl` and `kubeadm`
use the proxy variables too, and the proxy does not know this name. Add it to the
exceptions on every machine after step 3, and log in again:

```bash
sudo sed -i -E '/^(no_proxy|NO_PROXY)=/ s/"$/,k8s-api"/' /etc/environment
grep -i no_proxy /etc/environment        # both lines end with k8s-api
```

If a machine has an NVIDIA GPU, install its driver before step 3. The script only sets up
GPU support when `nvidia-smi` works.

## 5. Tools on the first node

The cluster is managed from the first node. It needs Helm, and Docker for building images.
The script of step 3 has already added the package source for Docker:

```bash
sudo apt-get install -y docker-ce docker-ce-cli docker-buildx-plugin
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
```

Behind a proxy, Docker needs it in `/etc/systemd/system/docker.service.d/http-proxy.conf`,
in the same form as containerd. Copy the file and restart Docker:

```bash
sudo mkdir -p /etc/systemd/system/docker.service.d
sudo cp /etc/systemd/system/containerd.service.d/http-proxy.conf \
  /etc/systemd/system/docker.service.d/
sudo systemctl daemon-reload
sudo systemctl restart docker
```

## Check

On every machine, after a reboot:

```bash
swapon --show                                     # prints nothing
systemctl is-active containerd                    # active
timedatectl | grep synchronized                   # yes
getent hosts k8s-api                              # the address of the first node
echo "$NO_PROXY" | grep -c k8s-api                # 1, if there is a proxy
kubeadm version -o short                          # the same on all machines
ping -M do -s 8972 -c 3 192.168.100.<other node>  # for every other node, no loss
```
