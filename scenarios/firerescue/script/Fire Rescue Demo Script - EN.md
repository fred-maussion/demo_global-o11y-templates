# Metropolitan Fire & Rescue Operations — End-to-End Demo Script

Elastic Observability + AI-assisted incident response on an emergency-response platform

| | |
| --- | --- |
| Primary fault (HITL) | CH-01: SMS Gateway Timeout — error code `FIRE-SMS-GW-TIMEOUT` |
| Background fault (Auto) | CH-18: Geoloc Pod OOMKill — error code `FIRE-GEOLOC-OOMKILL` |
| Duration | ~12 minutes |

Before starting: make sure the **Fire & Rescue · Command centre** dashboard is provisioned (see `README.md`, `provision.sh --feed` on a locked-down demo), then inject **CH-01 (SMS Gateway Timeout)** from the Chaos Console (`/chaos`). Also inject **CH-18 (Geoloc Pod OOMKill)** — it auto-remediates in the background and is revealed at the end.

> Presenter note: the dashboard, the logs, the ES|QL queries and the fault behaviour below were checked on this scenario. The AI assistant, case, runbook and email-approval beats (Acts 3–5) follow the platform's standard flow — run them once on the target demo before presenting.

---

## Act 1 — The Business Impact

Command centre dashboard

Every emergency-response platform is a chain: calls, dispatch, crew alerting, radio, engine geolocation — spread over several clouds and stations. Observing all of it in one place, and tying technical signals to the **departure delay** the public actually feels, is the challenge. \
\
Elastic ingests any type of data into one Search AI database, which makes it the foundation for a true 360-degree view. \
\
Open **Fire & Rescue · Command centre**. The header shows the critical-alert banner and the KPI tiles: IS availability and SLO burn rate, engines on call, **departure delay against the 72 s objective**, site uptime, APM latency. The departure delay is now above target and the SLO burns faster than it should. The service-weather tile for **alert-sms** has turned Critical. \
\
As an SRE, our job is to analyse the incident, execute the remediation and deliver a root cause analysis — while the operations director keeps a real-time eye on the departure delay.

Point out: the banner (`alert-sms`), **Departure delay** KPI above 72 s, the **service weather** tile for alert-sms, the SLO panel (SMS delivery line well above 400 ms), and the live **engine map** — operations are still running, but crews are being alerted late.

---

## Act 2 — Finding the Needle

Discover

Click the **Discover ↗** chip on the *Active alerts* panel (or use **Logs (Discover)** in the drill-down row). In the ES|QL editor, use the queries below.

Tab 1 — Data source

Tab 2 — ML Categorisation

```
FROM logs.otel.fire, logs.otel.fire.*, logs.ecs.fire, logs.ecs.fire.*
// Focus on ERROR log messages
```

```
FROM logs.otel.fire, logs.otel.fire.*, logs.ecs.fire, logs.ecs.fire.*
| WHERE severity_text == "ERROR"
| STATS count=COUNT() BY category=CATEGORIZE(body.text)
| SORT count DESC
```

An SRE journey can start from anywhere in Elastic. Let's see how it helps find the needle in the haystack among the logs of nine services across AWS, GCP and Azure. Elastic brings deep data exploration across signals through Kibana and ES|QL, and its agentic capabilities lower the learning curve by translating natural language into queries. \
\
Using **Tab 1**, I scope to the fire-brigade namespace only, filtering out any other scenario on the platform. I immediately see a sudden spike in log volume.

Focus on ERROR log messages

I express my intent and the assistant translates it into the right ES|QL filter. There is a sharp increase in ERROR messages — but which one drives it? \
\
Machine Learning log categorisation answers that. Switching to **Tab 2**, `CATEGORIZE()` groups the error logs by pattern and sorts them by count, pinpointing the category behind the surge. The **ML · log anomalies** panel of the dashboard shows the same surge as an anomaly.

Open a log from the top category with the **expand** button; `body.text` holds the unstructured message.

`FIRE-SMS-GW-TIMEOUT` is the reason behind the spike. The log tells us the SMS operator gateway times out on a route (for example `operator-route-b`) for a given station, with a p95 above the 400 ms threshold and a growing queue with retries. \
\
But what does that mean for the engines, and where does it come from? The answer lies in the traces and the service map: open the **APM · service map** section — alert-sms is highlighted and its callers feel it. \
\
What if we asked our agent to run a first-level analysis?

---

## Act 3 — AI-Assisted Analysis

AI Assistant

Click **"Explain this log entry"**.

With the Elastic AI Context Engine, the agent has the context and the skills to determine an initial root cause from the unstructured error, assess the impact and propose next steps. \
\
It identifies that `FIRE-SMS-GW-TIMEOUT` comes from a degraded SMS operator route: crew alert messages queue up and are retried, acknowledgements arrive late, and **cad-dispatch** therefore shows a longer departure delay for VSAV and FPT engines — the cascade from slow alert delivery to late engine departure. \
\
Now let's turn this into an official case.

Click **"Start conversation"**.

We enter a conversation with the **Fire & Rescue Operations Analyst** agent, which carries over the analysis context. We want a dashboard that tracks this specific error so we have clear evidence once it is fixed.

Create a dashboard to track progress of this FIRE-SMS-GW-TIMEOUT issue

Once created, click the **dashboard preview** — error rate over time, affected stations and routes, SMS p95 latency and departure delay. Save the dashboard.

---

## Act 4 — Case Creation & Runbook

Human-in-the-Loop

Let's turn this context and dashboard into an actionable case, with the remediation taken from the internal runbook.

Create an observability case and link the dashboard to track the resolution. Find the appropriate remediation actions from the internal runbook.

Click **"Go to case"**.

The case consolidates the investigation and the exact remediation steps from the runbook: confirm the degraded route and its config version, check the SMS queue depth and retries, correlate the acknowledgement wait in cad-dispatch, then **fail over to the secondary SMS route** and watch the p95 return under 400 ms. \
\
The runbook requires **manual approval**: crew alerting is life-critical, so rerouting the operator traffic must be validated by an SRE.

---

## Act 5 — The Reveal: Auto-Remediation Was Already Running

Auto-Remediate

So far we saw how Elastic's AI shortens detection and resolution. What if the system could heal itself? \
\
In the background, a second incident — `FIRE-GEOLOC-OOMKILL` — was detected, triaged and analysed automatically, with a root cause and an evidence-backed confidence score. The **geoloc-engins** pods ran out of memory (exit code 137) because the position buffer grew past the container limit; engine positions froze briefly at each restart (visible on the **engine map** and in the *Kubernetes · pods* panel). The runbook for this condition allows automation: restart the pod and flush the buffer, with no dispatch lost. \
\
All of this was packaged in a case, waiting for the SRE to approve the primary SMS remediation. Sounds too good to be true? Let's look.

Click the **email notification** → open the **Case** (show briefly) → click **"conversation"** → **validate the remediation**.

The workflow executes the runbook plan and keeps the case updated until resolution; the human-in-the-loop check is enforced before the SMS route failover. \
\
Go back to the **case or the Command centre** and watch the recovery: SMS p95 drops under 400 ms, the departure delay returns under 72 s, the banner clears and the service-weather tile turns Nominal.

---

## Act 6 — Closing

You have seen how Elastic's native agentic capabilities take SREs from the needle in the logs to full incident resolution on an emergency-response platform — while keeping human control over critical remediation. \
\
From CAD dispatch and crew alerting to radio, engine geolocation, station WAN links and the public recruitment site — plus synthetic monitoring of every service — Elastic observes it all in a single platform, correlates signals across services and clouds, and uses AI to accelerate every step of the incident lifecycle. Everything is reachable from the dashboard: open any panel in Discover, or jump to APM, SLOs, Synthetics and Machine Learning.

---

## Appendix — Demo Flow Timeline

**T-0:00** — Inject CH-01 (SMS Gateway Timeout, HITL) + CH-18 (Geoloc Pod OOMKill, Auto) from the Chaos Console

**T+0:30** — Open the Command centre, show departure delay, SLO burn and service weather

**T+1:30** — Navigate to Discover (chip on the alerts panel), run the Tab 1 ES|QL query, show the log spike

**T+3:00** — Run the Tab 2 ES|QL (CATEGORIZE) → identify FIRE-SMS-GW-TIMEOUT; show the ML anomaly panel

**T+4:00** — Expand the log entry, show body.text, click "Explain this log entry"

**T+5:30** — AI analysis: root cause, cascade to departure delay, next steps

**T+6:30** — Start conversation → ask the agent to create a tracking dashboard

**T+8:00** — Ask the agent to create a case with the runbook remediation

**T+9:30** — Reveal: auto-remediation of CH-18 was running in the background

**T+10:30** — Email notification → approve the HITL remediation for CH-01

**T+11:30** — Watch resolution on the Command centre: p95 and departure delay recover, banner clears

**T+12:00** — Closing remarks

---

## Appendix — Key facts for presenters

| Item | Value |
| --- | --- |
| Primary fault | `FIRE-SMS-GW-TIMEOUT` — SMS operator route degraded (p95 above 400 ms, queue and retries growing) |
| Auto-remediate | CH-18 `FIRE-GEOLOC-OOMKILL` — restart the geoloc pod and flush the position buffer |
| Root cause | Degraded operator route on alert-sms; unbounded position buffer on geoloc-engins |
| Runbook action | Fail over to the secondary SMS route (HITL); restart geoloc pod (auto) |
| KPI impact | Departure delay above the 72 s objective, SMS p95 above 400 ms, SLO burn rate |
| Cascade | alert-sms → cad-dispatch → engine departure |
| AI agent | Fire & Rescue Operations Analyst |
| Quick triggers | Chaos Console at `/chaos`, or `POST /api/chaos/trigger` with the channel number |
