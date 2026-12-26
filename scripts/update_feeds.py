#!/usr/bin/env python3
"""Build native pfSense allowlists; only publish after all feeds validate."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import ipaddress as ip
import json
from pathlib import Path
import sys
import tempfile
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CARRIERS = {"tmobile": (21928,), "verizon": (6167, 22394), "att": (20057,)}
def ripe_url(asn):
    return f"https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS{asn}"

RIPE = ripe_url(21928)  # Retained for compatibility with the original tests.
RIPE_SOURCES = [ripe_url(asn) for asns in CARRIERS.values() for asn in asns]
UPTIME = "https://cdn.uptimerobot.com/api/IPv4andIPv6.txt"
UPTIME4 = "https://cdn.uptimerobot.com/api/IPv4.txt"
MAX_BYTES = 2_000_000
NAMES = tuple(f"{p}-ipv{v}.txt" for p in (*CARRIERS, "uptimerobot") for v in (4, 6))
# Conservative explicit special-use exclusions, including networks that could
# otherwise contain non-global addresses despite both endpoints being global.
DENY = {
    4: tuple(map(ip.ip_network, (
        "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
        "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24",
        "192.88.99.0/24", "192.168.0.0/16", "198.18.0.0/15",
        "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/3",
    ))),
    6: tuple(map(ip.ip_network, ("2001::/23", "2001:db8::/32", "2002::/16", "3fff::/20"))),
}
GLOBAL6 = ip.ip_network("2000::/3")
# Hard limits independent of the baseline, deliberately conservative.
CAPS = {"tmobile-ipv4.txt": 2**25, "tmobile-ipv6.txt": 2**104,
        "verizon-ipv4.txt": 2**26, "verizon-ipv6.txt": 2**103,
        "att-ipv4.txt": 2**23, "att-ipv6.txt": 2**100,
        "uptimerobot-ipv4.txt": 5000, "uptimerobot-ipv6.txt": 5000}
MINIMUM = {"tmobile-ipv4.txt": 2**18, "tmobile-ipv6.txt": 2**64,
           "verizon-ipv4.txt": 2**18, "verizon-ipv6.txt": 2**64,
           "att-ipv4.txt": 2**18, "att-ipv6.txt": 2**64,
           "uptimerobot-ipv4.txt": 10, "uptimerobot-ipv6.txt": 10}

class FeedError(ValueError):
    pass

def now():
    return datetime.now(timezone.utc)

def timestamp(value):
    if not isinstance(value, str):
        raise FeedError("Invalid timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

def fetch(url):
    for attempt in range(3):
        try:
            req = Request(url, headers={"User-Agent": "pfsense-vpn-allowlists/1.0"})
            with urlopen(req, timeout=30) as response:
                if response.geturl() != url:
                    raise FeedError("Unexpected redirect: " + response.geturl())
                if response.status != 200:
                    raise FeedError(f"Unexpected HTTP status: {response.status}")
                raw = response.read(MAX_BYTES + 1)
            if not raw or len(raw) > MAX_BYTES:
                raise FeedError("Empty or oversized response")
            return raw.decode("utf-8", errors="strict")
        except Exception as exc:
            if attempt == 2:
                raise FeedError(f"Download failed: {url}: {exc}") from exc
            time.sleep(2 ** attempt)

def network(token, *, host_only=False):
    if not isinstance(token, str) or not token or "%" in token or token != token.strip():
        raise FeedError(f"Invalid IP token: {token!r}")
    if "/" in token and not token.rsplit("/", 1)[-1].isascii():
        raise FeedError("Invalid prefix length")
    if "/" in token and not token.rsplit("/", 1)[-1].isdigit():
        raise FeedError("CIDR requires numeric prefix length")
    n = ip.ip_network(token, strict=True)
    if host_only and n.prefixlen != n.max_prefixlen:
        raise FeedError(f"Monitoring feed included a non-host network: {n}")
    if (not n.network_address.is_global or not n.broadcast_address.is_global
        or any(n.overlaps(b) for b in DENY[n.version])
        or (n.version == 6 and not n.subnet_of(GLOBAL6))):
        raise FeedError(f"Non-public or special-use address: {n}")
    return n

def normalize(items):
    unique = sorted(set(items), key=lambda n: (int(n.network_address), n.prefixlen))
    if not unique:
        raise FeedError("Empty address family")
    # Preserve larger exact aggregates, but express a standalone IPv4
    # two-address /31 as two /32s for clearer firewall review.
    result = []
    for n in ip.collapse_addresses(unique):
        if n.version == 4 and n.prefixlen == 31:
            result.extend(n.subnets(new_prefix=32))
        else:
            result.append(n)
    return result

def parse_ripe(raw, clock=None, *, asn=21928):
    j = json.loads(raw)
    if j.get("status") != "ok" or j.get("status_code") != 200 or j.get("data_call_name") != "announced-prefixes":
        raise FeedError("RIPEstat returned an unsuccessful or unexpected result")
    d = j["data"]
    if str(d["resource"]).upper() not in (str(asn), f"AS{asn}"):
        raise FeedError("Incorrect ASN")
    end = timestamp(d["query_endtime"])
    latest = timestamp(d["latest_time"])
    clock = clock or now()
    if not (clock - timedelta(hours=36) <= end <= clock + timedelta(minutes=10)) or latest < end:
        raise FeedError("Stale or inconsistent RIPEstat snapshot")
    rows = d["prefixes"]
    if not isinstance(rows, list) or not rows or len(rows) > 20000:
        raise FeedError("Invalid RIPEstat prefix count")
    out = {4: [], 6: []}
    for row in rows:
        n = network(row["prefix"])
        if "/" not in row["prefix"]:
            raise FeedError("Expected a BGP CIDR")
        # Default query covers two weeks. Include only routes visible at the
        # latest query endpoint, not routes withdrawn earlier in the window.
        timelines = row["timelines"]
        if not isinstance(timelines, list) or not timelines:
            raise FeedError("Missing RIPEstat timeline")
        active = False
        for t in timelines:
            a, b = timestamp(t["starttime"]), timestamp(t["endtime"])
            if a > b or b > end:
                raise FeedError("Invalid RIPEstat timeline")
            active |= a <= end <= b
        if active:
            out[n.version].append(n)
    return {v: normalize(nets) for v, nets in out.items()}, end.isoformat()

def parse_text(raw, *, hosts=False):
    out = {4: [], 6: []}
    for line in raw.splitlines():
        token = line.strip()
        if not token:
            continue
        # Reject HTML, arbitrary comments, domain names, ranges and garbage.
        n = network(token, host_only=hosts)
        out[n.version].append(n)
    return out

def coverage(nets):
    return sum(n.num_addresses for n in nets)

def intersection(a, b):
    # Inputs are sorted, disjoint, same-family intervals. O(n+m), no expansion.
    i = j = total = 0
    while i < len(a) and j < len(b):
        lo = max(int(a[i].network_address), int(b[j].network_address))
        ae, be = int(a[i].broadcast_address), int(b[j].broadcast_address)
        hi = min(ae, be)
        total += max(0, hi - lo + 1)
        if ae <= be:
            i += 1
        if be <= ae:
            j += 1
    return total

def validate_bounds(name, nets):
    if not MINIMUM[name] <= coverage(nets) <= CAPS[name] or len(nets) > 20000:
        raise FeedError(f"{name}: outside absolute coverage limits")

def change(name, old, new, approve=False):
    validate_bounds(name, new)
    if not old:
        raise FeedError(f"{name}: no last-known-good baseline")
    old_size, new_size = coverage(old), coverage(new)
    common = intersection(old, new)
    added, removed = new_size-common, old_size-common
    # Reject large net increases, decreases AND equal-sized replacements.
    # For monitoring hosts allow up to 20%; carrier address space up to 10%.
    pct = 20 if name.startswith("uptimerobot") else 10
    summary = {"entries": len(new), "addresses": str(new_size),
               "added_addresses": str(added), "removed_addresses": str(removed)}
    if not approve and (added * 100 > old_size * pct or removed * 100 > old_size * pct):
        raise FeedError(f"{name}: abnormal coverage change (> {pct}% of baseline): {summary}")
    return summary

def render(nets):
    return "".join(str(n) + "\n" for n in nets)

def baseline(path, name):
    version = int(name[-5])
    # Published monitoring feeds may contain exact aggregates; upstream
    # monitoring responses are still parsed with hosts=True in candidates().
    parsed = parse_text(path.read_text(encoding="utf-8"))
    if parsed[10-version]:
        raise FeedError(f"{name}: wrong address family")
    nets = normalize(parsed[version])
    validate_bounds(name, nets)
    return nets

def candidates(fetcher=fetch):
    result = {}
    snapshots = {}
    for carrier, asns in CARRIERS.items():
        merged = {4: [], 6: []}
        for asn in asns:
            observed, snapshot = parse_ripe(fetcher(ripe_url(asn)), asn=asn)
            snapshots[f"AS{asn}"] = snapshot
            for v in (4, 6):
                merged[v].extend(observed[v])
        # A union, never a sum: overlapping origins must not double count.
        for v in (4, 6):
            result[f"{carrier}-ipv{v}.txt"] = normalize(merged[v])
    combined = parse_text(fetcher(UPTIME), hosts=True)
    v4only = parse_text(fetcher(UPTIME4), hosts=True)
    if v4only[6] or set(v4only[4]) != set(combined[4]):
        raise FeedError("UptimeRobot IPv4 and combined feeds disagree")
    for v in (4, 6):
        result[f"uptimerobot-ipv{v}.txt"] = normalize(combined[v])
    return result, snapshots

def update(directory, *, dry_run=False, approve=False, bootstrap=False, fetcher=fetch):
    incoming, snapshots = candidates(fetcher)
    reports, outputs = {}, {}
    directory = Path(directory)
    paths = [directory / n for n in NAMES]
    if bootstrap and any(p.exists() for p in paths):
        raise FeedError("Bootstrap refused: baseline already exists")
    for name in NAMES:
        new = incoming[name]
        validate_bounds(name, new)
        if bootstrap:
            reports[name] = {"entries": len(new), "addresses": str(coverage(new)),
                             "added_addresses": str(coverage(new)), "removed_addresses": "0"}
        else:
            reports[name] = change(name, baseline(directory / name, name), new, approve)
        outputs[name] = render(new)
        reports[name]["sha256"] = hashlib.sha256(outputs[name].encode()).hexdigest()
    record = {"last_success_utc": now().isoformat(timespec="seconds"),
              "ripe_snapshot_utc": snapshots["AS21928"],  # Original compatibility field.
              "ripe_snapshots_utc": snapshots, "carrier_asns": CARRIERS,
              "sources": [*RIPE_SOURCES, UPTIME, UPTIME4],
              "feeds": reports}
    print(json.dumps(record, indent=2))
    if dry_run:
        return record
    # All downloads and validations completed before staging any changes.
    # Git publishes all eight lists plus status together as one commit.
    directory.mkdir(parents=True, exist_ok=True)
    outputs["status.json"] = json.dumps(record, indent=2) + "\n"
    with tempfile.TemporaryDirectory(dir=directory) as td:
        for name, content in outputs.items():
            (Path(td) / name).write_text(content, encoding="utf-8")
        for name in outputs:
            (Path(td) / name).replace(directory / name)
    return record

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--approve-large-change", action="store_true",
                   help="Local operator review only; bypass percentage checks, not absolute limits")
    p.add_argument("--bootstrap", action="store_true", help="Only for an empty feeds directory")
    p.add_argument("--directory", type=Path, default=ROOT / "feeds")
    a = p.parse_args()
    try:
        update(a.directory, dry_run=a.dry_run, approve=a.approve_large_change, bootstrap=a.bootstrap)
    except Exception as exc:
        print(f"Feed update refused: {exc}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
