#!/usr/bin/env bash
# One-shot companion for a demo you cannot modify (the official launch demo): run it from your laptop against its
# Kibana/Elasticsearch. It imports the Command centre dashboard + native map, creates the ML job and the Synthetics
# monitors, then (optionally) keeps feeding Synthetics results. Nothing in the demo itself is changed.
#
#   KIBANA_URL=https://<kibana> ELASTIC_URL=https://<elasticsearch> API_KEY=<key> ./provision.sh          # setup only
#   KIBANA_URL=… ELASTIC_URL=… API_KEY=… ./provision.sh --feed      # setup, then feed Synthetics every 60 s (Ctrl-C to stop)
#
# API_KEY needs Kibana (dashboards, synthetics, saved objects) and Elasticsearch (ML, read logs/metrics, write synthetics-*).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
"$here/dashboards/import.sh"
if [ "${1:-}" = "--feed" ]; then exec python3 "$here/synthetics/synthetics.py" run; fi
echo "Synthetics monitors exist but are empty until results are fed: ./provision.sh --feed"
