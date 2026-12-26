# pfsense-vpn-allowlists

**Already using this repository? Follow the [step-by-step pfSense setup guide](PFSENSE-SETUP.md) for live feed URLs, WAN rule examples, monitoring, and verification.**

Native pfSense URL Table allowlists for inbound OpenVPN connections from T-Mobile USA (AS21928), Verizon Wireless-associated networks (AS6167 and AS22394), AT&T Mobility (AS20057) and UptimeRobot monitoring nodes. No pfBlockerNG, additional firewall packages, custom pfSense scripts, or additional containers required.

**Start here:** The eight initial feeds are populated with actual validated source data retrieved December 26, 2026. Run the workflow successfully before using the URLs. This repository is published at https://github.com/crash101g/pfsense-vpn-allowlists. No changes have been made to a pfSense firewall.

## 1. Publish a separate copy (optional)

1. Extract the ZIP, including the hidden `.github` folder.
2. Create an **empty public** GitHub repository called `pfsense-vpn-allowlists`. Do not initialize it with a README, license, or gitignore if using the commands below.
3. From the extracted folder, with Git installed and authenticated (GitHub CLI, SSH, or credential manager):

   ```bash
   git init -b main
   git add .
   git commit -m "Initialize validated VPN allowlists"
   git remote add origin https://github.com/crash101g/pfsense-vpn-allowlists.git
   git push -u origin main
   ```

   For a separate copy, substitute your own GitHub username. Alternatively use GitHub Desktop with the extracted folder; ensure hidden workflow files are included.
4. In the repository, check **Settings > Actions > General**. Enable Actions and allow the official checkout action. The update job explicitly requests `contents: write`; the notification job requests only `issues: write`. No personal access token or extra secrets should be necessary. Organization restrictions or branch protection can prevent the write: do not weaken an organization-wide security policy; use a separately governed publishing branch/repository if needed. This version publishes to the default branch.
5. In **Settings > General**, ensure Issues are enabled for incident creation. In your personal GitHub **Settings > Notifications**, enable Actions workflow notifications (failed workflows only, if desired, with email/web selected). Watch the repo for issues or subscribe to incident issues. No external notification provider is configured.
6. In **Actions > Update VPN allowlists > Run workflow**, select the default branch and run it. Verify a green run, eight valid feed files, and a current UTC timestamp in `feeds/status.json`. If imported as a fork, enable scheduled workflows explicitly.
7. Open the raw URLs below. Confirm HTTP 200 and plain public CIDRs, one per line; not HTML, login prompts, empty files or error pages.

Never commit home WAN IPs, personal DDNS hostnames, OpenVPN client configs or certificates, pfSense backups, UptimeRobot API credentials or other private information. Public feeds intentionally contain only publicly documented network information. Use MFA on your GitHub account; restrict repository write collaborators; review changes to the workflow, script, and feeds. Any party able to alter the published branch can modify your firewall's allowlist.

## 2. Native pfSense configuration

Make changes from a trusted local LAN connection, with your existing Tailscale LXC available as a separate recovery path. Back up pfSense via **Diagnostics > Backup & Restore**. This does not change your Tailscale or NordVPN configuration.

If replacing an earlier four-feed ZIP, copy the updated script, tests, workflow files, README and all eight feed files plus status.json together into the repository, then commit the revision. The new carrier baselines are included; an old four-feed checkout cannot run the new script until they are installed. Existing alias URLs and the daily schedule remain unchanged.

### Create aliases

In **Firewall > Aliases > URLs > Add**, select **URL Table (IPs)** (not ordinary URL (IPs)). Set the refresh period to **1 day**. Save and Apply Changes.

Replace YOUR_USERNAME and main if your default branch is different:

| Alias name | URL |
|---|---|
| TMOBILE_IPV4 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/tmobile-ipv4.txt` |
| VERIZON_IPV4 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/verizon-ipv4.txt` |
| ATT_IPV4 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/att-ipv4.txt` |
| UPTIMEROBOT_IPV4 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/uptimerobot-ipv4.txt` |
| TMOBILE_IPV6 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/tmobile-ipv6.txt` |
| VERIZON_IPV6 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/verizon-ipv6.txt` |
| ATT_IPV6 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/att-ipv6.txt` |
| UPTIMEROBOT_IPV6 | `https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/uptimerobot-ipv6.txt` |

The Verizon and AT&T aliases are optional: only use them in pass rules if you want those carrier networks to reach OpenVPN. Adding a public feed or alias alone does not change firewall access. Enabling either carrier expands the trusted source IP coverage; keep the minimum required for your devices.

Only create IPv6 aliases/use rules if OpenVPN is reachable by IPv6. Otherwise ensure there is no unrestricted IPv6 listener/rule. A GitHub public repository is necessary for easy unauthenticated raw URLs; private raw URLs will not work without additional infrastructure. Do not put access tokens in alias URLs.

At **System > Advanced > Firewall & NAT**, ensure **Verify HTTPS certificates when downloading alias URLs** (Check Certificate of Alias URLs) is enabled. Check system time and DNS. The feature verifies the download's TLS connection, not the provenance of the IP data.

At **Diagnostics > Tables**, inspect the aliases before applying firewall restrictions. Confirm non-empty tables containing reasonable CIDRs. The starting lists have 19 aggregated T-Mobile IPv4 CIDRs, 4 aggregated IPv6 CIDRs, 71 Verizon IPv4 CIDRs and 5 IPv6 CIDRs, 122 AT&T IPv4 CIDRs and 30 IPv6 CIDRs, 103 UptimeRobot IPv4 CIDRs (covering 103 hosts) and 103 IPv6 CIDRs (covering 103 hosts). Counts can change.

### Scope WAN rules to OpenVPN only

At **VPN > OpenVPN > Servers**, determine the listener port, transport protocol, address family, and bound interface. UDP/1194 and custom TCP/53 are examples only. Do not change the listener or authentication just for this project. For an existing TCP/53 listener, set the WAN pass and optional block rules to TCP with destination port 53, source port Any and the actual listener address. Use a UptimeRobot Port (TCP) monitor on port 53, not a DNS monitor. Check for DNS Resolver/Forwarder conflicts on the same WAN address and preserve LAN DNS; do not open UDP/53 or expose a DNS resolver. A nonstandard port is not an authentication control. See the [custom TCP/53 example and precautions](PFSENSE-SETUP.md#custom-openvpn-listener-example-tcp53).

Under **Firewall > Rules > WAN**, create these rules (top to bottom), before broader matching passes. Use actual listener port, protocol, and destination (usually WAN address; use the appropriate virtual IP if applicable).

| Order | Action | Address family | Source | Dest. | Dest. port | Log |
|---|---|---|---|---|---|---|
| 1 | Pass | IPv4 | TMOBILE_IPV4 | WAN address | OpenVPN port | Optional |
| 2 (optional) | Pass | IPv4 | VERIZON_IPV4 | WAN address | OpenVPN port | Optional |
| 3 (optional) | Pass | IPv4 | ATT_IPV4 | WAN address | OpenVPN port | Optional |
| 4 | Pass | IPv4 | UPTIMEROBOT_IPV4 | WAN address | OpenVPN port | Initially yes |
| 5 | Block | IPv4 | Any | WAN address | OpenVPN port | Yes |

Source port is **Any** for each rule. Set every rule to the same TCP or UDP transport as the corresponding listener. The optional explicit block produces predictable logging; pfSense default deny is sufficient if no other rule would pass that traffic. If IPv6 is enabled, create equivalent IPv6 rules using the IPv6 aliases, IPv6 WAN address and appropriate listener. For multiple WAN/listeners repeat for each as needed.

Disable the existing unrestricted OpenVPN allow rule only after confirming the new tables are populated. Inspect floating quick rules, interface groups, NAT/linked pass rules, other WAN rules and IPv6 paths for bypasses. Apply changes. Existing states can survive rule changes; at **Diagnostics > States**, remove only relevant OpenVPN states if necessary (this disconnects active clients). Avoid resetting all states. Existing tunnel-side OpenVPN ACLs, certificates and authentication remain unchanged.

### Verify

- With Tailscale and Wi-Fi disabled, use your T-Mobile phone's cellular connection and test OpenVPN authentication and allowed internal access.
- Check UptimeRobot remains operational for at least two 15-minute cycles. Verify successful monitor source IP matches the monitoring alias.
- Test each enabled carrier separately over cellular, then test from a non-allowlisted connection (e.g. external Wi-Fi) with Tailscale disabled. Expect rejection; check **Status > System Logs > Firewall**.
- Recheck IPv6 if relevant. Ensure no WAN management access was allowed.
- Confirm refreshed tables after the next daily update. pfSense checks URL tables daily; its downloads are **not** synchronized with the daily GitHub schedule.
- Do not assume a successful port check proves authentication or tunnel traffic works. TCP monitoring only tests TCP reachability; UDP requires an appropriate UDP probe and a TLS-crypt-protected OpenVPN listener may silently drop it. Do not weaken TLS-crypt for monitoring. Your existing monitor can provide useful combined service/WAN availability signals, but cannot uniquely identify Comcast outages vs. pfSense, home power, DNS or VPN failures.

If locked out remotely, use the trusted LAN or existing Tailscale recovery path if it can reach your management interface. Restore the backed-up known-good rule/configuration as appropriate. Do not leave an unrestricted WAN rule permanently enabled.

## 3. Data sources and validation

| Provider | Upstream |
|---|---|
| T-Mobile | [RIPEstat announced-prefixes API for AS21928](https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS21928) |
| Verizon | [AS6167](https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS6167) and [AS22394](https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS22394) |
| AT&T Mobility | [AS20057](https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS20057) |
| UptimeRobot IPv4+IPv6 | [Official combined plain-text feed](https://cdn.uptimerobot.com/api/IPv4andIPv6.txt) |
| UptimeRobot IPv4 cross-check | [Official IPv4 plain-text feed](https://cdn.uptimerobot.com/api/IPv4.txt) |

- The RIPEstat API returns historical visibility intervals for a default two-week query; only prefixes whose visibility interval reaches the query endpoint are included. The snapshot must be no more than 36 hours old. RIPEstat's default minimum visibility threshold (10 RIS peers) excludes some low-visibility routes. This is BGP observation, not a carrier-certified cellular IP list, subscriber inventory, or RPKI validation. All selected ASNs can include non-mobile networks. Roaming, other carrier ASNs, CGNAT and VPN egress can yield addresses outside the list. Verizon’s two selected origin ASNs are registered as CELLCO-PART and CELLCO; their overlapping IP ranges are deduplicated into one exact union. AT&T’s AS20057 is registered as ATT-MOBILITY-LLC-AS20057. The broader backbone AS701 (Verizon) and AS7018 (AT&T) are deliberately excluded because they would permit large numbers of unrelated fixed-line and business customers. These are mobile-associated BGP origin allowlists, not authoritative consumer-cellular-only egress lists. Check your own cellular public IP against each list before using it. Each selected ASN must return a fresh nonempty IPv4 and IPv6 set; the updater records individual snapshot times.
- The official UptimeRobot combined feed supplies both families. Its IPv4 set must agree with the separate official IPv4 feed; if sources are temporarily out of sync the next successful run recovers. Only individual globally routable host addresses are accepted.
- All data uses verified HTTPS (Python standard-library TLS trust), bounded response size, timeouts and retries. Malformed entries, HTML, unexpected redirects, empty feeds, incorrect ASN, stale BGP data, private/reserved/special-use ranges and excessive scope are rejected. CIDRs with host bits are not silently expanded.
- Exact CIDR aggregation and deduplication reduce table size for all providers. UptimeRobot upstream entries must be individual hosts; the published list combines adjacent hosts only when the entire CIDR consists of listed monitoring IPs. Standalone IPv4 /31 aggregates are intentionally represented as two /32s in all IPv4 feeds for easier firewall review. For example, 216.144.248.28/32 and 216.144.248.29/32 stay separate. Larger exact IPv4 CIDRs (/30 and shorter) and IPv6 aggregation are unchanged. Isolated hosts remain /32 or /128; aggregation never fills gaps or expands coverage.
- Coverage changes are compared using exact address-set intersection, not merely list size or net difference. Additions and removals are independently limited to 10% of the previous coverage of each carrier’s union or 20% of UptimeRobot host count. Hard minima and maxima apply even to manual overrides. Hard carrier maxima (IPv4 / IPv6 address counts) are T-Mobile 2^25 / 2^104, Verizon 2^26 / 2^103, AT&T 2^23 / 2^100; monitoring max is 5,000 hosts per family. These are conservative engineering defaults, not vendor-published limits.
- If any of the eight feeds fails validation, the scheduled workflow does not commit or push any changes. Previously published files stay in place. This favors last-known-good availability over partial updates; it also means valid changes to one provider wait when another fails.
- No validation proves every otherwise valid route belongs exclusively to the intended carrier or is safe. Small malicious changes, long-term incremental changes, source compromises and BGP routing anomalies remain possible. A previously valid list may become stale during a prolonged failure. Source allowlisting is not identity control: preserve unique OpenVPN certificates, authentication, patching, and least-privilege internal rules.

## 4. Schedule, alerting and troubleshooting

The workflow runs at 06:17 UTC once daily (12:17 AM CST / 1:17 AM CDT in Houston). GitHub may delay or skip scheduled runs. Scheduling is not an SLA.

Each successful run publishes the eight feeds and `feeds/status.json` in a single Git commit. If addresses are unchanged, the success timestamp still changes: this intentional heartbeat provides freshness visibility and repository activity. The status records SHA-256, coverage, address additions/removals, and upstream BGP snapshot time. Hashes detect accidental inconsistency, not malicious changes by someone with repository write access.

GitHub automatically disables schedules in public repositories after 60 days of inactivity. Regular heartbeat commits are intended to avoid inactivity; GitHub does not guarantee uninterrupted scheduling. Check **Actions** and `last_success_utc` periodically (suggest a 36-hour freshness threshold). If paused, enable the workflow in Actions and run it manually; make a legitimate commit if needed. A workflow cannot notify you when GitHub never starts it; a separate external freshness check is required for unattended detection of missed runs. No extra monitoring service is deployed by this repository.

On failure, the Actions run is marked failed and a separate job opens a single incident issue if one is not already open. GitHub's normal notification preferences determine whether email/web alerts arrive. Issues must be enabled; restrictive org settings or notification job failure may prevent issue creation. Review the failing run logs, the existing issue, and the status timestamp. Close the incident manually after successful recovery. No automatic recovery issue closure is performed.

### Local controls (Python 3.12+, no third-party dependencies)

```bash
python3 -m unittest discover -s tests -v
python3 scripts/update_feeds.py --dry-run
python3 scripts/update_feeds.py
```

The dry run fetches and validates actual upstreams, prints a JSON change summary, and never modifies files. The ordinary run updates all local feeds and the status; it does not commit or push itself. Use Git review before pushing a local change.

When a genuine large provider change is rejected, check independent network evidence, official provider data, GitHub history, and the exact affected CIDRs. Do not just increase thresholds to bypass a failure. After review:

```bash
python3 scripts/update_feeds.py --dry-run --approve-large-change
python3 scripts/update_feeds.py --approve-large-change
git diff -- feeds/
python3 -m unittest discover -s tests -v
```

Only commit/push after reviewing the actual diff. The second fetch may not match the first exactly. The override bypasses relative thresholds only; hard limits, upstream host-only checks and source validation remain. There is deliberately no automated workflow override. For disaster recovery, restore all files under feeds/ from a known-good commit (including status.json), review and commit them together; pfSense will fetch on its next refresh. Never force-push or replace with an empty list.

The `--bootstrap` option initializes an entirely empty feed directory for an intentional fresh start; it will refuse to overwrite existing feeds. The ZIP is already bootstrapped. Local writes stage all files before replacement, but multiple filesystem replacements are not crash-atomic; the GitHub workflow only publishes after the script succeeds and pushes the resulting commit. If a local write is interrupted, restore the baseline from Git before another update.

## 5. Repository contents

```
.github/workflows/update-allowlists.yml  # schedule/manual; publish & incident
.github/workflows/tests.yml              # read-only CI
scripts/update_feeds.py                  # download, validate, compare, stage
tests/test_feeds.py                       # offline regression tests
feeds/tmobile-ipv4.txt
feeds/tmobile-ipv6.txt
feeds/verizon-ipv4.txt
feeds/verizon-ipv6.txt
feeds/att-ipv4.txt
feeds/att-ipv6.txt
feeds/uptimerobot-ipv4.txt
feeds/uptimerobot-ipv6.txt
feeds/status.json                        # freshness and audit metadata
README.md
```

No user-specific firewall configuration, passwords, tokens, VPN profiles, or host identifiers are present. The workflow uses pinned official checkout v4.2.2, standard Python, and the runner's Git/GitHub CLI. Review the pinned action and runner version during routine maintenance.

## References

- [RIPEstat announced-prefixes API documentation](https://stat.ripe.net/docs/data-api/api-endpoints/announced-prefixes)
- [T-Mobile AS21928 PeeringDB record](https://www.peeringdb.com/net?asn=21928)
- [ARIN RDAP: Verizon CELLCO-PART AS6167](https://rdap.arin.net/registry/autnum/6167)
- [ARIN RDAP: Verizon CELLCO AS22394](https://rdap.arin.net/registry/autnum/22394)
- [ARIN RDAP: AT&T Mobility AS20057](https://rdap.arin.net/registry/autnum/20057)
- [UptimeRobot official monitoring locations and feeds](https://uptimerobot.com/help/locations/)
- [Netgate: Alias types and refresh behavior](https://docs.netgate.com/pfsense/en/latest/firewall/aliases-types.html)
- [Netgate: Firewall table contents](https://docs.netgate.com/pfsense/en/latest/monitoring/status/firewall-tables.html)
- [GitHub: Schedule events and inactivity](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- [GitHub: Enable and disable workflows](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows)

## Build verification

On December 26, 2026, the six upstream endpoints returned successful data and were processed by the updater. ARIN RDAP confirmed the three new ASN registry identities. The shipped normalized feed counts are T-Mobile 19 IPv4 / 4 IPv6; Verizon 71 IPv4 / 5 IPv6; AT&T 122 IPv4 / 30 IPv6; UptimeRobot 103 IPv4 / 103 IPv6. The new carriers are separate optional feeds; existing T-Mobile and UptimeRobot coverage did not change. All 24 offline tests passed under Python 3.12. Actual GitHub Actions execution, alert receipt, and pfSense configuration have not been tested against your account or firewall.
