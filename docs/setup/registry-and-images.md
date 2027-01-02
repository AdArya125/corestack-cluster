# Registry and images

The backend image is built for this cluster and comes from its own registry. So the
registry has to run before the applications. [Registry](../architecture/registry.md)
explains how the nodes reach it.

## 1. Create the login

The registry asks for a login, for pushing and for pulling. This creates one password,
stores it in the registry, and gives the namespace `corestack` a Secret for pulling:

```bash
kubectl create namespace registry
REGUSER=corestack
PASS=$(openssl rand -hex 24)

docker run --rm --entrypoint htpasswd httpd:2.4-alpine -Bbn "$REGUSER" "$PASS" > htpasswd
kubectl create secret generic registry-htpasswd -n registry --from-file=htpasswd
rm htpasswd

kubectl create secret docker-registry corestack-registry -n corestack \
  --docker-server=localhost:31500 --docker-username="$REGUSER" --docker-password="$PASS"
```

## 2. Start the registry

```bash
kubectl apply -f 11-registry/registry.yaml
kubectl rollout status deployment/registry -n registry
```

The file also contains the namespace, so `kubectl` warns that it was created in another
way before. This does no harm.

Log in with Docker on the first node, and then forget the password. It can be read from
the Secret when it is needed again:

```bash
echo "$PASS" | docker login localhost:31500 -u "$REGUSER" --password-stdin
unset PASS
```

## 3. Get the code of the backend

All backend pods run the code from one folder on CephFS, see
[Backend](../architecture/backend.md#the-code-comes-from-cephfs). Choose a commit of
[core-stack-backend](https://github.com/core-stack-org/core-stack-backend). The code and
the image have to be from the same one:

```bash
CODE=/mnt/cephfs/corestack/stacd/corestack_code
COMMIT=fd6672b7

sudo chown "$(id -u):$(id -g)" $CODE
git clone https://github.com/core-stack-org/core-stack-backend.git $CODE
git -C $CODE checkout $COMMIT
```

`fd6672b7` is the commit that the manifests are written for. With another one, the name of
the image in `05-backend/api.yaml` and `05-backend/worker.yaml` has to be changed too.

## 4. Build the image

Build from a clean copy of the commit, so that no settings or keys from the folder get
into the image:

```bash
BUILD=$(mktemp -d)
git -C $CODE archive $COMMIT | tar -x -C "$BUILD"
IMAGE=localhost:31500/corestack-backend

docker build --network host \
  --build-arg http_proxy --build-arg https_proxy --build-arg no_proxy \
  -t $IMAGE:$COMMIT "$BUILD"
rm -r "$BUILD"
```

The image is about 10 GB, so this takes a while. Then add the small layer that the code
needs:

```bash
docker build --network host \
  --build-arg http_proxy --build-arg https_proxy --build-arg no_proxy \
  --build-arg BASE=$IMAGE:$COMMIT \
  -t $IMAGE:$COMMIT-gpd114 \
  -f 05-backend/image/Dockerfile.geopandas1 05-backend/image

docker push $IMAGE:$COMMIT
docker push $IMAGE:$COMMIT-gpd114
```

Without a proxy, leave out the three options for it. [Preparing the
image](../integration/preparing-the-image.md#building-it) explains them.

## Check

**Every node can pull.** Run this on each node. `401` is right, because it was asked
without a login:

```bash
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' http://localhost:31500/v2/
```

**The image is there.** On the first node, `docker pull` has to find it:

```bash
docker pull $IMAGE:$COMMIT-gpd114
```

Airflow and GeoServer use images from public registries. They need no preparation.
