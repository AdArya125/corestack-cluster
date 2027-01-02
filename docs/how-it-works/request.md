# A request

This page follows one request from a browser into the cluster and back. The example is a
map from GeoServer, at `http://<PUBLIC_HOST>/geoserver/wms?...`. All other routes work the
same way.

## From the browser to a pod

```text
browser
   |   1. the host name leads to the address of a node
   v
node A, port 80: ingress-nginx
   |   2. the path /geoserver leads to the Service "geoserver"
   |   3. nginx picks a pod that is ready
   v
node C: GeoServer pod
   |   4. it reads its files from CephFS, which fetches them from all nodes
   v
the answer goes back the same way
```

**1. To a node.** The DNS name of the cluster points at the address of a node.
ingress-nginx runs on every node and listens directly on port 80, so any node would do.

**2. To a Service.** nginx compares the path with its
[routes](../architecture/ingress.md#routing-table) and finds the Service. It looks only at
the path, not at the host name.

**3. To a pod.** nginx knows the address of every pod behind each Service. Kubernetes
tells it as soon as a pod becomes ready or stops being ready. nginx sends the request
directly to one of these pods, in turn if there are several. It does not take the way
through the address of the Service.

**4. To the data.** GeoServer runs on one node, but its files are on CephFS. Each file is
in pieces on the disks of several nodes, and Ceph puts them together for the pod.

Nothing in this chain is tied to a certain node. If the GeoServer pod starts on another
node tomorrow, only step 3 changes, and nginx learns about it by itself.

## Which network is used

| Part of the way | Network |
|---|---|
| browser to node | node network (1GbE) |
| nginx to a pod on the same node | inside the node |
| nginx to a pod on another node | storage network (10GbE) |
| pod to CephFS | storage network (10GbE) |
| pod to the database | storage network, if the primary is on another node |

Users share the slower network only with other traffic from outside. Everything between
the nodes uses the faster one. Pods reach each other across nodes without any translation:
a packet is sent to the address of the pod, and the node knows from its
[routes](../architecture/nodes-and-networks.md#pod-networking) which other node has it.

## From pod to pod

Inside the cluster, nothing goes through nginx. Airflow calls the backend like this:

```text
http://corestack-api-service/api/v1/...
```

1. **The name becomes an address.** CoreDNS answers with the address of the Service, from
   the range `10.96.0.0/12`. This address belongs to no machine. It stays the same as long
   as the Service exists.
2. **The address becomes a pod.** Every node has rules, kept up to date by kube-proxy,
   that replace the address of the Service with that of one of its ready pods. The choice
   is random.
3. **The connection stays there.** The choice is made once for each connection. A request
   that takes an hour stays with the same pod for that hour.

The random choice matters for long requests. With three pods, two requests can land on the
same one while another has nothing to do. With many short requests this evens out. For
long ones there is the [load balancer](load-balancing.md), which only sends a request to a
pod that is free.

## To the internet

Pods that need the internet, such as the backend for Google Earth Engine, use the HTTP
proxy of the institution. It is set with environment variables. `NO_PROXY` makes an
exception for addresses inside the cluster, because the proxy does not know them, see
[Internet access](../integration/deploying-a-backend.md#internet-access).

## Only ready pods get requests

A pod is asked regularly whether it is ready. The backend, for example, is ready when its
port answers. While the answer is no, the pod is taken out of both lists above: nginx does
not use it, and the rules on the nodes do not lead to it.

So an update does not interrupt a service with several pods. A new pod first has to be
ready, and then an old one is stopped.

## Seeing it

These commands show each step for a Service:

```bash
kubectl get ingress -A                                   # path -> Service
kubectl get svc geoserver -n corestack                   # Service -> its address
kubectl get endpointslices -n corestack \
  -l kubernetes.io/service-name=geoserver                # Service -> ready pods
kubectl get pods -n corestack -l app=geoserver -o wide   # pod -> node
```

The log of ingress-nginx has one line for each request, with the path, the status and the
pod that answered:

```bash
kubectl logs -n ingress-nginx -l app.kubernetes.io/name=ingress-nginx --tail=5
```
