# pfSense setup guide — OpenVPN source allowlisting

Use the published IPv4/IPv6 feeds to limit access to the existing OpenVPN listener using native pfSense URL Table aliases. No pfBlockerNG, new LXC, or firewall-side scripts are required.

**Safety:** Configure from a trusted local LAN or a verified independent management path. Keep existing OpenVPN certificates, user authentication, TLS protection, tunnel-side rules, and software updates. An IP allowlist is an additional network control, not identity authentication. Carrier ASNs may include non-mobile customers, and roaming/MVNO traffic may exit via other networks.

## 1. Before making changes

- In **Diagnostics > Backup & Restore**, download a current configuration backup and store it privately.
- In **VPN > OpenVPN > Servers**, identify the existing server's transport (TCP or UDP), listening port, address family and bound interface/destination IP. This guide includes both UDP/1194 and custom TCP/53 WAN listener examples. Do not change the server's protocol or port to match the example.
- In **Firewall > Rules > WAN**, locate the existing unrestricted OpenVPN pass rule. Do not disable it until the new aliases contain valid data.
- Check whether the service is accessible on IPv6 or multiple WANs. If it is, apply equivalent restrictions for those interfaces/address families.
- Confirm the [Update VPN allowlists workflow](https://github.com/crash101g/pfsense-vpn-allowlists/actions/workflows/update-allowlists.yml) has a recent successful run, and inspect [feed freshness](https://github.com/crash101g/pfsense-vpn-allowlists/blob/main/feeds/status.json).

## 2. Create automatically refreshing IPv4 aliases

Navigate to **Firewall > Aliases > URLs > Add**. Depending on the pfSense release, the Add button may be on the main Aliases screen.

For each alias:

| Field | Setting |
| --- | --- |
| Name | Use the exact name in the table below |
| Description | Provider name and address family |
| Type | **URL Table (IPs)** |
| URL | The corresponding raw HTTPS URL |
| Update frequency | **1 day** |

Choose **URL Table (IPs)**, not URL (IPs), which is a one-time import. Save and Apply Changes. Repeat for all four aliases. The Verizon and AT&T aliases are optional; creating an alias does not grant access.

| Alias | Raw URL |
| --- | --- |
| `TMOBILE_IPV4` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/tmobile-ipv4.txt |
| `VERIZON_IPV4` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/verizon-ipv4.txt |
| `ATT_IPV4` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/att-ipv4.txt |
| `UPTIMEROBOT_IPV4` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/uptimerobot-ipv4.txt |

### IPv6 (only if the OpenVPN listener is accessible via IPv6)

Use the same alias type and daily refresh period.

| Alias | Raw URL |
| --- | --- |
| `TMOBILE_IPV6` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/tmobile-ipv6.txt |
| `VERIZON_IPV6` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/verizon-ipv6.txt |
| `ATT_IPV6` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/att-ipv6.txt |
| `UPTIMEROBOT_IPV6` | https://raw.githubusercontent.com/crash101g/pfsense-vpn-allowlists/main/feeds/uptimerobot-ipv6.txt |

Do not leave an unrestricted IPv6 OpenVPN pass rule if the server is reachable by IPv6. If IPv6 connectivity is not needed, omit those passes and ensure any existing IPv6 exposure is addressed.

## 3. Enable valid HTTPS certificate checking

Go to **System > Advanced > Firewall & NAT**. In the alias settings section, enable **Check Certificate of Alias URLs / Verify HTTPS certificates when downloading alias URLs**. Save.

This verifies the HTTPS connection. It does not independently authenticate the contents or prove carrier ownership. Maintain correct pfSense time and working DNS.

## 4. Inspect the downloaded tables

Go to **Diagnostics > Tables** and inspect each alias. Do not enable restrictive rules until the relevant aliases are populated with the expected public CIDRs.

Initial validated counts (December 26, 2026; future counts may differ):

| Provider | IPv4 CIDRs | IPv6 CIDRs |
| --- | ---: | ---: |
| T-Mobile | 19 | 4 |
| Verizon | 71 | 5 |
| AT&T | 122 | 30 |
| UptimeRobot | 103 | 103 |

Optional, from the pfSense shell or **Diagnostics > Command Prompt**:

```sh
pfctl -t TMOBILE_IPV4 -T show
pfctl -t VERIZON_IPV4 -T show
pfctl -t ATT_IPV4 -T show
pfctl -t UPTIMEROBOT_IPV4 -T show
```

The table may be represented differently from the source feed due to PF aggregation. Empty or unexpected tables must be investigated before proceeding.

## 5. Restrict the inbound OpenVPN WAN rules

Go to **Firewall > Rules > WAN** (or the appropriate interface on which OpenVPN listens). Use the existing server's actual port, protocol and destination. The following example assumes an IPv4 listener on the WAN address at UDP/1194.

Create a separate rule for each permitted source, above broad matching pass rules, in the following order:

| Order | Action | Family | Protocol | Source address/alias | Source port | Destination | Destination port | Log |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Pass | IPv4 | UDP | TMOBILE_IPV4 | Any | WAN address | 1194 | Optional |
| 2 (optional) | Pass | IPv4 | UDP | VERIZON_IPV4 | Any | WAN address | 1194 | Optional |
| 3 (optional) | Pass | IPv4 | UDP | ATT_IPV4 | Any | WAN address | 1194 | Optional |
| 4 | Pass | IPv4 | UDP | UPTIMEROBOT_IPV4 | Any | WAN address | 1194 | Initially enabled |
| 5 | Block | IPv4 | UDP | Any | Any | WAN address | 1194 | Enabled |

Set each rule precisely: source **Address or Alias**, source port **Any**, destination **WAN address** (or the actual listener/VIP), destination port **the actual OpenVPN port**, gateway default. Only permit the required transport. Use clear descriptions such as “Allow T-Mobile OpenVPN”.

If the monitor tests a different transport/port, first determine what it is testing. Do not open additional ports or weaken OpenVPN TLS/authentication just to make a monitor succeed.

The explicit Block rule is optional if pfSense's default deny already blocks every other source; it provides useful OpenVPN-specific logging. The rule must be restricted to the listener's protocol, address and port, not all WAN traffic.

After verifying the new aliases, disable (rather than delete) the previous unrestricted OpenVPN rule and apply changes. Audit floating quick rules, interface groups, NAT-linked rules and any other broader passes. Repeat for IPv6 or additional WANs if applicable, using the correct aliases and destination address.

**Do not change the OpenVPN tab's tunnel-side rules** just to filter the outer WAN connection.

### Custom OpenVPN listener example: TCP/53

For an existing OpenVPN server listening on TCP port 53 on the IPv4 WAN address, use the same aliases and rule order as above, but select **TCP** and destination port **53** (enter the numeric port if the GUI labels it DNS). Do not create both sets of rules unless you actually operate both listeners.

| Order | Action | Family | Protocol | Source address/alias | Source port | Destination | Destination port |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | Pass | IPv4 | TCP | TMOBILE_IPV4 | Any | WAN address | 53 |
| 2 (optional) | Pass | IPv4 | TCP | VERIZON_IPV4 | Any | WAN address | 53 |
| 3 (optional) | Pass | IPv4 | TCP | ATT_IPV4 | Any | WAN address | 53 |
| 4 | Pass | IPv4 | TCP | UPTIMEROBOT_IPV4 | Any | WAN address | 53 |
| 5 | Block | IPv4 | TCP | Any | Any | WAN address | 53 |

- Verify the existing listener in **VPN > OpenVPN > Servers**; the client profile must also use TCP and destination port 53. Keep authentication and TLS protections intact.
- TCP/53 is normally used by DNS. Check **Services > DNS Resolver** and **Services > DNS Forwarder** (and any other DNS service or port forward) for a conflicting listener on the same WAN IP and port, including wildcard bindings. Verify the actual listening sockets in **Diagnostics > Command Prompt** using `sockstat -4 -6 -l` if needed. Preserve DNS service for LAN/VPN clients and do not expose a public DNS resolver. Resolve any conflict before changing rules.
- Limit these rules to inbound TCP/53 on the actual OpenVPN listener address. Do not also allow UDP/53, create a general WAN DNS exception, or block TCP/53 on LAN interfaces as part of this procedure.
- In UptimeRobot, use a **Port (TCP) monitor**, custom port **53**, and the existing public WAN hostname or IP. Keep the desired 15-minute interval if available on your plan. Do not use a DNS monitor for OpenVPN.
- If the listener is reachable over IPv6, repeat the rules with the IPv6 aliases and correct listener address; otherwise do not add new IPv6 passes.
- A nonstandard OpenVPN port may reduce incidental scanning of the usual VPN port, but it is not authentication or a substitute for patching. TCP/53 does not make OpenVPN traffic DNS; some networks may block or inspect it.

## 6. Test and confirm monitoring

- [ ] T-Mobile / US Mobile Light Speed: disable Wi-Fi and Tailscale on the phone, use cellular data, connect with OpenVPN, and verify access to the intended internal service.
- [ ] If enabled, repeat using Verizon and AT&T cellular data.
- [ ] Test on a non-allowlisted external network (not your home LAN). The OpenVPN connection should be blocked.
- [ ] Check **Status > System Logs > Firewall** for a permitted or blocked attempt as appropriate.
- [ ] Confirm UptimeRobot remains green for at least two of the existing 15-minute monitoring cycles.
- [ ] Inspect **Status > System Logs > OpenVPN** if authentication or handshake fails.
- [ ] Review **Diagnostics > States** if old connections survive the rule change. Remove only matching OpenVPN states as needed; this disconnects active tunnels. Do not reset all firewall states.
- [ ] Recheck the alias tables after the next daily refresh.

For custom TCP/53, verify the monitor checks TCP port 53 and test a real OpenVPN connection from a permitted cellular network. A TCP listener check is not an authenticated tunnel test and cannot prove that the responding service is OpenVPN. UDP probes may be silently dropped by a functioning TLS-crypt-protected server. Preserve TLS protections. UptimeRobot reachability is a useful combined home-WAN/service signal but cannot distinguish every ISP, power, DNS or firewall failure.

## 7. Ongoing operation and failure recovery

- GitHub Actions runs daily at **06:17 UTC** (12:17 AM CST / 1:17 AM CDT in Houston).
- pfSense URL Table aliases check for updates daily; the schedules are not synchronized.
- The updater validates all sources, detects abnormal coverage changes, uses exact CIDR aggregation without standalone IPv4 /31 outputs, and leaves the previous published lists intact when validation fails.
- Review [Actions](https://github.com/crash101g/pfsense-vpn-allowlists/actions) and [status.json](https://github.com/crash101g/pfsense-vpn-allowlists/blob/main/feeds/status.json) periodically; a 36-hour freshness warning is a useful operational threshold. Enable desired GitHub Actions and issue notifications in your account. Failure notification delivery has not been tested.
- On a valid large source change, follow the repository README's review/override process rather than weakening validation.
- If a new WAN restriction locks you out, use the trusted LAN or a verified independent management path; restore the known-good configuration/rules. Never permanently revert to unrestricted access without reviewing the risk.

Tailscale, other outbound VPNs, and the existing UptimeRobot 15-minute polling schedule are unchanged by this configuration.

## References

- [Netgate: Alias types and refresh behavior](https://docs.netgate.com/pfsense/en/latest/firewall/aliases-types.html)
- [Netgate: Alias configuration](https://docs.netgate.com/pfsense/en/latest/firewall/aliases-config.html)
- [Netgate: OpenVPN firewall rules](https://docs.netgate.com/pfsense/en/latest/vpn/openvpn/firewall-rules.html)
- [Netgate: VPNs and firewall rules](https://docs.netgate.com/pfsense/en/latest/vpn/firewall-rules.html)

- [Netgate: DNS Resolver configuration and listener settings](https://docs.netgate.com/pfsense/en/latest/services/dns/resolver-config.html)
- [UptimeRobot: Creating a Port (TCP) monitor](https://help.uptimerobot.com/en/articles/11358364-how-to-create-your-first-monitor-on-uptimerobot-quick-setup-guide)
