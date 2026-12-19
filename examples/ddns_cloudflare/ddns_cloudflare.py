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
