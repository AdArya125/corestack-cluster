# GPUs

Every node has one NVIDIA GPU (an RTX PRO 4500 Blackwell, 32 GB). A pod can
request it as the resource `nvidia.com/gpu`. The Corestack workloads do not use
GPUs at the moment; the setup is there for workloads that will.

Three pieces make a GPU usable from a pod:

| Piece | Where | What it does |
|---|---|---|
| NVIDIA driver | each node's OS | the kernel driver; `nvidia-smi` works on the host |
| NVIDIA container toolkit 1.20.1 | each node | adds an `nvidia` runtime to containerd that gives a container access to the driver and the GPU |
| Device plugin v0.20.1 | DaemonSet, on GPU nodes | tells Kubernetes how many GPUs each node has, and hands one to each pod that asks |

The toolkit and device plugin versions are pinned. On the nodes the toolkit is
held with `apt-mark hold`, so a routine `apt upgrade` cannot move it.

## The nvidia runtime is opt-in

`nvidia-ctk runtime configure --runtime=containerd` adds `nvidia` as an extra
runtime and leaves `runc` as containerd's default. On containerd 2.x it writes
its settings to a drop-in file, `/etc/containerd/conf.d/99-nvidia.toml`, not to
`config.toml`.

A `RuntimeClass` named `nvidia` lets a pod pick that runtime. A pod that wants a
GPU needs both the runtime class and the resource request:

```yaml
spec:
  runtimeClassName: nvidia
  containers:
    - name: cuda
      image: nvidia/cuda:12.6.0-base-ubuntu22.04
      command: ["nvidia-smi"]
      resources:
        limits:
          nvidia.com/gpu: 1
```

The device plugin itself also runs with `runtimeClassName: nvidia`. The
upstream manifest leaves that out because it assumes `nvidia` is the default
runtime, and here the plugin cannot see the driver without it.

## Which nodes

The device plugin only runs on nodes labelled `nvidia.com/gpu.present=true`, so
a node without a GPU never gets a plugin pod that crash-loops. The label is set
when the node joins, by adding `--node-labels=nvidia.com/gpu.present=true` to
`kubeadm join`, or afterwards with `kubectl label node`. NVIDIA's GPU Feature
Discovery sets the same label, so the selector keeps working if it is installed
later.

Each GPU goes to one pod at a time, whole. Time-slicing and MIG are not set up.

Manifest:
[`00-cluster/gpu-device-plugin.yaml`](https://github.com/AdArya125/corestack-cluster/blob/main/manifests/00-cluster/gpu-device-plugin.yaml)
(the device plugin and the RuntimeClass).
