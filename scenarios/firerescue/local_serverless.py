#!/usr/bin/env python3
"""Spin up (or tear down) the Fire & Rescue demo on a local engine + an Elastic Cloud Serverless project (stdlib only).

  export EC_API_KEY=<Elastic Cloud API key>          # org API key with Admin / project-creation rights
  python3 local_serverless.py up   [--name firerescue-demo] [--region aws-eu-west-1] [--engine ../../engine]
                                   [--skip-create] [--no-provision] [--feed] [--dry-run]
  python3 local_serverless.py down [--yes]            # stop the engine and delete the Serverless project

`up` does, in order: create an Observability project (tier complete) and wait for it -> save the admin credentials to
<engine>/.elastic-credentials -> create a 30-day Elasticsearch API key -> write <engine>/.env -> link this scenario into
the engine -> start the engine on :8080 -> import the dashboard / ML job / Synthetics monitors (provision.sh).
Secrets are only written to files under the (git-ignored) engine folder with mode 600; they are never printed.
"""
import argparse, base64, json, os, pathlib, re, shutil, signal, ssl, subprocess, sys, time, urllib.request, urllib.error

HERE = pathlib.Path(__file__).resolve().parent
SCENARIO = HERE.name
CLOUD = os.environ.get("EC_BASE_URL", "https://api.elastic-cloud.com").rstrip("/")
try:
    import certifi; CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()


def http(method, url, body=None, headers=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=timeout) as r:
            raw = r.read(); return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {url.split('?')[0]} -> HTTP {e.code}: {e.read().decode()[:300]}")


def cloud(method, path, body=None):
    key = os.environ.get("EC_API_KEY") or sys.exit("EC_API_KEY is not set (create one at https://cloud.elastic.co/account/keys)")
    return http(method, CLOUD + "/api/v1/serverless" + path, body, {"Authorization": "ApiKey " + key})


def write_secret(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: f.write(text)
    os.chmod(path, 0o600)


def read_env(path):
    return dict(l.strip().split("=", 1) for l in open(path) if "=" in l and not l.lstrip().startswith("#")) if os.path.exists(path) else {}


def up(a):
    engine = pathlib.Path(a.engine).resolve()
    if not (engine / "start.sh").exists(): sys.exit(f"engine not found at {engine} (use --engine PATH)")
    creds_file, env_file = engine / ".elastic-credentials", engine / ".env"
    plan = ["create Serverless Observability project '%s' (%s, tier complete) and wait" % (a.name, a.region),
            "save credentials to %s" % creds_file, "create a 30-day Elasticsearch API key", "write %s" % env_file,
            "link scenarios/%s into the engine" % SCENARIO, "start the engine on :8080",
            "" if a.no_provision else "run provision.sh (dashboard, map, ML job, Synthetics monitors)"]
    if a.dry_run:
        print("Dry run - would:\n" + "\n".join(" - " + p for p in plan if p)); return
    if a.skip_create:
        c = read_env(creds_file); es, kb, ingest = c["ELASTICSEARCH_URL"], c["KIBANA_URL"], c["INGEST_URL"]
        user, pwd = c["ELASTICSEARCH_USERNAME"], c["ELASTICSEARCH_PASSWORD"]
    else:
        print("Creating project", a.name, "...")
        r = cloud("POST", "/projects/observability", {"name": a.name, "region_id": a.region, "product_tier": "complete"})
        pid, ep, cr = r["id"], r["endpoints"], r["credentials"]
        es, kb, ingest, user, pwd = ep["elasticsearch"], ep["kibana"], ep.get("ingest", ""), cr["username"], cr["password"]
        write_secret(creds_file, f"# Project: {a.name} | id={pid}\nELASTICSEARCH_URL={es}\nKIBANA_URL={kb}\nAPM_URL={ep.get('apm','')}\n"
                                  f"INGEST_URL={ingest}\nELASTICSEARCH_USERNAME={user}\nELASTICSEARCH_PASSWORD={pwd}\n")
        t0 = time.time()
        while True:
            phase = cloud("GET", f"/projects/observability/{pid}/status").get("phase")
            print(f"  status: {phase} ({int(time.time()-t0)}s)")
            if phase == "initialized": break
            if time.time() - t0 > 900: sys.exit("project did not initialise within 15 minutes")
            time.sleep(15)
    basic = {"Authorization": "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode()}
    for _ in range(40):  # the endpoint can need a moment after 'initialized'
        try: http("GET", es + "/", headers=basic, timeout=15); break
        except SystemExit: time.sleep(10)
    key = http("POST", es + "/_security/api_key", {"name": SCENARIO + "-engine", "expiration": "30d"}, basic)["encoded"]
    write_secret(env_file, f"ACTIVE_SCENARIO={SCENARIO}\nKIBANA_URL={kb}\nELASTIC_URL={es}\nELASTIC_API_KEY={key}\n"
                           f"OTLP_ENDPOINT={ingest}\nOTLP_API_KEY={key}\nOTLP_AUTH_TYPE=ApiKey\n")
    link = engine / "scenarios" / SCENARIO
    if not link.exists(): link.symlink_to(HERE)
    env = {**os.environ, **read_env(env_file)}
    print("Starting the engine ...")
    subprocess.run(["./start.sh"], cwd=engine, env=env, check=True)
    for _ in range(30):
        try: urllib.request.urlopen("http://localhost:8080/chaos", timeout=3); break
        except Exception: time.sleep(2)
    else: print("engine not answering yet - check the engine log (/tmp/*.log)")
    if not a.no_provision:
        # the engine deploys alert rules, tags, data views and workflows into the project on first start; the dashboard
        # import needs the 'fire' tag and data views, so wait for the last alert rule (channel 20) to exist
        print("Waiting for the engine's auto-deploy (up to 15 min) ...")
        auth = {"Authorization": "ApiKey " + key, "kbn-xsrf": "true"}
        t0 = time.time()
        while time.time() - t0 < 900:
            try:
                if http("GET", kb + "/api/alerting/rules/_find?per_page=1&search_fields=name&search=CH20", headers=auth).get("total"): break
            except SystemExit: pass
            time.sleep(15)
        else: print("auto-deploy not finished after 15 min - provisioning anyway (re-run provision.sh later if the dashboard is missing)")
        time.sleep(30)  # let the first telemetry land
        penv = {**os.environ, "KIBANA_URL": kb, "ELASTIC_URL": es, "API_KEY": key}
        subprocess.run([str(HERE / "provision.sh")] + (["--feed"] if a.feed else []), env=penv, check=False)
    print(f"\nKibana:  {kb}/app/dashboards#/view/firerescue-command-centre\nChaos:   http://localhost:8080/chaos")


def down(a):
    engine = pathlib.Path(a.engine).resolve()
    pid = None
    for l in open(engine / ".elastic-credentials"):
        m = re.search(r"\bid=([0-9a-f]{32})", l)
        if l.startswith("# Project:") and m: pid = m.group(1)
    if not pid: sys.exit("project id not found in .elastic-credentials")
    if not a.yes and input(f"Delete Serverless project {pid} and stop the engine? [y/N] ").lower() != "y": return
    # stop the engine without sudo (engine/stop.sh uses 'sudo kill -9', which asks for your Mac password)
    out = subprocess.run(["pgrep", "-f", "uvicorn app.main:app"], capture_output=True, text=True).stdout.split()
    for p in out:
        try: os.kill(int(p), signal.SIGTERM)
        except OSError as e: print(f"could not stop engine pid {p}: {e}")
    print("engine stopped" if out else "engine was not running")
    cloud("DELETE", f"/projects/observability/{pid}"); print("project deleted")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["up", "down"])
    p.add_argument("--name", default="firerescue-demo"); p.add_argument("--region", default="aws-eu-west-1")
    p.add_argument("--engine", default=str(HERE.parent.parent / "engine"))
    p.add_argument("--skip-create", action="store_true", help="reuse the project saved in <engine>/.elastic-credentials")
    p.add_argument("--no-provision", action="store_true"); p.add_argument("--feed", action="store_true")
    p.add_argument("--dry-run", action="store_true"); p.add_argument("--yes", action="store_true")
    a = p.parse_args(); {"up": up, "down": down}[a.cmd](a)
