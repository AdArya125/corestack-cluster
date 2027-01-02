# Commands

The ones that are needed most often. Replace what is in angle brackets. Commands marked
with * change something.

## Looking around

| Question | Command |
|---|---|
| Are all nodes there? | `kubectl get nodes -o wide` |
| Which pods have a problem? | `kubectl get pods -A | grep -vE 'Running|Completed'` |
| What runs on a node? | `kubectl get pods -A -o wide --field-selector spec.nodeName=<node>` |
| Why does a pod not start? | `kubectl describe pod <pod> -n <namespace>` |
| What does a pod say? | `kubectl logs <pod> -n <namespace> --tail=100` |
| What did it say before it restarted? | `kubectl logs <pod> -n <namespace> --previous` |
| What has just happened? | `kubectl get events -A --sort-by=.lastTimestamp | tail -30` |
| How busy are the nodes? | `kubectl top nodes` |
| Who uses the most memory? | `kubectl top pods -A --sort-by=memory | head` |
| Which pods are behind a Service? | `kubectl get endpointslices -n <namespace> -l kubernetes.io/service-name=<service>` |
| Which routes are there? | `kubectl get ingress -A` |
| What would a file change? | `kubectl diff -f <file>` |

## Changing something

| Task | Command |
|---|---|
| apply a manifest * | `kubectl apply -f <file>` |
| restart an application * | `kubectl rollout restart deployment/<name> -n <namespace>` |
| wait until it is done | `kubectl rollout status deployment/<name> -n <namespace>` |
| go back to the version before * | `kubectl rollout undo deployment/<name> -n <namespace>` |
| change the number of copies * | `kubectl scale deployment/<name> -n <namespace> --replicas=<number>` |
| start a CronJob now * | `kubectl create job -n <namespace> --from=cronjob/<name> <name>-manual` |
| open a shell in a pod | `kubectl exec -it <pod> -n <namespace> -- sh` |
| reach a Service from this computer | `kubectl port-forward -n <namespace> svc/<service> 18000:<port>` |

## Nodes

| Task | Command |
|---|---|
| no new pods on a node * | `kubectl cordon <node>` |
| [move its pods away](../adding-a-node/draining.md) * | `kubectl drain <node> --ignore-daemonsets --delete-emptydir-data` |
| use it again * | `kubectl uncordon <node>` |
| command for joining | `sudo kubeadm token create --print-join-command` |
| when do certificates expire? | `sudo kubeadm certs check-expiration` |

## Ceph

On the admin host:

| Question or task | Command |
|---|---|
| Is everything well? | `ceph -s` |
| What is wrong? | `ceph health detail` |
| How much space is left? | `ceph df` |
| Which disks are there? | `ceph osd tree` |
| What runs where? | `ceph orch ps` |
| Can a host be stopped? | `ceph orch host ok-to-stop <host>` |
| do not repair while a host is away * | `ceph osd set noout` |
| repair normally again * | `ceph osd unset noout` |

## Database

These need the name of the primary first:

```bash
PRIMARY=$(kubectl get pods -n storage -o name \
  -l cnpg.io/cluster=postgres-ha,cnpg.io/instanceRole=primary)
```

| Question or task | Command |
|---|---|
| Is everything well? | `kubectl get cluster -n storage` |
| Which databases are there? | `kubectl exec -n storage $PRIMARY -c postgres -- psql -l` |
| Do the replicas follow? | `kubectl exec -n storage $PRIMARY -c postgres -- psql -c "select application_name, state, replay_lag from pg_stat_replication"` |
| enter SQL (can change everything) * | `kubectl exec -it -n storage $PRIMARY -c postgres -- psql <database>` |

## On a node

| Question | Command |
|---|---|
| Does the storage network work? | `ping -M do -s 8972 -c 3 192.168.100.<N>` |
| Is the clock right? | `timedatectl | grep synchronized` |
| Is the disk full? | `df -h /` |
| Does a page answer, without the proxy? | `curl --noproxy '*' -i http://192.168.100.<N>/<path>` |
| What does the kubelet say? | `sudo journalctl -u kubelet --since "30 min ago"` |
| Which services have failed? | `systemctl --failed` |
