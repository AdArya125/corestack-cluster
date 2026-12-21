# Token rotation

Airflow's DAG tasks call the backend API with a bearer token. A CronJob,
`corestack-token-rotation`, renews that token once a month so it never
expires. Its manifest is kept out of this repository; this page describes how it
works.

## The tokens

The backend issues JWTs with `djangorestframework-simplejwt`:

| Setting | Value |
|---|---|
| Access token lifetime | 90 days |
| Refresh token lifetime | 120 days |
| `ROTATE_REFRESH_TOKENS` | on: each refresh also returns a new refresh token |
| `BLACKLIST_AFTER_ROTATION` | on: the refresh token just used stops working |

The access token is stored in the Secret `airflow-credentials` (key
`auth-token`). Airflow sees it as the Variable `CORESTACK_AUTH_TOKEN`.

## How a run works

The job runs at 03:00 UTC on the 1st of each month, well inside both
lifetimes, so several failed runs in a row still leave time to notice.

1. **Find the current refresh token in the database.** simplejwt's
   `token_blacklist` tables in `corestack_db` record every token issued. The
   job takes the newest refresh token of the service account that is not
   blacklisted. The database, not the Secret or an earlier run, decides which
   token is current.
2. **Refresh.** It posts that token to `/api/v1/auth/token/refresh/` and gets a
   new access token and a new refresh token.
3. **Check.** It reads the database again to confirm the new refresh token is
   recorded.
4. **Update and restart.** It writes the new access token into
   `airflow-credentials` and, if the value changed, restarts the Airflow
   webserver and scheduler Deployments. Pods only read Secret values into
   environment variables when they start.

Because every run starts from the database, a run that refreshed the token but
failed to update the Secret leaves nothing broken for long: the next run finds
the newer token and writes it.

## Built to need nothing at startup

Each step is its own container, from a stock image pinned to a version
(`postgres:17.6-alpine` for the database steps, `curlimages/curl:8.11.1` for the
refresh, `alpine/k8s:1.35.0` for the Secret and restarts). Nothing is installed
when the job starts, so it does not depend on the outbound proxy. The database
login it uses is in its own Secret.

## Permissions

The job's ServiceAccount has a Role limited by `resourceNames` to exactly the
`airflow-credentials` Secret and the two Airflow Deployments. It cannot read or
change anything else.

## If it breaks

`kubectl get jobs -n corestack` shows each run. To run it by hand:

```bash
kubectl create job -n corestack --from=cronjob/corestack-token-rotation token-rotation-manual
```

If the chain of refresh tokens is lost, a still-valid refresh token can be found
directly in the database:

```sql
SELECT ot.id, ot.jti, ot.created_at, ot.expires_at, (bt.id IS NOT NULL) AS blacklisted
FROM token_blacklist_outstandingtoken ot
LEFT JOIN token_blacklist_blacklistedtoken bt ON bt.token_id = ot.id
WHERE ot.user_id = <service account id>
ORDER BY ot.created_at DESC LIMIT 5;
```
