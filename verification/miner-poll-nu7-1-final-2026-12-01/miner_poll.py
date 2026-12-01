"""Independent tally for the NU7.1 Miner Sentiment Poll (pilot).

Ballot (from the poll definition, hackmd.io/@upbqdn/nu7-1-miner-poll):
the ASCII string  zpoll:nu7-1:<a1><a2><a3><a4><a5>/  in the coinbase
script data, each <ai> in {1,2,3,-}, at least one answered, terminated
by /. First valid ballot in the script data counts. Window: heights
3591200..3629650 inclusive.

Sources: primary is the public lightwalletd service at zec.rocks:443
(zpop Source A, the same service the NU7 receipts are built from) -
the compact block gives the coinbase txid, GetTransaction gives the
raw coinbase transaction, and its first input carries the script.
Fallback is the Blockchair keyless raw block API (zpop Source B),
parsing the raw block bytes: 1487-byte header, then the first
transaction. Both routes were read against block 3,580,000 on
2026-11-20 and returned the identical 48-byte coinbase script.
"""
import json, re, sys, time, urllib.request

BC = "https://api.blockchair.com/zcash"
START, END = 3591200, 3629650
BALLOT = re.compile(rb"zpoll:nu7-1:([123-]{5})/")

class QuotaStop(Exception):
    pass

def bc_get(path, retries=4):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(BC + path, headers={"User-Agent": "zpop/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 402:
                raise QuotaStop(f"blockchair quota (402) at {path}")
            last = e; time.sleep(3 * (i + 1))
        except Exception as e:
            last = e; time.sleep(3 * (i + 1))
    raise RuntimeError(f"blockchair {path} failed: {last}")

def varint(b, i):
    x = b[i]
    if x < 0xfd: return x, i + 1
    if x == 0xfd: return int.from_bytes(b[i+1:i+3], "little"), i + 3
    if x == 0xfe: return int.from_bytes(b[i+1:i+5], "little"), i + 5
    return int.from_bytes(b[i+1:i+9], "little"), i + 9

def coinbase_script(raw):
    if isinstance(raw, list):
        b = bytes(raw)
    elif isinstance(raw, str):
        try: b = bytes.fromhex(raw)
        except ValueError: b = raw.encode("latin-1")
    else:
        b = raw
    i = 1487  # 140-byte header + 3-byte length + 1344-byte Equihash solution
    ntx, i = varint(b, i)
    hdr = int.from_bytes(b[i:i+4], "little"); i += 4
    version = hdr & 0x7fffffff
    i += 4
    if version >= 5: i += 12
    nvin, i = varint(b, i)
    i += 36
    slen, i = varint(b, i)
    return b[i:i+slen]

def ballot_of_bc(height):
    d = bc_get(f"/raw/block/{height}")
    data = d["data"]
    entry = data[0] if isinstance(data, list) else data[str(height)]
    raw = entry["raw_block"]
    s = coinbase_script(raw)
    m = BALLOT.search(s)
    if not m: return None, s, None
    answers = m.group(1).decode()
    if all(c == "-" for c in answers): return None, s, None
    return answers, s, None


# ---- lightwalletd route (primary) ----
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_LWD = None

def _lwd():
    global _LWD
    if _LWD is None:
        from zpop.chain import Lightwalletd
        _LWD = Lightwalletd()
    return _LWD

def coinbase_script_from_tx(raw):
    i = 0
    hdr = int.from_bytes(raw[i:i+4], "little"); i += 4
    version = hdr & 0x7fffffff
    if hdr >> 31: i += 4
    if version >= 5: i += 12
    nvin, i = varint(raw, i)
    i += 36
    slen, i = varint(raw, i)
    return raw[i:i+slen]


STREAM_SCRIPT_HEX = "a914c20cd5bdf7964ca61764db66bc2531b1792a084d87"

def producer_of(blk):
    from zpop.chain import coinbase_facts
    outs = coinbase_facts(blk)
    best = None
    for o in outs:
        if o["script_hex"] == STREAM_SCRIPT_HEX:
            continue
        if best is None or o["value"] > best["value"]:
            best = o
    return best["address"] if best else None

def ballot_of_lwd(height):
    lwd = _lwd()
    blk = lwd.block(height)
    txid_display = blk.vtx[0].txid[::-1].hex()
    raw = lwd.transaction(txid_display).data
    s = coinbase_script_from_tx(raw)
    m = BALLOT.search(s)
    if not m: return None, s, None
    answers = m.group(1).decode()
    if all(c == "-" for c in answers): return None, s, None
    return answers, s, producer_of(blk)

def ballot_of(height):
    try:
        return ballot_of_lwd(height)
    except QuotaStop:
        raise
    except Exception:
        return ballot_of_bc(height)

# ---- incremental tally mode ----
import os
STATE = os.path.expanduser("~/zpop-run/poll-tally-state.json")

def chain_state():
    try:
        tip, _ = _lwd().tip()
        return tip
    except Exception:
        d = bc_get("/stats")
        return d["data"]["best_block_height"]

def tally_run():
    if os.path.exists(STATE):
        st = json.load(open(STATE))
    else:
        st = {"next": START, "counts": {str(q): {"1": 0, "2": 0, "3": 0} for q in range(1, 6)},
              "ballot_blocks": 0, "ballots": []}
    try:
        tip = chain_state()
    except Exception:
        try:
            d = bc_get(f"/raw/block/{st['next']}")
            tip = d.get("context", {}).get("state", st["next"])
        except Exception:
            tip = st["next"] - 1
    hi = min(END, tip)
    scanned = 0
    new_ballots = 0
    h = st["next"]
    while h <= hi:
        try:
            a, s, prod = ballot_of(h)
        except QuotaStop:
            print(f"quota stop at height {h}; state saved, will resume next run")
            break
        scanned += 1
        time.sleep(0.1)
        if a:
            new_ballots += 1
            st["ballot_blocks"] += 1
            st["ballots"].append({"height": h, "answers": a, "producer": prod})
            for q, ch in enumerate(a, start=1):
                if ch in "123":
                    st["counts"][str(q)][ch] += 1
        h += 1
        if scanned % 200 == 0:
            st["next"] = h
            json.dump(st, open(STATE, "w"), indent=1)
    st["next"] = h
    json.dump(st, open(STATE, "w"), indent=1)
    print(f"scanned_to={h-1} new_ballots={new_ballots} total_ballot_blocks={st['ballot_blocks']}")
    for q in range(1, 6):
        c = st["counts"][str(q)]
        print(f"Q{q}: support={c['1']} oppose={c['2']} abstain={c['3']}")
    if h > END:
        print("WINDOW COMPLETE")


if __name__ == "__main__":
    if sys.argv[1] == "tally":
        tally_run()
        sys.exit(0)
    lo, hi = int(sys.argv[1]), int(sys.argv[2])
    found = 0
    for h in range(lo, hi + 1):
        a, s, prod = ballot_of(h)
        if a:
            found += 1
            print(h, "BALLOT", a, "producer:", prod, flush=True)
        if (h - lo) % 50 == 49:
            print(f"..{h}", flush=True)
    print(f"scanned {hi-lo+1} blocks, ballots found: {found}")
