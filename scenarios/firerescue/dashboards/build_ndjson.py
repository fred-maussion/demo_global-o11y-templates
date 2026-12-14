#!/usr/bin/env python3
"""Build firerescue-command-centre.ndjson (stdlib only) from spec.json + panel HTML.

Contents: native Maps saved object (engines on real routes), the dashboard
(custom panels + native map panel + ML anomaly swimlane). Import with import.sh.
"""
import json, os, pathlib, urllib.parse
here = pathlib.Path(__file__).parent
spec = json.loads((here / "spec.json").read_text())
map_obj = json.loads((here / "map" / "firerescue-fleet-map.ndjson").read_text().splitlines()[0])
ML_JOB = json.loads((here / "ml" / "job.json").read_text()).get("job_id", "firerescue-log-categories")

DESCRIPTION = ("**Command centre** for a metropolitan fire & rescue service (fictional data): KPIs, live engine map on real "
    "road routes, ongoing interventions, departure delay, service health and alerts, SLO burn rate, infrastructure, "
    "public web (Core Web Vitals, regions, journey, security/edge), APM service map and ML log anomalies. "
    "Trigger a fault channel to see it react.")
DL_STYLE = "<style>.dl{position:fixed;top:5px;right:9px;z-index:9;font:600 10px var(--cc-font-family);color:#8da0d6;text-decoration:none;opacity:.75;background:#0a1228cc;padding:1px 6px;border-radius:8px}.dl:hover{opacity:1;color:#fff}</style>"
def discover_link(query):
    q = query.replace("?_tstart", "NOW() - 1 hour").replace("?_tend", "NOW()")
    return ('<a class="dl" title="Open this panel\'s query in Discover" href="/app/discover#/?_g=(time:(from:now-1h,to:now))&_a=(dataSource:(type:esql),'
            "query:(esql:'" + urllib.parse.quote(q, safe="") + "'))\">Discover ↗</a>")
panels = []
for p in spec["panels"]:
    if p["file"].startswith("18-"): continue  # replaced by the native APM service map
    g = p["grid"]; pid = p["file"].split(".")[0]
    panels.append({"type": "custom_content", "panelIndex": pid,
        "gridData": {**g, "i": pid},
        "embeddableConfig": {"title": p["title"], "esql_query": [p["query"]],
                             "template": DL_STYLE + (here / p["file"]).read_text() + discover_link(p["query"])}})
# native map (left column, rows 11-31)
panels.append({"type": "map", "panelIndex": "map", "panelRefName": "panel_map",
    "gridData": {"x": 0, "y": 11, "w": 28, "h": 20, "i": "map"},
    "embeddableConfig": {"title": "Engine geolocation · live (112 engines on real routes)", "enhancements": {}, "hidePanelTitles": False}})
# native APM service map
panels.append({"type": "apm_service_map", "panelIndex": "svcmap",
    "gridData": {"x": 0, "y": 84, "w": 16, "h": 14, "i": "svcmap"},
    "embeddableConfig": {"title": "Service map", "environment": "ENVIRONMENT_ALL", "enhancements": {}}})
# ML anomaly swimlane (log categories)
panels.append({"type": "ml_anomaly_swimlane", "panelIndex": "ml",
    "gridData": {"x": 36, "y": 98, "w": 12, "h": 10, "i": "ml"},
    "embeddableConfig": {"title": "ML · log anomalies by category", "jobIds": [ML_JOB],
                         "swimlaneType": "overall", "enhancements": {}}})
KB = os.environ.get("KIBANA_URL", "").rstrip("/")  # absolute URLs: Kibana flags relative external links as invalid
LINKS = [("Services (APM)", "/app/apm/services"), ("Traces", "/app/apm/traces"), ("Dependencies", "/app/apm/dependencies"),
         ("Logs (Discover)", "/app/discover#/?_g=(time:(from:now-1h,to:now))&_a=(dataSource:(type:esql),query:(esql:'FROM logs.otel.fire | SORT @timestamp DESC | LIMIT 200'))"),
         ("Synthetics", "/app/synthetics"), ("SLOs", "/app/slos"), ("Alerts", "/app/observability/alerts"),
         ("Infrastructure", "/app/metrics/inventory"), ("Machine learning", "/app/ml/anomalyDetection"),
         ("Systems operations dashboard", "/app/dashboards#/view/fire-exec-dashboard"),
         ("Executive KPIs dashboard", "/app/dashboards#/view/fire-business-exec-dashboard"),
         ("Kubernetes overview", "/app/dashboards#/view/kubernetes_otel-7b1ac87f-60ea-477f-b506-8a248026afbb")]
panels.append({"type": "links", "panelIndex": "nav", "gridData": {"x": 0, "y": 4, "w": 48, "h": 3, "i": "nav"},
    "embeddableConfig": {"title": "Drill down · native Kibana apps & dashboards", "layout": "horizontal", "enhancements": {},
        "links": [{"id": f"l{i}", "type": "externalLink", "order": i, "label": l, "destination": KB + d} for i, (l, d) in enumerate(LINKS)]}})
# Collapsible sections: top = banner, drill-down links, KPIs; everything else lives in a section.
by_id = {p_["panelIndex"]: p_ for p_ in panels}
by_id["19-services"]["gridData"].update(x=16, w=16); by_id["20-trace"]["gridData"].update(x=32, w=16)
SECTIONS = [("Operations · engines & interventions", False, ["map", "04-interventions", "05-nature", "06-delay", "07-engine-type", "08-stations"]),
            ("APM · service map, latency, errors, SLO & ML", False, ["svcmap", "19-services", "20-trace", "21-p95", "22-errors", "11-slo", "ml"]),
            ("IT supervision · services, alerts & infrastructure", True, ["09-weather", "10-alerts", "12-gauges", "13-wan", "14-pods"]),
            ("Public website · web vitals, journey & edge", True, ["15-web", "16-response", "17-journey", "23-pages", "24-http", "25-sources", "26-edge"]),
            ("Synthetic monitoring · HTTP checks & browser journey", True, ["27-synth-http", "28-synth-journey"])]
sections = []; sec_y = 14
for n, (title, collapsed, ids) in enumerate(SECTIONS):
    sid = f"sec{n}"; base = min(by_id[i]["gridData"]["y"] for i in ids)
    for i in ids:
        g = by_id[i]["gridData"]; g["y"] -= base; g["sectionId"] = sid
    sections.append({"title": title, "collapsed": collapsed, "gridData": {"i": sid, "y": sec_y + n}})
for p_ in panels:  # top-level panels (banner stays at 0)
    if "sectionId" not in p_["gridData"] and p_["panelIndex"] != "nav" and p_["gridData"]["y"] >= 4: p_["gridData"]["y"] += 3
# filter controls (apply to every panel whose index has the field)
CTRL = {"svc": {"type": "optionsListControl", "order": 0, "width": "medium", "grow": True, "explicitInput": {
            "id": "svc", "fieldName": "resource.attributes.service.name", "title": "Service", "dataViewId": "logs.otel.fire", "searchTechnique": "prefix", "selectedOptions": []}}}
dash = {"id": spec["id"], "type": "dashboard", "managed": False,
  "coreMigrationVersion": "8.8.0", "typeMigrationVersion": "10.3.0",
  "references": [{"name": "panel_map", "type": "map", "id": map_obj["id"]},
                 {"name": "controlGroup_svc:optionsListDataView", "type": "index-pattern", "id": "logs.otel.fire"},
                 {"name": "tag-ref-tag-fire", "type": "tag", "id": "tag-fire"}],
  "attributes": {"title": spec["title"], "description": DESCRIPTION, "timeRestore": True,
    "timeFrom": spec["time_range"]["from"], "timeTo": spec["time_range"]["to"],
    "optionsJSON": json.dumps({"autoApplyFilters": True, "hidePanelBorders": False, "hidePanelTitles": False,
                               "syncColors": False, "syncCursor": True, "syncTooltips": False, "useMargins": True}),
    "kibanaSavedObjectMeta": {"searchSourceJSON": "{}"},
    "panelsJSON": json.dumps(panels), "sections": sections,
    "controlGroupInput": {"chainingSystem": "HIERARCHICAL", "controlStyle": "oneLine", "showApplySelections": False,
        "ignoreParentSettingsJSON": json.dumps({"ignoreFilters": False, "ignoreQuery": False, "ignoreTimerange": False, "ignoreValidations": False}),
        "panelsJSON": json.dumps(CTRL)}}}
out = pathlib.Path(os.environ.get("OUT", here / "firerescue-command-centre.ndjson"))
out.write_text("\n".join(json.dumps(o, ensure_ascii=False) for o in (map_obj, dash)) + "\n")
print(f"wrote {out}: {len(panels)} panels")
