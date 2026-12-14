# Fire & Rescue Operations (`firerescue`)

Metropolitan fire and rescue brigade command centre (fictional data, generic names).
Flow: emergency call (18/112) → CAD dispatch → engine departure and GPS tracking → alert SMS / radio to crews,
plus a public recruitment website and a first-aid app on the same multi-cloud estate.

- **9 services** — AWS: `api-gateway`, `portal-api`, `first-aid-app` · GCP: `cad-dispatch`, `geoloc-engins`, `ops-database` · Azure: `sso-agents`, `alert-sms`, `radio-gateway`
- **20 fault channels** — 1–15 human-in-the-loop (SMS gateway timeout, station WAN loss, SAN capacity, departure-delay backlog, bad CAD release, credential stuffing…), 16–20 auto-remediated (JWT key rotation, TLS renewal, pod OOMKill, cache flush, connection-leak restart)
- **24 executive KPIs** — Operations, IT supervision, Public web, APM

## Dashboard

`dashboards/` holds the "Fire & Rescue · Command centre" dashboard (tag `fire`): 27 Kibana custom panels (HTML + ES|QL),
a native Kibana Maps layer, the native APM service map and an ML anomaly swimlane. It covers KPI header, engine map,
interventions, service weather, alerts, SLO burn rate, infrastructure, website (Web Vitals, regions, journey, pages,
HTTP codes, sources, WAF/CDN/DNS/TLS), synthetic monitoring and APM.

**Layout:** banner, drill-down links and KPIs on top, then five collapsible sections (Operations and APM open, the others collapsed).

**Drill-down:** a *Service* filter control (plus the usual KQL bar / filter pills) narrows every panel whose data has
`service.name`; a links row opens APM, Traces, Dependencies, Discover, Synthetics, SLOs, Alerts, Infrastructure, ML and the
other fire dashboards; every custom panel has a *Discover ↗* chip that opens its own ES|QL query, and service-weather tiles, alerts, services/p95/error rows and synthetic rows open Discover pre-filtered.

```bash
KIBANA_URL=https://<kibana> ELASTIC_URL=https://<elasticsearch> API_KEY=<key> ./dashboards/import.sh
```

The scenario must be running first so the queried indices contain data. `import.sh` builds
`firerescue-command-centre.ndjson` (`build_ndjson.py`, stdlib only; the absolute links use `KIBANA_URL`), creates and
starts the ML job in `ml/` (log-category anomaly detection), imports the dashboard + map saved objects and creates the
Synthetics monitors. `spec.json` and the numbered `.html` files are the editable panel sources.

## Run it locally on Serverless (one command)

`local_serverless.py` creates an Observability Serverless project, writes the engine's `.env`, starts the engine and
provisions the dashboard, ML job and Synthetics monitors. It needs `EC_API_KEY` (Elastic Cloud API key) and an `engine/`
folder at the repo root:

```bash
export EC_API_KEY=…
python3 local_serverless.py up --feed        # --dry-run to preview, --skip-create to reuse the saved project
python3 local_serverless.py down             # stop the engine and delete the project
```

Credentials go only to the git-ignored `engine/` folder (mode 600) and are never printed.

## Official / locked-down demo

The launch demo's deployer only builds its own generated dashboards and has no Synthetics support, and its code can't be
changed from here. Everything else in this folder is plain YAML it already loads (services, faults, KPIs, the `web.*`
and `edge.*` telemetry). The rest is provisioned from outside with one command against the demo's Kibana/Elasticsearch:

```bash
KIBANA_URL=… ELASTIC_URL=… API_KEY=… ./provision.sh --feed
```

## Synthetics (mimicked)

`synthetics/synthetics.py` registers 10 HTTP monitors (one health check per service + the public recruitment page) and
a 5-step browser journey ("Recruitment application journey"), from two Elastic-managed locations, then writes
Heartbeat-shaped results every minute to `synthetics-http-*` / `synthetics-browser-*`:

```bash
KIBANA_URL=… ELASTIC_URL=… API_KEY=… python3 synthetics/synthetics.py run
```

Results follow the live scenario: a service with ERROR logs answers 503 (monitor DOWN), WARN logs slow it down, and the
journey fails at the submission step when portal-api / first-aid-app / api-gateway are erroring. The hostnames are
fictional, so the monitors are created **disabled** (real probes would only fail): the Synthetics app lists them and
their results, but its status counters show them as disabled rather than up/down.

The 112 engines (VSAV, FPT, EPA, specialised) follow 24 real Paris road routes (public road geometry), emitted as one
batched `[GEOLOC] fleet` log that the map and the engine panels parse with ES|QL. All data is fictional.
