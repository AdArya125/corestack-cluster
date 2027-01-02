# Glossary

Short explanations of the words that are used on this site, as they are meant here.

| Word | Meaning |
|---|---|
| **Alertmanager** | receives the alerts of Prometheus, groups them, and passes them on |
| **API server** | the part of Kubernetes that `kubectl` and everything else talks to |
| **Block, tehsil** | an administrative area in India. Most pipelines compute one at a time |
| **Calico** | connects the pods of all nodes to one network |
| **ceph-csi** | lets Kubernetes create and mount CephFS volumes |
| **cephadm** | the tool that installs and manages Ceph |
| **CephFS** | the filesystem of Ceph. It looks like a normal folder on every node |
| **Claim (PVC)** | the request of an application for storage. Kubernetes finds or creates a volume for it |
| **CloudNativePG** | an operator that runs PostgreSQL with replicas and failover |
| **ConfigMap** | settings that are stored in Kubernetes and given to pods |
| **containerd** | starts the containers on each node |
| **Control plane** | the parts that manage Kubernetes: API server, etcd, scheduler and controller manager. Nodes that run them are control-plane nodes |
| **CronJob** | starts a pod at fixed times |
| **CRUSH rule** | tells Ceph on which disks and nodes the pieces of an object have to be |
| **DaemonSet** | runs one pod on every node |
| **DAG** | a pipeline in Airflow: steps with an order |
| **Deployment** | keeps a number of equal pods running, and replaces them for an update |
| **Device class** | the kind of a disk in Ceph. It decides the storage tier |
| **Drain** | move the pods of a node away, so that it can be stopped |
| **Erasure coding** | splits data into pieces and adds calculated ones. 2+1 means that two of three pieces are enough to read it |
| **etcd** | the database in which Kubernetes stores its state |
| **Failover** | another copy takes over because the leading one has failed |
| **Helm chart** | a package of manifests with settings (values) |
| **Ingress** | a route from a path, such as `/grafana`, to a Service |
| **Jumbo frames** | network packets of up to 9000 bytes instead of 1500 |
| **kube-proxy** | leads requests for a Service to one of its pods |
| **kubeadm** | the tool that builds and updates Kubernetes |
| **kubelet** | runs on every node, starts pods and checks their health |
| **Load balancer** | gives requests to free pods. On this site, the one [built for the backend](../architecture/load-balancer.md) |
| **Manifest** | a YAML file that describes what should run |
| **MDS, MGR, MON, OSD** | the parts of Ceph: names and folders, management, map of the cluster, and storage on one disk. See [The parts of Ceph](../storage/index.md#the-parts-of-ceph) |
| **MTU** | the largest packet that a network card sends |
| **Namespace** | a separate area in Kubernetes. Names have to be unique only within it |
| **NodePort** | a port that is open on every node and leads to a Service |
| **Operator** | a program that looks after one complicated application, as an administrator would |
| **PG (placement group)** | a part of a Ceph pool. Its state shows whether data is complete |
| **Pod** | one or more containers that run together on one node. The smallest thing that Kubernetes starts |
| **Pod registry** | knows the state of all pods. [Built for the load balancer](../architecture/pod-registry.md) |
| **Pool** | a part of Ceph with its own rules for protection and disks |
| **Primary, replica** | the instance of PostgreSQL that takes all changes, and the ones that follow it |
| **Probe** | a regular check of a pod. Readiness decides whether it gets requests, liveness whether it is restarted |
| **Quorum** | more than half of the members. Below that, etcd and the MONs stop working, to avoid two different truths |
| **Registry** | stores container images. The [container registry](../architecture/registry.md) is not the pod registry |
| **Replicas** | the number of equal pods |
| **RWO, RWX** | a volume that can be used on one node, or on many at the same time |
| **Secret** | a password or key that is stored in Kubernetes |
| **Service** | a fixed name and address in front of a group of pods |
| **Sidecar** | a second container in a pod that helps the first one |
| **Snapshot** | the state of a folder at one moment |
| **STAC** | a standard for describing map data, so that programs can find it |
| **STACD** | the addition to Airflow that makes pipelines from YAML files and records what they produce |
| **StatefulSet** | like a Deployment, for pods that each have their own name and storage |
| **StorageClass** | a kind of storage that applications can ask for |
| **Taint** | a mark on a node that keeps normal pods away |
| **Volume (PV)** | a piece of storage that a pod can mount |
| **VXLAN** | packs pod traffic into normal packets. Used here only between different subnets |
| **XCom** | passes small values from one Airflow step to the next |
