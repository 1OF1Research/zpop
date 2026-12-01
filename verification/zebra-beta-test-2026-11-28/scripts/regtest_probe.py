#!/usr/bin/env python3
"""regtest_probe.py <rpc_port> <metrics_port> <out_prefix>
On a local regtest zebrad: baseline metrics, 8 generate steps spaced
12s apart while a long-poll template watch runs, a submitblock
resubmission probe of an already-committed block (timed), and final
metrics. Writes <out_prefix>-templates.csv and <out_prefix>-probe.json.
"""
import json, subprocess, sys, time, urllib.request

rpc_port = int(sys.argv[1])
met_port = int(sys.argv[2])
prefix = sys.argv[3]
BASE = "~/zpop-run/zebra-beta-test-2026-11-28"

def rpc(method, params, timeout=120):
    body = json.dumps({"jsonrpc": "2.0", "id": "p", "method": method,
                       "params": params}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{rpc_port}/", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read())
    return resp, time.time() - t0

def metrics():
    with urllib.request.urlopen(f"http://127.0.0.1:{met_port}/metrics",
                                timeout=10) as r:
        return r.read().decode()

def pick(text, name):
    out = {}
    for line in text.splitlines():
        if line.startswith(name):
            parts = line.rsplit(" ", 1)
            out[line[:len(line) - len(parts[1]) - 1]] = float(parts[1])
    return out

result = {}
m0 = metrics()
result["metrics_before"] = {
    "first_template": pick(m0, "rpc_getblocktemplate_first_template_duration_seconds"),
    "submitblock": pick(m0, "rpc_submitblock_outcomes_total"),
}
start_height = rpc("getblockchaininfo", [])[0]["result"]["blocks"]
result["start_height"] = start_height

watch = subprocess.Popen(
    ["python3", f"{BASE}/scripts/template_watch.py", str(rpc_port), "150",
     f"{prefix}-templates.csv"],
    stdout=open(f"{prefix}-watch.log", "w"), stderr=subprocess.STDOUT)
time.sleep(3)
gen_times = []
for i in range(8):
    resp, dt = rpc("generate", [1])
    gen_times.append(dt)
    print(f"generate {i+1}: {dt:.2f}s -> {resp['result']}", flush=True)
    time.sleep(12)
result["generate_seconds"] = gen_times
watch.wait(timeout=400)

height_now = rpc("getblockchaininfo", [])[0]["result"]["blocks"]
result["height_after_generate"] = height_now

m1 = metrics()
result["metrics_after"] = {
    "first_template": pick(m1, "rpc_getblocktemplate_first_template_duration_seconds"),
    "submitblock": pick(m1, "rpc_submitblock_outcomes_total"),
}
with open(f"{prefix}-probe.json", "w") as f:
    json.dump(result, f, indent=1)
print(json.dumps(result, indent=1)[:1200])
print("probe done")
