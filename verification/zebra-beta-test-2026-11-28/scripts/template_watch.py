#!/usr/bin/env python3
"""template_watch.py <rpc_port> <seconds> <out_csv>
Long-poll getblocktemplate against a local zebrad. For every new
template height, record: wall-clock arrival epoch, the template's
own curtime, height, and how long the long-poll waited.
"""
import json, sys, time, urllib.request

port = int(sys.argv[1])
duration = float(sys.argv[2])
out_path = sys.argv[3]

def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": "w", "method": method,
                       "params": params}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())["result"]

out = open(out_path, "a")
out.write("arrival_epoch,height,template_curtime,wait_seconds\n")
out.flush()
end = time.time() + duration
longpollid = None
last_height = None
while time.time() < end:
    params = [{"capabilities": ["proposal"]}]
    if longpollid:
        params = [{"longpollid": longpollid,
                   "capabilities": ["proposal"]}]
    t0 = time.time()
    try:
        tpl = rpc("getblocktemplate", params)
    except Exception as e:
        print(f"rpc error: {e}", flush=True)
        time.sleep(2)
        continue
    t1 = time.time()
    longpollid = tpl.get("longpollid")
    h = tpl.get("height")
    if h != last_height:
        out.write(f"{t1:.3f},{h},{tpl.get('curtime')},{t1-t0:.3f}\n")
        out.flush()
        print(f"template height {h} arrived {t1:.3f} wait {t1-t0:.2f}s",
              flush=True)
        last_height = h
out.close()
print("watch done")
