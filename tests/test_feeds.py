import json
import hashlib
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch
from scripts import update_feeds as u

def snapshot(asn=21928, ipv4="8.0.0.0/12", ipv6="2607:fb90::/28"):
    end = u.now().replace(microsecond=0)
    start = end - timedelta(hours=1)
    def row(prefix, withdrawn=False):
        return {"prefix": prefix, "timelines": [{"starttime": start.isoformat(),
                "endtime": (end-timedelta(minutes=10) if withdrawn else end).isoformat()}]}
    return {"status": "ok", "status_code": 200, "data_call_name": "announced-prefixes",
            "data": {"resource": str(asn), "query_endtime": end.isoformat(),
                     "latest_time": end.isoformat(),
                     "prefixes": [row(ipv4), row(ipv6),
                                  row("9.0.0.0/12", True)]}}

def fixtures():
    v4 = "".join(f"8.8.8.{i}\n" for i in range(1, 21))
    v6 = "".join(f"2600:1234::{i:x}\n" for i in range(1, 21))
    return {u.RIPE: json.dumps(snapshot()),
            u.ripe_url(6167): json.dumps(snapshot(6167,"9.0.0.0/12","2607:fb80::/28")),
            u.ripe_url(22394): json.dumps(snapshot(22394,"9.0.0.0/13","2607:fb80::/29")),
            u.ripe_url(20057): json.dumps(snapshot(20057,"11.0.0.0/12","2600:1234::/32")),
            u.UPTIME: v4 + v6, u.UPTIME4: v4}

class FeedTest(unittest.TestCase):
    def test_public_cidr(self):
        self.assertEqual(str(u.network("8.8.8.8")), "8.8.8.8/32")
        self.assertEqual(str(u.network("2607:fb90::/28")), "2607:fb90::/28")

    def test_bad_addresses(self):
        for value in ("0.0.0.0/0", "::/0", "10.0.0.0/8", "100.64.0.0/10",
                      "127.0.0.1", "169.254.5.1", "192.0.2.1", "224.0.0.1",
                      "192.0.0.0/8", "fc00::/7", "::ffff:8.8.8.8", "2001:db8::/32",
                      "2002::/16", "fe80::1%eth0", "8.8.8.8/24", "8.0.0.0/255.0.0.0",
                      "example.com", "<html>", "8.8.8.8 # comment"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                u.network(value)

    def test_host_only(self):
        with self.assertRaises(u.FeedError):
            u.network("8.8.8.0/24", host_only=True)

    def test_aggregation_exact(self):
        self.assertEqual(u.render(u.normalize([u.network("8.8.8.0/25"),
                         u.network("8.8.8.128/25"), u.network("8.8.8.0/25")])),
                         "8.8.8.0/24\n")

    def test_ripe_withdrawn_excluded(self):
        r, _ = u.parse_ripe(json.dumps(snapshot()))
        self.assertEqual(u.render(r[4]), "8.0.0.0/12\n")

    def test_wrong_asn(self):
        j = snapshot(); j["data"]["resource"] = "123"
        with self.assertRaises(u.FeedError):
            u.parse_ripe(json.dumps(j))

    def test_stale_ripe(self):
        j = snapshot()
        with self.assertRaises(u.FeedError):
            u.parse_ripe(json.dumps(j), clock=u.now()+timedelta(days=2))

    def test_bad_timeline(self):
        j = snapshot(); j["data"]["prefixes"][0]["timelines"] = []
        with self.assertRaises(u.FeedError):
            u.parse_ripe(json.dumps(j))

    def test_missing_family(self):
        j = snapshot(); j["data"]["prefixes"] = j["data"]["prefixes"][:1]
        with self.assertRaises(u.FeedError):
            u.parse_ripe(json.dumps(j))

    def test_carrier_union_and_separation(self):
        result, snapshots = u.candidates(fixtures().__getitem__)
        self.assertEqual(set(result), set(u.NAMES))
        self.assertEqual(set(snapshots), {"AS21928", "AS6167", "AS22394", "AS20057"})
        self.assertEqual(u.render(result["verizon-ipv4.txt"]), "9.0.0.0/12\n")
        self.assertEqual(u.render(result["verizon-ipv6.txt"]), "2607:fb80::/28\n")
        self.assertEqual(u.render(result["att-ipv4.txt"]), "11.0.0.0/12\n")
        self.assertEqual(u.render(result["tmobile-ipv4.txt"]), "8.0.0.0/12\n")

    def test_wrong_new_carrier_asn_rejected(self):
        f = fixtures()
        f[u.ripe_url(20057)] = f[u.RIPE]
        with self.assertRaises(u.FeedError):
            u.candidates(f.__getitem__)

    def test_new_carrier_failure_retains_all_feeds(self):
        f = fixtures()
        with tempfile.TemporaryDirectory() as d, patch("builtins.print"):
            d = Path(d)
            u.update(d, bootstrap=True, fetcher=f.__getitem__)
            before = {p.name:p.read_bytes() for p in d.iterdir()}
            f[u.ripe_url(22394)] = "{}"
            with self.assertRaises(u.FeedError):
                u.update(d, fetcher=f.__getitem__)
            self.assertEqual(before, {p.name:p.read_bytes() for p in d.iterdir()})

    def test_monitor_exact_cidr_aggregation(self):
        f = fixtures()
        result, _ = u.candidates(f.__getitem__)
        for v in (4, 6):
            hosts = set(u.parse_text(f[u.UPTIME], hosts=True)[v])
            nets = result[f"uptimerobot-ipv{v}.txt"]
            self.assertLess(len(nets), len(hosts))
            self.assertEqual(u.coverage(nets), len(hosts))
            self.assertEqual(u.intersection(nets, sorted(hosts, key=lambda n: int(n.network_address))), len(hosts))
        # A gap between hosts must not be included in an aggregate.
        separated = [u.network("8.8.8.1"), u.network("8.8.8.3")]
        self.assertEqual(u.normalize(separated), separated)

    def test_ipv4_31_replaced_with_32s(self):
        pair = [u.network("216.144.248.28/31")]
        expected = [u.network("216.144.248.28/32"), u.network("216.144.248.29/32")]
        self.assertEqual(u.normalize(pair), expected)
        self.assertEqual(u.normalize(expected), expected)
        self.assertEqual(u.coverage(expected), u.coverage(pair))
        self.assertEqual(u.normalize([u.network("216.144.248.28/30")]),
                         [u.network("216.144.248.28/30")])
        self.assertEqual(u.normalize([u.network("2600:1234::/127")]),
                         [u.network("2600:1234::/127")])

    def test_monitor_upstream_broad_cidr_rejected(self):
        f = fixtures()
        f[u.UPTIME] += "8.8.9.0/24\n"
        with self.assertRaises(u.FeedError):
            u.candidates(f.__getitem__)

    def test_uptime_cross_check(self):
        f = fixtures(); f[u.UPTIME4] += "9.9.9.9\n"
        with self.assertRaises(u.FeedError):
            u.candidates(f.__getitem__)

    def test_empty_monitor_feed(self):
        f = fixtures(); f[u.UPTIME] = f[u.UPTIME4]
        with self.assertRaises(u.FeedError):
            u.candidates(f.__getitem__)

    def test_coverage_change(self):
        a = [u.network("8.0.0.0/12")]
        for p in ("9.0.0.0/12", "8.0.0.0/11", "8.0.0.0/13"):
            with self.subTest(p=p), self.assertRaises(u.FeedError):
                u.change("tmobile-ipv4.txt", a, [u.network(p)])
        result = u.change("tmobile-ipv4.txt", a, [u.network("9.0.0.0/12")], True)
        self.assertEqual(result["added_addresses"], str(2**20))

    def test_hard_limit_even_with_override(self):
        with self.assertRaises(u.FeedError):
            u.change("tmobile-ipv4.txt", [u.network("8.0.0.0/12")],
                     [u.network("8.0.0.0/5")], True)

    def test_ipv6_exact_integer_math(self):
        a = [u.network("2607:fb90::/28")]
        b = [u.network("2607:fb90::/29")]
        self.assertEqual(u.intersection(a,b), 2**99)
        with self.assertRaises(u.FeedError):
            u.change("tmobile-ipv6.txt", a, b)

    def test_missing_baseline_refused(self):
        with tempfile.TemporaryDirectory() as d, patch("builtins.print"):
            with self.assertRaises(FileNotFoundError):
                u.update(Path(d), fetcher=fixtures().__getitem__)
            self.assertEqual(list(Path(d).iterdir()), [])

    def test_last_known_good_and_dry_run(self):
        f = fixtures()
        with tempfile.TemporaryDirectory() as d, patch("builtins.print"):
            d = Path(d)
            u.update(d, bootstrap=True, fetcher=f.__getitem__)
            before = {p.name:p.read_bytes() for p in d.iterdir()}
            u.update(d, dry_run=True, fetcher=f.__getitem__)
            self.assertEqual(before, {p.name:p.read_bytes() for p in d.iterdir()})
            with self.assertRaises(u.FeedError):
                u.update(d, bootstrap=True, fetcher=f.__getitem__)
            bad = dict(f); bad[u.UPTIME] = "<html>error</html>"
            with self.assertRaises(ValueError):
                u.update(d, fetcher=bad.__getitem__)
            self.assertEqual(before, {p.name:p.read_bytes() for p in d.iterdir()})
            with self.assertRaises(OSError):
                u.update(d, fetcher=lambda _: (_ for _ in ()).throw(OSError("network")))
            self.assertEqual(before, {p.name:p.read_bytes() for p in d.iterdir()})

    def test_abnormal_change_retains_all_files(self):
        f = fixtures()
        with tempfile.TemporaryDirectory() as d, patch("builtins.print"):
            d = Path(d)
            u.update(d, bootstrap=True, fetcher=f.__getitem__)
            before = {p.name:p.read_bytes() for p in d.iterdir()}
            f[u.UPTIME4] = "".join(f"9.9.9.{i}\n" for i in range(1, 21))
            f[u.UPTIME] = f[u.UPTIME4] + "".join(f"2600:1234::{i:x}\n" for i in range(1,21))
            with self.assertRaises(u.FeedError):
                u.update(d, fetcher=f.__getitem__)
            self.assertEqual(before, {p.name:p.read_bytes() for p in d.iterdir()})

    def test_shipped_baseline(self):
        d = u.ROOT / "feeds"
        status = json.loads((d / "status.json").read_text())
        for name in u.NAMES:
            u.baseline(d / name, name)
            self.assertEqual(hashlib.sha256((d / name).read_bytes()).hexdigest(),
                             status["feeds"][name]["sha256"])

if __name__ == "__main__":
    unittest.main()
