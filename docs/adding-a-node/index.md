# Adding a node

Joining a new machine to a running cluster: choosing its role, preparing the OS, joining Kubernetes, adding its disks to Ceph, and the workloads that do not follow it automatically.

1. [Choosing the role](role.md): worker or control plane, and what it does for Ceph.
2. [Before you start](before-you-start.md): hardware, host name, network, login user and disks.
3. [Preparing the OS](preparing-the-os.md): proxy, time, kernel and network settings, containerd and the Kubernetes packages.
4. [Joining Kubernetes](joining-kubernetes.md): as a worker or a control-plane node, and the checks afterwards.
5. [Adding the node to Ceph](adding-to-ceph.md): host preparation, disks, CephFS mounts and MONs.
6. [Workloads on a new node](workloads.md): what starts by itself and what has to be scaled.
7. [Draining a node and final checks](draining.md): taking a node out of service safely, and the checks for every node that enters service.
