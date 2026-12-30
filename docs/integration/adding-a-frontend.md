# Adding a frontend

A frontend is a website that is built into plain files: HTML, JavaScript, CSS and images.
A small nginx container serves them. This page covers what is different from a
[backend](deploying-a-backend.md).

If the frontend renders its pages on a server, as Next.js can, deploy it like a backend.
Steps 1 and 5 still apply to it.

## 1. Set the path

All services share one host name, and each has its own first part of the path. So the site
is not at `/`, but at `/<path>/`. Most build tools assume `/` and write addresses such as
`/assets/main.js` into the pages. The browser then asks for a file outside of `/<path>/`,
and the page stays empty.

Tell the build tool where the site will be:

| Tool | Setting |
|---|---|
| Vite | `vite build --base=/<path>/` |
| Create React App | environment variable `PUBLIC_URL=/<path>` while building |
| Vue CLI | `publicPath: '/<path>/'` in `vue.config.js` |
| Angular | `ng build --base-href /<path>/` |
| Next.js | `basePath: '/<path>'` in `next.config.js` |

If the site has its own router, that needs the path too, for example `basename="/<path>"`
in React Router.

Check the result before going on. In the built `index.html`, all addresses of scripts and
styles have to start with `/<path>/`:

```bash
grep -oE '(src|href)="[^"]*"' dist/index.html
```

**If the path cannot be set,** because only the finished files are available, the site
needs extra routes at the top level for its folders. The STAC and STACD browsers do this
with `/js`, `/css` and `/img`, see
[Ingress](../architecture/ingress.md#how-the-routes-work). These three are taken, and no
other site can use them. So this is the last resort.

## 2. Build the image

The first stage builds the site, and the second contains only nginx and the finished
files. This example is for Vite. In other tools the output folder may be `build` instead
of `dist`:

```dockerfile
FROM node:22-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npx vite build --base=/<path>/

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html/<path>
```

The files are placed in a folder with the name of the path. The address in the browser and
the place in the container are then the same, and the route does not have to change
anything.

`nginx.conf`, next to the Dockerfile:

```nginx
server {
    listen 80;
    root /usr/share/nginx/html;
    absolute_redirect off;

    location = /healthz {
        default_type text/plain;
        return 200 "ok\n";
    }

    # built files with a hash in their name never change
    location /<path>/assets/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
        try_files $uri =404;
    }

    # everything else, and the pages of the site's own router
    location /<path>/ {
        add_header Cache-Control "no-cache";
        try_files $uri $uri/ /<path>/index.html;
    }
}
```

- The last `try_files` returns `index.html` for addresses that exist only in the router of
  the site. Without it, reloading such a page gives a 404.
- `no-cache` makes the browser ask for a new `index.html` every time. Without it, users
  can keep an old version that refers to files which no longer exist.
- `absolute_redirect off` keeps the host name out of redirects, for example from `/<path>`
  to `/<path>/`.

Build and push it as described under [Preparing the
image](preparing-the-image.md#building-it).

## 3. Deploy it

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: <service>
  namespace: <namespace>
  labels:
    app: <service>
spec:
  replicas: 2
  selector:
    matchLabels:
      app: <service>
  template:
    metadata:
      labels:
        app: <service>
    spec:
      imagePullSecrets:
        - name: corestack-registry
      topologySpreadConstraints:
        - maxSkew: 1
          topologyKey: kubernetes.io/hostname
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              app: <service>
          matchLabelKeys: [pod-template-hash]
      containers:
        - name: nginx
          image: localhost:31500/<service>:<tag>
          ports:
            - name: http
              containerPort: 80
          readinessProbe:
            httpGet:
              path: /healthz
              port: http
          livenessProbe:
            httpGet:
              path: /healthz
              port: http
            periodSeconds: 20
          resources:
            requests:
              cpu: 50m
              memory: 32Mi
            limits:
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: <service>
  namespace: <namespace>
  labels:
    app: <service>
spec:
  selector:
    app: <service>
  ports:
    - name: http
      port: 80
      targetPort: http
```

A site made of files needs no volume, no database and very little memory.

## 4. Add the route

Use the route that [passes the path on
unchanged](adding-the-route.md#the-service-knows-its-path). Then open
`http://<PUBLIC_HOST>/<path>/`.

## 5. Calling other services from the browser

The code of a frontend runs in the browser of the user, outside of the cluster. Internal
names such as `<service>.<namespace>.svc.cluster.local` do not work there. Everything the
page calls needs a route.

**Use addresses without a host name,** such as `/geoserver/wms` or `/<path>/api/items`.
The browser adds the host it already uses, so the same image works under every host name.
It also avoids errors about cross-origin requests (CORS), because everything comes from
the same host.

**Put the API of the site below its path.** Add a second path to its Ingress:

```yaml
        paths:
          - path: /<path>/api
            pathType: Prefix
            backend:
              service:
                name: <service>-api
                port:
                  number: 80
          - path: /<path>
            pathType: Prefix
            backend:
              service:
                name: <service>
                port:
                  number: 80
```

The longer path is always tried first, so requests to the API do not end up at the
website. The API receives the full path, including `/<path>/api`. Both Services have to be
in the namespace of the Ingress.

**Never put a password or key into a frontend.** Everything in the built files can be read
by every visitor. Calls that need a key have to go through a backend.
