# Basic services

These small parts are needed by nearly everything that follows. They do not depend on each
other, so the order on this page is free.

## 1. Namespaces

```bash
kubectl apply -f 00-cluster/namespaces.yaml
```

This creates `storage` for PostgreSQL, `corestack` for the applications, and `monitoring`.
The other parts create their own.

## 2. Volumes on local disks

Programs that keep several copies themselves, such as PostgreSQL, store their data on the
disk of their node. The local-path provisioner creates these volumes as folders under
`/opt/local-path-provisioner`:

```bash
kubectl apply -f 00-cluster/local-path.yaml
kubectl get storageclass
```

`local-path` and `local-path-retain` have to be listed. [Choosing
storage](../integration/storage.md#the-storageclasses) explains the difference.

## 3. Ingress controller

```bash
kubectl apply -f 08-ingress-nginx/controller.yaml
kubectl get pods -n ingress-nginx -o wide          # one on every node
```

It listens on port 80 of every node. As long as there are no routes, it answers with 404.
Check each node:

```bash
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' http://192.168.100.<N>/      # 404
```

If a pod does not start, something else on the node uses port 80, for example an nginx
that was installed with the system.

The routes come later, together with the [applications](applications.md#6-routes).

## 4. Use of CPU and memory

`kubectl top` needs the metrics-server:

```bash
curl -fsSLO \
  https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml
```

In this file, add one line to the `args` of the container:

```yaml
        - --kubelet-insecure-tls
```

It is needed because kubeadm gives the kubelets certificates that are not signed by the
cluster. The connection is still encrypted, and stays inside the cluster.

```bash
kubectl apply -f components.yaml
kubectl top nodes                 # works after about a minute
```

## 5. GPUs

Only if there are nodes with an NVIDIA GPU, and these nodes have their
[label](kubernetes.md#3-add-the-other-nodes):

```bash
kubectl apply -f 00-cluster/gpu-device-plugin.yaml
kubectl get pods -n kube-system -l name=nvidia-device-plugin-ds -o wide
```

After a minute, each of these nodes offers its GPU:

```bash
kubectl get nodes -o custom-columns='NODE:.metadata.name,GPU:.status.allocatable.nvidia\.com/gpu'
```

Then run a real test. It has to print the table of `nvidia-smi`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: gpu-test
spec:
  restartPolicy: Never
  runtimeClassName: nvidia
  containers:
    - name: gpu-test
      image: nvidia/cuda:12.6.0-base-ubuntu22.04
      command: ["nvidia-smi"]
      resources:
        limits:
          nvidia.com/gpu: 1
```

```bash
kubectl apply -f gpu-test.yaml
kubectl logs gpu-test
kubectl delete pod gpu-test
```

## Check

```bash
kubectl get pods -A | grep -vE 'Running|Completed'      # only the header
kubectl get storageclass,ingressclass
kubectl top nodes
```
