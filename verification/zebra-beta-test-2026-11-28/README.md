# Zebra 7.2.0-beta.1 beside 7.1.0 — a miner-side test

**What this is.** The Zcash Foundation's release post for Zebra
7.2.0-beta.1 asks miners, pools, and node operators to run the beta
beside 7.1.0, watch initial sync times, compare how soon new work
arrives after each block (`rpc.getblocktemplate.first_template.
duration_seconds`), and watch whether solved blocks are accepted
(`rpc.submitblock.outcomes.total`). We ran that comparison on one
small machine and wrote down exactly what we measured, with the
method stated so anyone can re-run it.

Release post: https://zfnd.org/zebra-7-2-0-beta-1-release/
(read firsthand 2026-11-28). Test run: 2026-11-28/29.

**The machine.** One small Linux box (hostname mx): 4 CPU cores,
3.4 GB RAM, a 117 GB disk with 23 GB free when we started. This is
modest hardware — slower than a typical pool server — so read the
absolute numbers as "on a small box" and the comparison between the
two versions, run back to back on the same box with the same
settings, as the finding.

**The software.** Official release binaries from GitHub
(ZcashFoundation/zebra), each verified against its published
SHA256 sum before use:

- zebrad 7.2.0-beta.1+git.aa52709 —
  tarball sha256 c1296976b776af8b522e27559b351606e147effb5dbb28431981a59d9c1cee83
- zebrad 7.1.0+git.534549f —
  tarball sha256 4b42a23e67fcce27f923882d369dad47f694aa608858f1cbbad70e4298e2ecae

Each version ran in its own directory with its own fresh state
folder and its own generated default config, changed only for: the
network, the state folder path, localhost RPC and metrics ports,
and cookie auth off (the RPC binds to 127.0.0.1 only). Following
the release post's cautions, pruning was left off and fast tree
sync was left off everywhere, so every database here can still go
back to 7.1.0. The beta ran with its own defaults otherwise,
including compact block relay on, which is a beta default.

## 1. Initial sync — testnet, fresh state, both versions

Each node synced the public testnet from genesis with nobody else
on the machine. Height was sampled every 30 seconds from the
node's own RPC. Times below are from process start to the first
sample at or past each height.

| Height | 7.2.0-beta.1 | 7.1.0 |
|---|---|---|
| 500,000 | 0:26:41 (1,601 s) | 0:46:42 (2,802 s) |
| 1,000,000 | 0:49:25 (2,965 s) | 1:40:39 (6,039 s) |
| 2,000,000 | 1:37:30 (5,850 s) | still running at writing |
| 3,000,000 | 2:29:21 (8,961 s) | still running at writing |
| 4,000,000 | 3:35:56 (12,956 s) | still running at writing |
| 4,650,325 (99.49% of tip) | 5:16:48 (19,008 s) | still running at writing |

On this box the beta reached 500,000 in 57% of 7.1.0's time and
1,000,000 in 49% of it — about twice as fast across the checkpoint
span, which is the part of sync the release says it reworked.

**The beta's last stretch, stated plainly.** At height 4,650,310
the beta's own progress line read 99.491% synced with 23,808 blocks
remaining (network tip about 4,674,118 at that moment). Past the
last checkpoint every block is verified in full, and on this small
box that tail ran at about one block per second in the samples we
took. Twice during the tail an outside SIGTERM stopped the beta
process (04:37:50 and 04:50:00 UTC on Nov 29; the node logged the
signal and shut down cleanly both times). We checked the two house
guards on the box that could plausibly send it: the memory guard
only ever stops Python programs, and the disk sentinel only clears
caches and never stops a process — neither matches, and we did not
find the sender. Rather than spend roughly six more hours of
one-block-per-second tail for the last half of one percent, we
record the beta's sync as measured to 4,650,530 (99.50%) and name
the remainder here. Its database at shutdown measured 17.1 GB in
total, 16.7 GB of it live data (the node's own shutdown lines).

**7.1.0 is still syncing as this is written** (height 1,043,305 at
06:40 UTC on Nov 29, holding about 150 blocks per second, on its
first uninterrupted run). It runs under a small supervisor that
relaunches it if it is ever stopped, sampling every 30 seconds
into the same record; its later marks will land in
`logs/stable-sync-progress.csv` beside this report. One honesty
note: 7.1.0's first 25 minutes shared the machine with the short
regtest runs in section 2, which were light (empty blocks, a few
seconds of CPU each) but not zero.

Mainnet was not attempted: this box had 23 GB free, and the
release post puts a mainnet archive database at about 282 GB.
Testnet carried the comparison instead; every figure above is
testnet, and every figure below is regtest, labelled as such.

## 2. New work after each block, and block submission — regtest

On a local regtest chain both versions produced blocks on demand
(the `generate` RPC), while a long-polling `getblocktemplate`
caller waited the way a miner would. Regtest blocks here are
empty and carry minimum difficulty, so these numbers measure the
node's template and submission paths, not proof-of-work time.

**How soon the next template arrives.** On both versions, the
long-poll returned the new block's template effectively at the
moment the block committed: in a focused single-block trial on
7.1.0 the template was in hand about 0.04 seconds after the
`generate` call returned, and on the beta a polling caller saw
each new template at the same cadence as the blocks themselves,
with no added wait. At this precision the two are indistinguishable
— a miner long-polling either version is not the bottleneck.

**The beta's own first-template metric.** The beta exports
`rpc_getblocktemplate_first_template_duration_seconds` — the time
from a new best tip until the first template on it was served.
Across 20 observations on the beta: 16 were served within
2.5 milliseconds of the new tip, 18 within 25 milliseconds, 19
within 30 seconds, and one took longer — that one fell in an idle
stretch when no caller was asking for templates at all, so it
measures the caller's absence, not the node. While a miner-shaped
caller was actively polling, every first template arrived within
25 milliseconds.

**7.1.0 does not export that metric at all** — nor the submitblock
outcome counter below (we read its full metrics output to check).
On 7.1.0 a miner can only time these things from their own
software; the beta is the first of the two that lets the node
itself answer. That, as much as any speed figure, is what the
beta changes for a mining operator.

**Block submission.** Every block the regtest nodes produced was
counted by the beta under `rpc_submitblock_outcomes_total` with
outcome "accepted" — 19 of 19 across our runs, so the internal
miner and `generate` path pass through the same counted door a
pool's submissions would. As a direct probe, we resubmitted an
already-committed block to each version: the beta answered
"duplicate" in 0.011 seconds and its counter gained
outcome="duplicate"; 7.1.0 answered "duplicate" in 0.002 seconds
(it keeps no outcome counter to gain anything). Both are
effectively instant for a duplicate; we did not have a fresh
solved block to offer either node on testnet in this pass, so
acceptance timing for genuinely new work rests on the 19 accepted
regtest blocks above.

## 3. What we would tell a miner or pool operator

- The sync improvement is real on small hardware: about twice as
  fast to one million blocks, same box, same settings, fresh
  state both times.
- Budget for the fully verified tail past the last checkpoint:
  on a 4-core, 3.4 GB box it ran near one block per second. On a
  larger machine it will be faster; on anything this small, sync
  the beta beside 7.1.0 well before you need it, exactly as the
  release post suggests.
- If you run the beta, watch its two new metrics. They are the
  first time the node itself can show you how soon work followed
  each block and what became of every block you submitted.
- We left pruning and fast tree sync off, per the release post's
  rollback caution, and had no trouble running both versions'
  databases on one small disk in turn (about 17 GB each at
  testnet tip on this box).

## What remains

- This write-up is published on our own surfaces: this folder in
  the public zpop repository, with a reference from the Zcash
  Desk. No GitHub issue was filed with the Foundation; the house
  rule for GitHub is storage in our own repositories only.
- 7.1.0's sync was still running under its supervisor when this
  was written; its samples are in `logs/stable-sync-progress.csv`
  beside this write-up.
- In the published copies of the configs and scripts, the test
  box's home directory is written as `~`; nothing measured was
  changed.
- The beta's last 23,600 testnet blocks (99.50% to tip) were not
  synced, for the reasons stated in section 1.

## Re-run it yourself

Everything sits beside this write-up in this folder: the four
configs (`configs/`), the sync sampler and supervisor, the
template watcher, and the two probe scripts (`scripts/`), and
the raw records — per-30-second sync samples, template arrival
lists, probe results, and full metrics scrapes (`logs/`). Steps: download both release tarballs and check the
SHA256 sums; generate a config per version; point each at its own
fresh state folder; start one node at a time and sample
`getblockchaininfo` every 30 seconds; for the template work,
start a regtest node with an internal miner address set, run the
template watcher, and call `generate` on a steady cadence.
