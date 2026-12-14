# Global O11y Templates

Scenario templates for the Elastic Observability Chaos Demo platform. Each scenario generates realistic synthetic telemetry (metrics, logs, traces) for a specific cloud provider's network operations stack, enabling end-to-end demos of Elastic's observability, AI assistant, and incident response capabilities.

## Table of Contents

- [Overview](#overview)
- [Scenarios](#scenarios)
- [Directory Structure](#directory-structure)
- [Schema DSL Reference](#schema-dsl-reference)
- [Uploading a Scenario](#uploading-a-scenario)
- [Creating a New Scenario](#creating-a-new-scenario)

## Overview

Each scenario defines:

- **Services** — cloud-native components that emit metrics, logs, and traces with realistic operational patterns
- **Channels** — fault injection definitions (HITL or Auto-Remediate) with error templates, investigation runbooks, root cause clues, and business impact mappings
- **Executive KPIs** — business-level metrics tied to service health
- **An AI Agent** — a configured Elastic AI Assistant persona with domain expertise for the scenario's cloud platform

The platform uses these YAML definitions to generate OpenTelemetry-compatible telemetry and inject faults on demand via the Chaos Console.

## Scenarios

| Scenario | Cloud Provider | Services | Channels | Namespace | Demo Script |
|----------|---------------|----------|----------|-----------|-------------|
| [OVHcloud Network Operations](scenarios/ovh/) | OVHcloud | 6 | 12 (8 HITL + 4 Auto) | `ovhnet` | [EN](scenarios/ovh/script/OVH%20Demo%20Script%20-%20EN.html) / [FR](scenarios/ovh/script/OVH%20Demo%20Script%20-%20FR.html) |
| [Mission-Critical Radio Network](scenarios/mcnet/) | Private / sovereign | 8 | 15 (11 HITL + 4 Auto) | `mcnet` | [EN](scenarios/mcnet/script/Mission-Critical%20Demo%20Script%20-%20EN.html) / [FR](scenarios/mcnet/script/Mission-Critical%20Demo%20Script%20-%20FR.html) |
| [Metropolitan Fire & Rescue Operations](scenarios/firerescue/) | Multi-cloud (AWS / GCP / Azure) | 9 | 20 (15 HITL + 5 Auto) | `fire` | [EN](scenarios/firerescue/script/Fire%20Rescue%20Demo%20Script%20-%20EN.md) / [FR](scenarios/firerescue/script/Fire%20Rescue%20Demo%20Script%20-%20FR.md) |
| [Multi-Site Infrastructure Supervision](scenarios/infrasup/) | Multi-site (firewalls, switches, arrays, UPS) | 9 | 20 | `infrasup` | n/a |

### Custom scenarios (beyond the standard PMM offer)

`firerescue` and `infrasup` go beyond what the PMM demo platform ships with. Their YAML (services, faults, KPIs) loads
on the platform like any other scenario, but `firerescue` also carries custom assets (a Command centre dashboard with a
native map, an ML job, mimicked Synthetics monitors, demo scripts) that the platform's deployer does not provision. Run
them where you control the engine, or provision the extras from outside:

- **Local engine + your own Elastic Cloud Serverless project (one command, `firerescue`):**

  ```bash
  export EC_API_KEY=<Elastic Cloud API key>
  python3 scenarios/firerescue/local_serverless.py up --feed     # create project, start engine, provision everything
  python3 scenarios/firerescue/local_serverless.py down          # stop the engine and delete the project
  ```

  It expects an `engine/` folder at the repo root (not part of this repository), creates the project, writes the engine's
  `.env` (mode 600, git-ignored), starts the engine, waits for its auto-deploy, then imports the dashboard, map and ML job
  and creates the Synthetics monitors. The Chaos Console is then at `http://localhost:8080/chaos`.
- **Existing platform you cannot modify:** run `KIBANA_URL=… ELASTIC_URL=… API_KEY=… scenarios/firerescue/provision.sh --feed`.
- **Any other scenario (e.g. `infrasup`) locally:** link it into the engine (`ln -s "$PWD/scenarios/<id>" engine/scenarios/<id>`),
  set `ACTIVE_SCENARIO=<id>` plus the Elastic/OTLP variables in `engine/.env`, then run `engine/start.sh`. `local_serverless.py`
  is specific to `firerescue` (dashboard and Synthetics provisioning).

See [`scenarios/firerescue/README.md`](scenarios/firerescue/README.md) for details.

## Directory Structure

```
scenarios/
  <scenario_id>/
    README.md                # Scenario documentation
    scenario.yaml            # Master config: hosts, clusters, agent, KPIs, trace attributes
    services/
      <service-name>.yaml    # Service definition: topology, metrics, logs, state
    channels/
      <NN>-<slug>.yaml       # Fault channel: error template, runbook, RCA clues, business impact
    script/
      *.html / *.md          # Demo scripts for presenters
```

## Schema DSL Reference

All scenarios use **schema version 1.2**. Key constructs:

| Construct | Purpose | Example |
|-----------|---------|---------|
| `sample` | Generate random values | `{randint: [1, 100]}`, `{uniform: [0.0, 1.0], round: 2}`, `{choice: [a, b, c]}` |
| `if_active` / `else` | Conditional on fault injection (inside `sample` only) | `{if_active: {randint: [80, 100]}, else: {randint: [1, 10]}}` |
| `metric` | Emit a metric data point | `{name: lb.rps, value: {var: rps}, unit: req/s}` |
| `log` | Emit a log entry | `{level: INFO, message: '...', attrs: {...}}` |
| `every` | Periodic sub-steps | `{seconds: 10, state_key: _last_check, steps: [...]}` |
| `counter` | Increment state | `{state_key: _poll_idx, by: 1}` |
| `expr` | Computed value | `{expr: "round(used / total * 100, 1)"}` |
| `format` | String interpolation | `{format: "10.0.{a}.{b}", a: {randint: [1, 254]}}` |
| `var` | Reference a sampled variable | `{var: latency_p50}` |

**Important:** `if_active` / `else` works only inside `sample` blocks. Do not use it in `log.level` or `log.message` fields — those expect plain strings.

## Uploading a Scenario

The Chaos Console expects a zip with exactly one top-level directory named after the `scenario_id`:

```bash
cd scenarios/
zip -r ovh.zip ovh/ -x "*.DS_Store"
```

Upload `ovh.zip` via the Chaos Console UI.

## Creating a New Scenario

1. Create `scenarios/<id>/` with `scenario.yaml`, `services/`, and `channels/` directories
2. Set `scenario_id` in `scenario.yaml` to match the directory name
3. Define services with topology, metrics, logs, and `if_active` degradation patterns
4. Define channels with investigation runbooks using real CLI commands, error templates, and business impact mappings
5. Validate: all service names in channels must match service YAML filenames; all `business_impact[].kpi` names must exist in `executive_kpi_emissions`
6. Zip from the `scenarios/` directory and upload
