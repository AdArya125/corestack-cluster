# Preparing the image

The cluster runs a service from a container image. This page lists what the image has to
do, and how it gets into the cluster's [registry](../architecture/registry.md).

## What to ask the developers

If someone else wrote the service, get these answers before starting:

| Topic | Question |
|---|---|
| Start | What is the command? Is there more than one role, such as a web server and a worker? |
| Ports | Which ports does it listen on, and what is each one for? |
| Settings | Which environment variables does it read, and what are the defaults? |
| Files | Which folders have to survive a restart, and how large do they get? |
| Database | Which one does it use, and can it use PostgreSQL? |
| Other services | What does it connect to, and which logins or keys does it need? |
| Health | Which address or command shows that it works? How long does a start take? |
| Copies | Can several copies run at the same time? |
| First start | Are there steps to run once, such as creating tables or loading data? |
| Updates | Does an update need more than a new image? |

## What the image has to do

**Contain everything.** All packages are installed when the image is built, not when the
container starts. Otherwise every restart depends on the proxy and on the package servers,
and a pod cannot start while one of them is down.

**Run with `docker run` alone,** using only environment variables, ports and mounted
folders. If it needs Docker Compose or files from a certain machine, change that first.

**Do one job per container.** A web server and a worker can share an image, but each runs
in its own container with its own command.

**Listen on `0.0.0.0`.** A program that listens on `127.0.0.1` works inside its container,
but nothing outside can reach it.

**Read its settings from environment variables:** addresses, folders, passwords and
switches. The same image can then run anywhere. For example `DATABASE_URL` for the
database and `DATA_DIR` for its files.

**Write lasting files only below one configurable folder.** Everything else in the
container is gone after a restart.

**Offer two health checks,** as HTTP addresses or commands:

| Check | Answers the question | If it fails |
|---|---|---|
| liveness | Is the process still responding? | the container is restarted |
| readiness | Can it do its work now? | it gets no requests until it succeeds |

The liveness check must not depend on the database or on other services. A [database
failover](../database/failover-and-maintenance.md#when-an-instance-fails) takes a few
minutes, and restarting the service does not help in that time.

**Write its log to the standard output,** where `kubectl logs` finds it.

**Stop when it is told to.** Kubernetes sends `SIGTERM` and waits 30 seconds before it
kills the process.

**Set a time limit on calls to other services.** A call without one can hang forever, and
the service looks slow instead of broken.

## An example Dockerfile

For a Python service:

```dockerfile
FROM python:3.12-slim
WORKDIR /app

# the packages first, so that a change in the code does not install them again
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# not as root
RUN useradd --uid 10001 --no-create-home app
USER 10001

EXPOSE 8000
CMD ["gunicorn", "app:application", "--bind", "0.0.0.0:8000"]
```

The `[...]` form of `CMD` matters. With a plain string, a shell is started first, and it
may not pass `SIGTERM` on to the program.

## Building it

!!! warning "`COPY . .` copies everything in the folder"

    That includes `.env` files, keys and data that were never committed. Everyone who can
    pull the image can read them. Build from a clean copy of a commit as shown here, not
    from a working folder.

On a node with Docker, in the Git repository of the service:

```bash
TAG=$(git rev-parse --short HEAD)
BUILD=$(mktemp -d)
git archive "$TAG" | tar -x -C "$BUILD"

docker build --network host \
  --build-arg http_proxy --build-arg https_proxy --build-arg no_proxy \
  -t localhost:31500/<service>:$TAG "$BUILD"

rm -r "$BUILD"
```

- `git archive` takes only the files of that commit.
- `--build-arg http_proxy` without a value passes on the variable of the terminal. `pip`,
  `apt-get` and `npm` need it behind a proxy. Leave out the three options if there is no
  proxy.
- `--network host` lets the build use the DNS of the node. Without it, builds behind the
  proxy failed here because names could not be resolved.

**The tag names the version,** here the commit. Never use `latest`, and never push a
different image under a tag that was used before. The nodes keep images they have already
pulled, so some would go on running the old one.

Try it before pushing:

```bash
docker run --rm -p 127.0.0.1:18000:8000 localhost:31500/<service>:$TAG
```

In a second terminal on the same node:

```bash
curl --noproxy '*' -i http://127.0.0.1:18000/<health check>
```

## Pushing it

```bash
docker login localhost:31500 -u <user>
docker push localhost:31500/<service>:$TAG
```

Every node can now pull it under the same name, `localhost:31500/<service>:<tag>`. This
lists the tags that the registry has. It asks for the password:

```bash
curl --noproxy '*' -u <user> http://localhost:31500/v2/<service>/tags/list
```

Keep the image small. Each node downloads it once before it can start the first pod, and
for an image of several GB this takes minutes. Compilers and test tools can stay out by
using a second build stage, as in the [frontend
example](adding-a-frontend.md#2-build-the-image).

## Letting the namespace pull it

The registry asks for a login, also for pulling. The login is stored in a Secret, and the
Deployment refers to it. The namespace `corestack` already has one, `corestack-registry`.
Any other namespace needs its own:

```bash
read -rsp 'Registry password: ' PASS; echo

kubectl create secret docker-registry corestack-registry -n <namespace> \
  --docker-server=localhost:31500 --docker-username=<user> --docker-password="$PASS"

unset PASS
```

Images from public registries, such as `nginx`, do not need it.
