#!/usr/bin/env bash
# Import the Fire & Rescue command-centre dashboard (native map + custom panels + ML swimlane) and the ML job.
#   KIBANA_URL=https://<kibana> ELASTIC_URL=https://<es> API_KEY=<key> [KIBANA_SPACE=<id>] ./import.sh
# Also creates the (disabled) Synthetics monitors; start the result feeder separately: python3 ../synthetics/synthetics.py run
# Needs the firerescue scenario running so the queried indices contain data.
set -euo pipefail
: "${KIBANA_URL:?set KIBANA_URL}" "${ELASTIC_URL:?set ELASTIC_URL}" "${API_KEY:?set API_KEY}"
d="$(cd "$(dirname "$0")" && pwd)"; prefix=""; [ -n "${KIBANA_SPACE:-}" ] && prefix="/s/${KIBANA_SPACE}"
base="$(mktemp)"; tmp="$base.ndjson"; trap 'rm -f "$base" "$tmp"' EXIT   # Kibana requires the .ndjson extension
OUT="$tmp" python3 "$d/build_ndjson.py"   # absolute links use KIBANA_URL; the temp file is not kept
H=(-H "Authorization: ApiKey ${API_KEY}" -H "Content-Type: application/json")
job=firerescue-log-categories
# ML anomaly detection job (log categorisation) + datafeed; ignore "already exists"
curl -sS -X PUT "${ELASTIC_URL}/_ml/anomaly_detectors/${job}" "${H[@]}" --data-binary @"$d/ml/job.json" >/dev/null || true
curl -sS -X PUT "${ELASTIC_URL}/_ml/datafeeds/datafeed-${job}" "${H[@]}" --data-binary @"$d/ml/datafeed.json" >/dev/null || true
curl -sS -X POST "${ELASTIC_URL}/_ml/anomaly_detectors/${job}/_open" "${H[@]}" >/dev/null || true
curl -sS -X POST "${ELASTIC_URL}/_ml/datafeeds/datafeed-${job}/_start" "${H[@]}" -d '{"start":"now-2h"}' >/dev/null || true
# dashboard + map saved objects
curl -sS -X POST "${KIBANA_URL}${prefix}/api/saved_objects/_import?overwrite=true" \
  -H "kbn-xsrf: true" -H "Authorization: ApiKey ${API_KEY}" -F file=@"$tmp"; echo
python3 "$d/../synthetics/synthetics.py" setup
echo "Open: ${KIBANA_URL}${prefix}/app/dashboards#/view/firerescue-command-centre"
