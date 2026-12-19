Title: Building a Secure Home Server (Part 3): Publishing Without Cloudflare
Date: 2026-12-08
Category: Cybersecurity
Tags: homelab, caddy, docker, dns, ddns, caa, odoo, systemd, self-hosting
Slug: secure-home-server-part-3-publishing-without-cloudflare
Author: Daniel
Description: Publishing several sites from one home server without Cloudflare's proxy: CG-NAT, a DMZ, Caddy, a home-made dynamic DNS updater and CAA records.
Summary: Publishing several sites from one home server without Cloudflare's proxy: CG-NAT, a stubborn ISP router, one Caddy in front of native and Docker apps, business and personal kept apart, a home-made dynamic DNS updater and CAA records.

In [part 1]({filename}secure-home-server-part-1-segmented-network.md) I isolated my home server behind a Raspberry Pi running OpenWrt. In [part 2]({filename}secure-home-server-part-2-server-hardening.md) I hardened the server itself. Until now, though, nothing on it was reachable from the Internet.

This post is about opening that door, and only that door. The server hosts two very different things. On the Docker side, the setup from part 2 was the test bench for what it is now: an environment ready to run several instances, starting with a **business website and its ERP**. On the native side, a **private** Odoo instance. All of them have to go out through the same door without mixing. The constraints were:

- **No Cloudflare proxy and no Cloudflare Tunnel.** I explain why below.
- **One entry point:** router → Pi → reverse proxy → apps. Nothing else facing the Internet.
- **Business and personal never mix:** separate domains, DNS providers, instances and databases.
- **Nothing half-finished online.** A site only goes live once its protection is complete.

The first site I published was the most protected one, the private Odoo: if the recipe holds for that, it holds for the rest.

## The big picture

```text
                        [ Internet ]
                              |
            +-----------------+-------------------+
            |                                     |
  www.personal.example                    business.example
  (the blog)                              app.personal.example
            |                                     |
            v                                     v
  GitHub Pages                            my home IP
  (never enters my network)                       |
                                          ISP router (DMZ)
                                                  |
                                          Pi (only 80/443)
                                                  |
                                          server: UFW -> Caddy
                                                  |
                                  +---------------+---------------+
                                  |                               |
                                  v                               v
                          business.example              app.personal.example
                          Odoo in Docker                native Odoo (systemd)
                          127.0.0.1:8169                127.0.0.1:8069
                          own PostgreSQL                own PostgreSQL
```

There are two separate paths. The blog lives on GitHub Pages and never enters my network: fewer things pointing home, fewer things to defend. Only the two Odoo sites come to my house, through a single door.

Both domains use plain DNS with no proxy in front: the business one at its own provider, and the personal one at Cloudflare, as DNS only.

## The series

1. [Network segmentation with a Raspberry Pi and OpenWrt]({filename}secure-home-server-part-1-segmented-network.md)
2. [Hardening the server]({filename}secure-home-server-part-2-server-hardening.md)
3. **Publishing without Cloudflare** (this post)
4. [Pentesting: attacking my own setup and publishing the results]({filename}secure-home-server-part-4-pentesting.md)

## Why not Cloudflare's proxy?

The usual advice is "put it behind Cloudflare": the proxy (orange cloud) hides your IP and absorbs attacks, and Cloudflare Tunnel doesn't even need open ports.

In Spain there's a catch. A court order lets LaLiga have Internet providers block IPs used for illegal football streams. Cloudflare's IPs are shared by thousands of sites, so during matches **perfectly legal websites behind Cloudflare become unreachable**. I don't want my sites going down every weekend.

So Cloudflare is only my **DNS provider**, with the proxy off (grey cloud): answers point straight to my IP, and traffic never passes through Cloudflare. The price is real: my home IP is public, and nobody absorbs attacks for me.

## Step 1: Do you even have a public IP? (CG-NAT)

Many providers put several customers behind one public IP (**CG-NAT**). If you're behind it, no port forwarding will help: connections die at your provider, before reaching your router. Compare the WAN IP your router shows with the one the Internet sees:

```bash
curl -4 ifconfig.me    # -4: force IPv4
```

| Router WAN IP | Meaning |
|---|---|
| Same as `ifconfig.me` | ✅ You have your own public IP |
| Starts with `100.64`–`100.127` (the `100.64.0.0/10` range) | ❌ CG-NAT |
| Different, and private (`10.x`, `192.168.x`) | There's another router in front of yours |

Mine started with `100.`. I asked my provider to take me out of CG-NAT, and the next day I had a real public IPv4. I assumed it was static. It wasn't, and that comes back later.

## Step 2: The ISP router that wouldn't forward ports

The plan: forward 80/443 from the ISP router to the Pi, and from the Pi to the server. But the router's own admin panel used those ports, and even after moving it to 8080/8443 the firmware refused to forward them. My provider simply reserves them.

The way out was the router's **DMZ** option: send **all** unsolicited incoming traffic to one host, the Pi. On a normal PC that would be scary. Here the DMZ host is a **firewall** whose WAN zone rejects everything except 80/443 (forwarded to the server) and SSH from my admin PC's home address, which Internet traffic can never come from. The ISP router just passes everything along, and the Pi decides.

The first test was sobering: I opened port 80 with a throwaway listener, and **within about two minutes** scanners were knocking. Anything you publish has to be protected from the first second.

### Is the DMZ really safe? Check from outside

"The router forwards everything to the Pi" is what the settings say. What an attacker sees is a different question, and ISP routers sometimes keep ports of their own open (remote management, VoIP) that never show up in their admin panel. So I scanned my own IP **from outside**, with my PC tethered to my phone's mobile data:

```bash
IP=$(dig +short app.example.com @<your-zone>.ns.cloudflare.com)
sudo nmap -Pn -sS --top-ports 1000 -T4 --reason "$IP" 2>/dev/null \
  | grep -E '^[0-9]+/tcp|Not shown'
```

(`-Pn`: don't ping first; `-sS`: SYN scan, the classic attacker's scan; `--reason`: say why each port got its state. The IP stays in a variable, and `2>/dev/null` plus the `grep` keep it out of the output, which matters if you're going to paste it anywhere.)

Twice, the same answer: **only 80 and 443 open**. Everything else was `closed` (the Pi actively rejecting), except a handful of `filtered` ports like 25 and 445, which mobile carriers commonly block on their side. Then, in the router itself: no port-forwarding rules, no port triggering, **UPnP off** (otherwise any device at home could open ports on its own), no remote management, and no IPv6 on the line, so nothing at home gets a public address that bypasses the Pi.

## Step 3: Neutral names (Certificate Transparency)

**Every public TLS certificate is published in Certificate Transparency logs**, searchable on sites like crt.sh, and scanners watch them for new targets. Get a certificate for `intranet.example.com` and the world knows that name exists. So my app lives at something neutral like `app.example.com`. It's not security, just not advertising.

## Step 4: The app, with least privilege

The private app is a native Odoo installation, rebuilt from scratch with one idea: **if it's ever compromised, the attacker should get as little as possible**.

| Piece | Decision | Why |
|---|---|---|
| System user | Its own user, `nologin`, no home, no sudo | A compromised Odoo can't become my admin user |
| Code (`/opt/...`) | Owned by my user; the service can only **read** it | The app can't modify its own code |
| Data (`/var/lib/...`) | `750`, owned by the service user | The only place the service can write |
| Config (`/etc/odoo/...conf`) | `640 root:<service user>` | It can read its config but not change it |
| PostgreSQL | A role with the same name, no privileges, **`peer`** authentication | No database password exists, so none can leak |
| Network | Listens on `127.0.0.1:8069` only | Only the reverse proxy can reach it |

The Odoo settings that matter when it sits behind a proxy:

```ini
[options]
; Unix socket + peer authentication: no host, no port, no password
db_host = False
db_port = False
db_user = odoo-app
db_password = False

; One database, and nobody can list or pick another one
db_name = app
dbfilter = ^app$
list_db = False

; Only the reverse proxy can reach it, and Odoo trusts its X-Forwarded-* headers
http_interface = 127.0.0.1
http_port = 8069
proxy_mode = True

; Set it explicitly: the default puts the filestore in the user's home
data_dir = /var/lib/odoo-app

; Master password for database management, stored as a hash, never in plain text
admin_passwd = <pbkdf2-sha512 hash>
```

One trap: set **`data_dir`** explicitly. Otherwise attachments go to the service user's home, which this user doesn't have.

### The systemd sandbox

`systemd-analyze security <service>` scores a service's exposure from 0 (locked down) to 10 (wide open); a typical unit scores around **9.6**. The important lines in mine:

```ini
[Service]
User=odoo-app
Group=odoo-app
ExecStart=/opt/odoo-app/venv/bin/python /opt/odoo-app/odoo/odoo-bin -c /etc/odoo/odoo-app.conf
UMask=0027

NoNewPrivileges=true
# The whole filesystem read-only...
ProtectSystem=strict
# ...except its data
ReadWritePaths=/var/lib/odoo-app
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
RestrictRealtime=true
LockPersonality=true
# No special Linux privileges at all
CapabilityBoundingSet=
```

(Comments go on their own line on purpose: systemd doesn't support them at the end of a setting. It would read them as part of the value and the protection wouldn't apply.)

Result: **4.6**. A full ERP running Python won't go much lower without breaking.

## Step 5: Caddy, the only thing facing the Internet

I chose **Caddy** for **automatic HTTPS**: write a hostname, and it obtains and renews a Let's Encrypt certificate and enforces HTTPS. No certbot, no cron. The full site block:

```text
app.example.com {
	# Layer 1: a password prompt before anyone reaches Odoo
	basic_auth {
		<random username> <bcrypt hash from `caddy hash-password`>
	}

	# The database manager is never needed from the Internet
	@dbmanager path /web/database /web/database/*
	respond @dbmanager 404

	header {
		Strict-Transport-Security "max-age=31536000"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "strict-origin-when-cross-origin"
		-Server
	}

	encode gzip
	reverse_proxy 127.0.0.1:8069

	log {
		output file /var/log/caddy/app.access.log
		format json
	}
}
```

- **`basic_auth` on the whole site.** Scanners get a `401` from Caddy and never touch Odoo's code, and a random username means two secrets to guess. Trade-off: it works in any browser, including the one on my phone, but Odoo's own mobile app doesn't support that extra prompt.
- **Blocking `/web/database`**, where databases are created, dropped and backed up. It never needs to answer from the Internet.
- **HSTS**: "only ever talk to me over HTTPS". It matters more than it seems (see the risks).
- **JSON logs**, for CrowdSec and GoAccess later.

`reverse_proxy` handles WebSockets and the `X-Forwarded-*` headers that Odoo's `proxy_mode` expects.

One subtlety I only caught later, by scanning my own site: the headers above don't apply to the `401` that `basic_auth` returns, because removing a header (`-Server`) makes Caddy postpone the whole `header` block until the normal response is written, and an error takes a different path. If you want HSTS on that first response too, repeat the headers inside a `handle_errors` block, as I show in [part 4]({filename}secure-home-server-part-4-pentesting.md).

### More sites, same door

Adding a site is one more block in the same Caddyfile. The business Odoo, which serves both the public website and the ERP, looks like this:

```text
www.business.example {
	redir https://business.example{uri} permanent
}

business.example {
	encode zstd gzip

	header {
		Strict-Transport-Security "max-age=31536000"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "strict-origin-when-cross-origin"
		X-Frame-Options "SAMEORIGIN"
		-Server
	}

	# The database manager and the old RPC APIs: never from the Internet
	@dbmanager path /web/database* /xmlrpc/* /jsonrpc
	respond @dbmanager 404

	# Odoo's WebSocket runs on its own port when workers > 0
	reverse_proxy /websocket 127.0.0.1:8172
	reverse_proxy 127.0.0.1:8169

	log {
		output file /var/log/caddy/business.access.log {
			roll_size 10MiB
			roll_keep 10
		}
		format json
	}
}
```

`/xmlrpc` and `/jsonrpc` are Odoo's older external APIs. They accept logins, and they can reach the database service too. The website and the back office don't use them, so they stay closed. If an integration ever needs one, I can open it for that one IP address.

Caddy doesn't care whether the app is native or a container: all it sees is a local port. What matters is on the Docker side:

- **Publish on `127.0.0.1` only** (`"127.0.0.1:8169:8069"`). As I explained in part 2, Docker bypasses UFW, so a container published on `0.0.0.0` would be reachable without going through Caddy.
- **The database isn't published at all.** Odoo reaches it over the Compose project's internal network.
- **Multiple workers** mean the WebSocket lives on a separate port, hence the second `reverse_proxy`.

The big difference from the private app: **a public website can't sit behind `basic_auth`.** Visitors, the contact form and, one day, clients' links to invoices and quotes all have to work without a password prompt. And since the same Odoo serves the website and the ERP, its back-office login is reachable on the public domain too. So that login needs layers of its own: two-factor authentication, and CrowdSec to ban repeated failed attempts. I put that ban to the test in [part 4]({filename}secure-home-server-part-4-pentesting.md).

The separation goes beyond the proxy. Each site has its own domain, DNS provider, instance, database and logs. If the business ever has to move elsewhere, nothing personal is tangled inside it. The business domain also has its own DDNS updater: the same pattern as below, talking to its DNS provider's API.

Client demos go through the same door too: one more subdomain, with its own certificate and protections. No private tunnels that skip the Pi.

## Step 6: The "static" IP that wasn't

A power cut, and the site was down: DNS pointed to an IP that was no longer mine. A week later it changed again, with no power cut. My IP was public, but **dynamic**, and a DNS record pointing home without automatic updates is a time bomb: your name may end up pointing to **another customer of the same provider**.

### A small DDNS updater, done properly

The job is small enough to write myself, so I know exactly what runs with a token that can edit my DNS:

1. **A minimal token**: "Edit zone DNS", **one zone** only. No client IP filter: with a dynamic IP it would block the updater exactly when it's needed.
2. **A dedicated system user**, `ddns`.
3. **Distrust the inputs**: the IP comes from **two independent services**. If both answer they must agree; if one is down, the other is enough, so an outage elsewhere doesn't leave my DNS stale. And it must be truly public (no publishing a CG-NAT `100.64.x.x`).
4. **Change nothing unless necessary**, and always force the proxy off.

Standard library only, so nothing to `pip install`. You can also find the script in the [repository of this website](https://github.com/DCEtech/DCEtechWeb/blob/main/examples/ddns_cloudflare/ddns_cloudflare.py):

```python
#!/usr/bin/env python3
"""Cloudflare DDNS: keeps one A record pointing at the current public IPv4.

Runs periodically (systemd timer) as an unprivileged user.
Configured through environment variables (systemd EnvironmentFile):
  CF_API_TOKEN    Token with Zone.DNS:Edit on this zone only.
  CF_ZONE_ID      Zone ID (Cloudflare -> Overview). Not a secret.
  CF_RECORD_NAME  Full record name, e.g. app.example.com
Exit codes: 0 = OK (updated or unchanged), 1 = error.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

API_BASE = "https://api.cloudflare.com/client/v4"
IP_SOURCES: tuple[str, ...] = (
    "https://api4.ipify.org",
    "https://ipv4.icanhazip.com",
)
TIMEOUT_S = 10
USER_AGENT = "ddns-cloudflare/1.0"

log = logging.getLogger("ddns")


class DDNSError(Exception):
    """Expected error: logged, and the process exits with code 1."""


@dataclass(frozen=True)
class Config:
    token: str
    zone_id: str
    record_name: str

    @classmethod
    def from_env(cls) -> Config:
        required = ("CF_API_TOKEN", "CF_ZONE_ID", "CF_RECORD_NAME")
        missing = [k for k in required if not os.environ.get(k)]
        if missing:
            raise DDNSError(f"Missing environment variables: {', '.join(missing)}")
        return cls(
            token=os.environ["CF_API_TOKEN"],
            zone_id=os.environ["CF_ZONE_ID"],
            record_name=os.environ["CF_RECORD_NAME"],
        )


@dataclass(frozen=True)
class DnsRecord:
    record_id: str
    content: str
    proxied: bool


def http_get_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return resp.read().decode("utf-8").strip()


def get_public_ipv4() -> ipaddress.IPv4Address:
    """Ask several sources; the ones that answer must agree."""
    results: dict[str, ipaddress.IPv4Address] = {}
    for url in IP_SOURCES:
        try:
            results[url] = ipaddress.IPv4Address(http_get_text(url))
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            log.warning("IP source unavailable or invalid answer (%s): %s", url, exc)
    if not results:
        raise DDNSError("No source returned a valid IPv4")
    unique = set(results.values())
    if len(unique) > 1:
        raise DDNSError(f"IP sources disagree: {results}")
    ip = unique.pop()
    if not ip.is_global:
        # e.g. 100.64.0.0/10 (CG-NAT) or a private IP: never publish it
        raise DDNSError(f"Detected IP is not public ({ip}): CG-NAT? DNS not updated")
    return ip


def cf_request(cfg: Config, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {cfg.token}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            payload = json.load(resp)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise DDNSError(f"Cloudflare API {method} {path} -> HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise DDNSError(f"Could not reach the Cloudflare API: {exc}") from exc
    if not payload.get("success"):
        raise DDNSError(f"Cloudflare API call failed: {payload.get('errors')}")
    return payload["result"]


def get_record(cfg: Config) -> DnsRecord:
    path = f"/zones/{cfg.zone_id}/dns_records?type=A&name={cfg.record_name}"
    result = cf_request(cfg, "GET", path)
    if len(result) != 1:
        raise DDNSError(f"Expected 1 A record '{cfg.record_name}', found {len(result)}")
    rec = result[0]
    return DnsRecord(record_id=rec["id"], content=rec["content"], proxied=bool(rec.get("proxied")))


def update_record(cfg: Config, record: DnsRecord, ip: ipaddress.IPv4Address) -> None:
    # Always proxied=False: grey cloud, never Cloudflare's proxy
    cf_request(
        cfg,
        "PATCH",
        f"/zones/{cfg.zone_id}/dns_records/{record.record_id}",
        {"content": str(ip), "proxied": False},
    )


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        cfg = Config.from_env()
        ip = get_public_ipv4()
        record = get_record(cfg)
        if record.content == str(ip) and not record.proxied:
            log.info("No change: %s already points to the current IP", cfg.record_name)
            return 0
        update_record(cfg, record, ip)
        log.warning("UPDATED %s: %s -> %s", cfg.record_name, record.content, ip)
        return 0
    except DDNSError as exc:
        log.error("%s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
```

Every IP change logs a `WARNING`, so it's easy to set an alert on it. Passing the **zone ID** (not a secret) means the token doesn't need permission to list zones.

The token goes onto the server without showing up on the screen or in the shell history:

```bash
sudo install -d -m 750 -o root -g ddns /etc/ddns
sudo install -m 640 -o root -g ddns /dev/null /etc/ddns/cloudflare.env
read -rsp 'Token: ' CF_TOKEN; echo     # -r: raw, -s: silent (no echo), -p: prompt
sudo tee /etc/ddns/cloudflare.env >/dev/null <<EOF
CF_API_TOKEN=$CF_TOKEN
CF_ZONE_ID=<zone id>
CF_RECORD_NAME=app.example.com
EOF
unset CF_TOKEN
```

Creating the file **empty with its final permissions** first means the secret is never readable by others, not even for a second.

### A sandboxed service and a timer

A `Type=oneshot` service runs it as `ddns` with `EnvironmentFile=/etc/ddns/cloudflare.env`, and a timer fires it with `OnBootSec=1min` (the router usually gets a new IP after a power cut) and `OnUnitActiveSec=5min`. The sandbox is the Odoo one plus:

```ini
ProtectKernelLogs=true
ProtectClock=true
ProtectHostname=true
RestrictNamespaces=true
MemoryDenyWriteExecute=true
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
SystemCallArchitectures=native
SystemCallFilter=@system-service
```

and `ProtectSystem=strict` with **no** writable paths at all, because it never writes to disk. A small single-purpose program locks down far more than an ERP: **1.7**.

**The live test:** I set the record by hand to `192.0.2.1` (reserved for documentation) and waited. Five minutes later: `WARNING UPDATED ... 192.0.2.1 -> <my IP>`, and the site was back. Don't trust automation you've never seen fix something.

When checking DNS, ask the **authoritative** nameserver; public resolvers will show you cached, old values:

```bash
dig +short app.example.com @<your-zone>.ns.cloudflare.com
```

## Step 7: CAA, or who's allowed to issue certificates for my name

After an IP change there are up to five minutes (plus caching) in which my name points to the **old** IP, which may now belong to someone else. Let's Encrypt validates by checking who answers at that IP, so that stranger could get a valid certificate for my name.

**CAA records** say who may issue certificates for a name. The usual `0 issue "letsencrypt.org"` allows **anyone** using Let's Encrypt, the stranger included. The `accounturi` parameter (RFC 8657) narrows it to **one ACME account**, my Caddy's:

```text
app.example.com.  CAA  0 issue "letsencrypt.org; accounturi=https://acme-v02.api.letsencrypt.org/acme/acct/<account id>"
```

The account URL is in Caddy's data directory (`/var/lib/caddy/.local/share/caddy/acme/`) and isn't secret. Now nobody else gets a certificate for my name, and thanks to **HSTS** a returning browser refuses anything less, stopping **before** it sends my basic auth password.

Three warnings:

1. **Subdomain, not root.** CAA applies to subdomains too, and my blog on the root gets its certificate through GitHub Pages' **own** account. A CAA on the root would silently break its next renewal.
2. **Lose the ACME account, update the CAA.** A reinstall or a wiped `/var/lib/caddy` means a new account URL, and the old CAA blocks your own renewals. So **`/var/lib/caddy` goes into the backups**.
3. **Test it for real.** CAA is only checked **at issuance**, so a typo waits silently for your next renewal. I moved the site's certificate folder out of Caddy's storage, restarted Caddy and watched for `certificate obtained successfully`.

## The honest part: risks I accept

Publishing without a proxy has a cost:

| Risk | Mitigation |
|---|---|
| My home IP is public | Unavoidable without a proxy. A scan from outside shows only 80/443, and everything goes through the Pi. |
| The ISP router sends everything to the Pi (DMZ) | The DMZ host is a firewall. Verified from outside (only 80/443) and in the router (no forwards, UPnP off, no IPv6). |
| A DDoS can take my connection down | **Accepted.** CrowdSec can ban a few abusive addresses, but it can't help if the line itself is full: that traffic has already reached my house. It interrupts the service, but it doesn't expose any data. |
| A manipulated "what's my IP" service | Two independent sources that must agree when both answer, and the IP must be public. |
| My old IP goes to someone else for a few minutes | HSTS plus CAA with `accounturi`: they can't get a valid certificate, and the browser won't send credentials. |
| The server is compromised and the attacker uses the token | The token can only edit DNS in **one zone**. |
| My Cloudflare account is stolen | 2FA. Whoever controls the account controls DNS **and** CAA. |
| An attacker brute-forces an Odoo login | Private app: basic auth first, then Odoo's login with 2FA. Business site: Odoo's login with 2FA, plus CrowdSec, which bans repeated failures (tested in [part 4]({filename}secure-home-server-part-4-pentesting.md)). |

A practical note: some ISP routers don't support **NAT loopback**, which means reaching your own public IP from inside your network. If your site loads on mobile data but not on your home Wi-Fi, that's probably why, and nothing is broken.

## Key takeaways

1. **Check for CG-NAT first.** One command.
2. **DMZ is fine if the DMZ host is a firewall**, and you check it from outside.
3. **Assume your "static" IP is dynamic.** Automate DNS from day one.
4. **Certificate Transparency makes every name public.** Use neutral ones.
5. **Least privilege is measurable:** 9.6 → 4.6 for Odoo, 1.7 for the DDNS.
6. **Test what's supposed to save you.** I broke DNS and forced a certificate reissue on purpose.

## Done since

While finishing this series I added three more layers:

- **2FA (TOTP)** on both Odoo instances.
- **Backups I've actually restored**: nightly and verified on the server, plus a weekly encrypted copy pulled by another machine through a read-only SSH user.
- **CrowdSec**, reading both Caddy's and Odoo's logs.

The details are in [part 4]({filename}secure-home-server-part-4-pentesting.md).

## What's next

In **[part 4]({filename}secure-home-server-part-4-pentesting.md)** I switch sides: port scans, TLS checks, brute force against the business login (does anything actually stop me?) and a hunt for anything I forgot to close, with the results published.
