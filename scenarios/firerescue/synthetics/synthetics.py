#!/usr/bin/env python3
"""Mimic Elastic Synthetics for the Fire & Rescue scenario (stdlib only, fictional endpoints).

  ELASTIC_URL=... KIBANA_URL=... API_KEY=... python3 synthetics.py setup   # create the monitors (idempotent)
  ELASTIC_URL=... KIBANA_URL=... API_KEY=... python3 synthetics.py run     # feed check results every 60 s

The monitors are created *disabled* (the hostnames do not exist, so real probes would only fail); this script
writes the Heartbeat-shaped results into synthetics-http-* / synthetics-browser-* instead.
Results follow the live scenario: a service with ERROR logs in the last 2 minutes answers 503 (monitor down),
a service with many WARN answers slowly, and the "recruitment application" journey uses the web.journey.step_ms
metrics and fails when portal-api / first-aid-app / api-gateway are erroring (trigger a fault channel to see it).
"""
import json, os, random, ssl, sys, time, uuid, urllib.request, datetime as dt

ES, KB, KEY = (os.environ.get(k, "").rstrip("/") for k in ("ELASTIC_URL", "KIBANA_URL", "API_KEY"))
if not (ES and KB and KEY):
    sys.exit("set ELASTIC_URL, KIBANA_URL and API_KEY")
try:
    import certifi; CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()

LOCS = [("europe-west3-a", "Europe - Germany", 50.110924, 8.682127, 0), ("europe-west2-a", "Europe - United Kingdom", 51.5074, -0.1278, 14)]
SERVICES = {  # service -> (path, base latency ms)
    "api-gateway": ("/healthz", 38), "portal-api": ("/healthz", 52), "first-aid-app": ("/healthz", 61),
    "cad-dispatch": ("/api/v1/health", 47), "geoloc-engins": ("/healthz", 33), "ops-database": ("/status", 29),
    "sso-agents": ("/health", 58), "alert-sms": ("/healthz", 44), "radio-gateway": ("/status", 41)}
STEPS = ["accueil", "recrutement", "formulaire", "envoi_dossier", "confirmation"]
STEP_PATH = {"accueil": "/", "recrutement": "/recrutement", "formulaire": "/recrutement/candidature", "envoi_dossier": "/recrutement/candidature/envoi", "confirmation": "/recrutement/confirmation"}
JOURNEY_DEPS = {"portal-api", "first-aid-app", "api-gateway"}
SITE = "www.firerescue.example"
JOURNEY_SCRIPT = ("step('Accueil', async () => { await page.goto('https://%s/'); });\n"
  "step('Recrutement', async () => { await page.click('text=Recrutement'); });\n"
  "step('Formulaire', async () => { await page.click('text=Candidater'); });\n"
  "step('Envoi du dossier', async () => { await page.click('button[type=submit]'); });\n"
  "step('Confirmation', async () => { await page.waitForSelector('text=Dossier reçu'); });" % SITE)


def call(url, method="GET", body=None, headers=None):
    h = {"Authorization": "ApiKey " + KEY, "Content-Type": "application/json", "kbn-xsrf": "true", "Elastic-Api-Version": "2023-10-31"}
    h.update(headers or {})
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=h), context=CTX, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def esql(q):
    r = call(ES + "/_query", "POST", {"query": q})
    cols = [c["name"] for c in r["columns"]]
    return [dict(zip(cols, v)) for v in r["values"]]


MONITORS = [{"name": f"{s} · health", "type": "http", "url": f"https://{s}.firerescue.example{p}", "service": s} for s, (p, _) in SERVICES.items()]
MONITORS.append({"name": "Recruitment site · availability", "type": "http", "url": f"https://{SITE}/recrutement", "service": "portal-api"})
MONITORS.append({"name": "Recruitment application journey", "type": "browser", "service": None})


def setup():
    existing = {m["name"]: m for m in call(KB + "/api/synthetics/monitors?perPage=200").get("monitors", [])}
    out = {}
    for m in MONITORS:
        if m["name"] in existing:
            out[m["name"]] = existing[m["name"]]["config_id"]; continue
        body = {"name": m["name"], "type": m["type"], "schedule": 1, "enabled": False, "tags": ["fire", "firerescue"],
                "locations": [l[0] for l in LOCS]}
        if m["type"] == "http":
            body.update(url=m["url"], max_redirects="0")
        else:
            body["inline_script"] = JOURNEY_SCRIPT
        out[m["name"]] = call(KB + "/api/synthetics/monitors", "POST", body)["config_id"]
        print("created", m["name"])
    return out


def health():
    q = ('FROM logs.otel.fire | WHERE @timestamp > NOW() - 2 minutes | STATS err = COUNT(*) WHERE severity_text IN ("ERROR","FATAL"), '
         'warn = COUNT(*) WHERE severity_text == "WARN" BY svc = resource.attributes.service.name')
    return {r["svc"]: (r["err"] or 0, r["warn"] or 0) for r in esql(q)}


def steps_ms():
    q = ('FROM metrics-generic.otel-default | WHERE @timestamp > NOW() - 10 minutes AND metrics.web.journey.step_ms IS NOT NULL '
         '| STATS ms = AVG(metrics.web.journey.step_ms) BY step = attributes.step')
    d = {r["step"]: r["ms"] for r in esql(q)}
    return {s: d.get(s) or {"accueil": 900, "recrutement": 1200, "formulaire": 1500, "envoi_dossier": 2900, "confirmation": 800}[s] for s in STEPS}


def iso(t): return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def common(cid, m, loc, now, status, dur_us, mtype):
    return {"@timestamp": iso(now), "ecs": {"version": "8.0.0"}, "config_id": cid, "meta": {"space_id": "default"},
        "agent": {"name": "synthetics-" + loc[0], "type": "heartbeat", "version": "9.2.0"},
        "observer": {"name": loc[0], "geo": {"name": loc[1], "location": f"{loc[2]}, {loc[3]}"}},
        "monitor": {"id": cid, "name": m["name"], "type": mtype, "status": status, "origin": "ui", "fleet_managed": True,
                    "duration": {"us": int(dur_us)}, "check_group": str(uuid.uuid4()), "timespan": {"gte": iso(now), "lt": iso(now + 60)}},
        "tags": ["fire", "firerescue"],
        "summary": {"up": 1 if status == "up" else 0, "down": 0 if status == "up" else 1, "attempt": 1, "max_attempts": 2, "final_attempt": True,
                    "retry_group": str(uuid.uuid4()), "status": status}}


def feed(ids):
    now = time.time(); h = health(); sm = steps_ms(); bulk = []
    def add(stream, doc): bulk.append(json.dumps({"create": {"_index": stream}})); bulk.append(json.dumps(doc))
    for m in MONITORS:
        cid = ids[m["name"]]
        for loc in LOCS:
            if m["type"] == "http":
                err, warn = h.get(m["service"], (0, 0)); down = err >= 5
                base = SERVICES.get(m["service"], ("", 60))[1] + loc[4]
                lat = base * (1 + min(warn, 60) / 15) * random.uniform(.85, 1.2) if not down else 16000 * 1000 / 1000
                d = common(cid, m, loc, now, "down" if down else "up", lat * 1000, "http")
                host = m["url"].split("/")[2]; path = "/" + m["url"].split("/", 3)[3]
                d["url"] = {"full": m["url"], "scheme": "https", "domain": host, "port": 443, "path": path}
                d["event"] = {"dataset": "http"}; d["data_stream"] = {"type": "synthetics", "dataset": "http", "namespace": "default"}
                d["http"] = {"rtt": {"total": {"us": int(lat * 1000)}}, "response": {"status_code": 503 if down else 200, "mime_type": "application/json", "body": {"bytes": 64}}}
                if down:
                    d["error"] = {"type": "validate", "message": "received status code 503 expected 200"}
                add("synthetics-http-default", d)
            else:
                failing = any(h.get(s, (0, 0))[0] >= 5 for s in JOURNEY_DEPS)
                cg = str(uuid.uuid4()); t = now; total = 0; fail_idx = 3 if failing else None
                ds = {"type": "synthetics", "dataset": "browser", "namespace": "default"}
                for i, s in enumerate(STEPS):
                    if fail_idx is not None and i > fail_idx: break
                    ms = sm[s] * random.uniform(.9, 1.15) + loc[4] * 3
                    bad = fail_idx == i
                    sd = common(cid, m, loc, t, "down" if bad else "up", ms * 1000, "browser")
                    sd.pop("summary"); sd["monitor"]["check_group"] = cg
                    sd["event"] = {"type": "step/end"}; sd["data_stream"] = ds
                    sd["synthetics"] = {"type": "step/end", "index": i + 1, "journey": {"id": cid, "name": m["name"]},
                        "step": {"index": i + 1, "name": s.replace("_", " ").capitalize(), "status": "failed" if bad else "succeeded", "duration": {"us": int(ms * 1000)}}}
                    sd["url"] = {"full": f"https://{SITE}{STEP_PATH[s]}", "domain": SITE, "path": STEP_PATH[s]}
                    if bad: sd["error"] = {"type": "step", "message": "page.click: Timeout 30000ms exceeded (submission API returned 503)"}
                    add("synthetics-browser-default", sd); total += ms; t += ms / 1000
                status = "down" if failing else "up"
                for typ in ("journey/end", "heartbeat/summary"):
                    e = common(cid, m, loc, now + total / 1000, status, total * 1000, "browser")
                    e["monitor"]["check_group"] = cg; e["data_stream"] = ds
                    e["synthetics"] = {"type": typ, "journey": {"id": cid, "name": m["name"], "tags": ["fire"]}}
                    if typ == "journey/end": e.pop("summary")
                    else: e["summary"]["retry_group"] = cg
                    add("synthetics-browser-default", e)
    r = call(ES + "/_bulk", "POST", ("\n".join(bulk) + "\n").encode(), {"Content-Type": "application/x-ndjson"})
    bad = [i for i in r["items"] if i["create"].get("error")]
    print(time.strftime("%H:%M:%S"), f"{len(r['items'])} docs, {len(bad)} errors", bad[:1] if bad else "")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    ids = setup()
    if cmd == "run":
        while True:
            try: feed(ids)
            except Exception as e: print("feed error:", e)
            time.sleep(60)
    elif cmd == "once": feed(ids)
