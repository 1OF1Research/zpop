#!/usr/bin/env python3
"""submit_probe.py <rpc_port> <metrics_port> <height> <out_json>
Resubmission probe: fetch an already-committed block by hash, call
submitblock with it (timed), and record the node's response plus the
rpc_submitblock_outcomes_total counters before and after.
"""
import json, sys, time, urllib.request

rpc_port, met_port, height, out = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]

def rpc(method, params, timeout=60):
    body = json.dumps({"jsonrpc": "2.0", "id": "s", "method": method,
                       "params": params}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{rpc_port}/", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        resp = json.loads(r.read())
    return resp, time.time() - t0

def outcomes():
    with urllib.request.urlopen(f"http://127.0.0.1:{met_port}/metrics",
                                timeout=10) as r:
        text = r.read().decode()
    return {l.rsplit(" ", 1)[0]: float(l.rsplit(" ", 1)[1])
            for l in text.splitlines()
            if l.startswith("rpc_submitblock_outcomes_total")}

rec = {"probe_height": height}
h = rpc("getblockhash", [height])[0]["result"]
rec["block_hash"] = h
raw = rpc("getblock", [h, 0])[0]["result"]
rec["submitblock_outcomes_before"] = outcomes()
resp, dt = rpc("submitblock", [raw])
rec["submitblock_seconds"] = dt
rec["submitblock_response"] = resp
rec["submitblock_outcomes_after"] = outcomes()
with open(out, "w") as f:
    json.dump(rec, f, indent=1)
print(json.dumps(rec, indent=1))
