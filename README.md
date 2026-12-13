# service-health-dashboard

A small FastAPI service that checks a list of URLs every 30 seconds, plus a
Prometheus + Grafana observability stack with a dashboard and a Slack alert.

## Architecture

```
 services.json                 every 15s                    every 30s
 (URLs to check)          ┌──── scrape ────┐           ┌──── evaluate ────┐
       │                  │                ▼           │                  ▼
       ▼             ┌────┴─────┐    ┌────────────┐    │   ┌──────────────────────┐
 ┌───────────┐       │ /metrics │    │ Prometheus │◄───┴───┤       Grafana        │──► Slack
 │ app       │──────►│ endpoint │    │ (TSDB +    │  query │ dashboard + alerting │   (webhook)
 │ (FastAPI) │       └──────────┘    │  rules)    │        └──────────────────────┘
 └───────────┘                       └────────────┘
```

| Piece | What it does | Why it's there |
|---|---|---|
| `main.py` | Checks each URL every 30s, logs JSON, exposes `/health`, `/services`, `/services/down`, `/metrics` | The app owns its own instrumentation: observability is *embedded in the code*, not bolted on |
| `prometheus/prometheus.yml` | Tells Prometheus to **pull** `/metrics` from `app:8000` every 15s | Pull model: the app doesn't need to know where monitoring lives |
| `prometheus/alerts.yml` | Prometheus-native alert rules (`ServiceDown`, `ServiceSlow`) | Shows the classic Prometheus/Alertmanager way to define alerts as code |
| `grafana/provisioning/` | Datasource, dashboard loader, and alert rule + Slack contact point | **Provisioning = config as code.** A fresh Grafana comes up fully configured, no clicking |
| `grafana/dashboards/service-health.json` | The "Service Health" dashboard | Version-controlled, reviewable in PRs, reusable for other products |
| `docker-compose.yml` | Runs app + Prometheus + Grafana together | One command for the whole stack, same on every laptop |
| `.github/workflows/ci.yml` | Unit tests, Docker build, `promtool check config` | Broken monitoring config fails the pipeline instead of failing silently in prod |

### The metrics

| Metric | Type | Meaning |
|---|---|---|
| `service_up{service="..."}` | Gauge | `1` if the last check succeeded (up or degraded), `0` if down |
| `service_latency_ms{service="..."}` | Gauge | Response time of the last check in milliseconds |

A **gauge** is a value that can go up and down (current temperature, current
latency). A **counter** only goes up (total requests). Each different `service`
label value creates its own **time series**.

## Run it

```bash
# optional: real Slack notifications
cp .env.example .env      # then paste your webhook URL into .env

docker compose up --build
```

| URL | What you'll see |
|---|---|
| http://localhost:8000/metrics | Raw metrics in Prometheus text format |
| http://localhost:9090/targets | Prometheus scrape status (`health-dashboard` should be **UP**) |
| http://localhost:9090/alerts | Prometheus alert rules (`ServiceDown` fires for `httpbin-broken`) |
| http://localhost:3000 | Grafana (login `admin` / `admin`) → Dashboards → Service Health → Service Health |

`httpbin-broken` always returns HTTP 503, so after about a minute the
**Service down** alert fires in Grafana (Alerting → Alert rules) and a message
is sent to Slack.

Stop everything with `docker compose down` (add `-v` to also wipe stored data).

### Secrets

The Slack webhook URL is a secret. It is never committed: Grafana reads it from
the `SLACK_WEBHOOK_URL` environment variable (`${SLACK_WEBHOOK_URL}` in
`grafana/provisioning/alerting/service-down.yml`), Compose fills that from your
shell or from `.env`, and `.env` is in `.gitignore` and `.dockerignore`. In AWS
you'd keep it in Secrets Manager or SSM Parameter Store instead.

## PromQL cheat sheet

Try these at http://localhost:9090 (Graph tab) or in Grafana's Explore view.

| Query | Answers |
|---|---|
| `service_up` | Current status of every service |
| `service_up == 0` | Only the services that are down right now |
| `count(service_up == 0)` | How many services are down |
| `service_latency_ms{service="github"}` | Latency for one service (label filter) |
| `avg_over_time(service_latency_ms[5m])` | Average latency over the last 5 minutes |
| `max_over_time(service_latency_ms[1h])` | Worst latency in the last hour |
| `avg_over_time(service_up[24h]) * 100` | Availability % over 24h (an SLI) |
| `up{job="health-dashboard"}` | Did Prometheus manage to scrape the app? (built-in) |

## How the alert works

The Grafana rule has two steps:

1. **Query (A):** `service_up` returns one series per service.
2. **Condition (C):** fire for every series whose value is `< 1`.

With `for: 1m`, a service must be down for a full minute before the alert
fires. That avoids paging someone over a single blip (fewer false positives).
Because each service is its own series, you get **one alert per service**, and
the notification policy groups them by `alertname` and `service` before
sending to the `slack` contact point.

Why query `service_up` instead of `service_up == 0`? When everything is healthy,
`service_up == 0` returns nothing at all, and Grafana would treat that as
"No data". Querying all series and applying a threshold keeps the alert in a
clean "Normal" state when things are fine.

## Tests

```bash
pip install -r requirements.txt
pytest -v
```

`test_metrics_reflect_check_results` checks that check results show up
correctly on `/metrics`, so a broken metric name gets caught in CI.
