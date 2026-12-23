"""Static validation of WireGuard (.conf) and OpenVPN (.ovpn) client configs."""
from __future__ import annotations

import base64
import ipaddress
import os
import stat
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class ConfigIssue:
    severity: str  # error | warning
    code: str
    message: str
    line: int | None = None


@dataclass
class ConfigReport:
    path: str
    exists: bool
    issues: list[ConfigIssue] = field(default_factory=list)
    summary: dict = field(default_factory=dict)

    @property
    def errors(self) -> list[ConfigIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ConfigIssue]:
        return [i for i in self.issues if i.severity == "warning"]

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "exists": self.exists,
            "summary": self.summary,
            "issues": [asdict(i) for i in self.issues],
        }


def _valid_wg_key(value: str) -> bool:
    try:
        return len(base64.b64decode(value, validate=True)) == 32
    except (ValueError, base64.binascii.Error):
        return False


def _valid_cidr(value: str) -> bool:
    try:
        ipaddress.ip_interface(value.strip())
        return True
    except ValueError:
        return False


def split_host_port(value: str) -> tuple[str, int | None]:
    value = value.strip()
    if value.startswith("["):  # [ipv6]:port
        host, _, rest = value[1:].partition("]")
        port = rest.lstrip(":")
    else:
        host, _, port = value.rpartition(":")
        if not host:
            return value, None
    try:
        return host, int(port)
    except ValueError:
        return host, None


def _check_permissions(path: Path, report: ConfigReport) -> None:
    if os.name != "posix":
        return
    mode = path.stat().st_mode
    if mode & (stat.S_IRGRP | stat.S_IROTH):
        report.issues.append(ConfigIssue(
            "warning", "insecure_permissions",
            f"Config is readable by other users (mode {oct(mode & 0o777)}); it may contain private keys. Use chmod 600.",
        ))


# ---------------------------------------------------------------- WireGuard

def validate_wireguard(path: str) -> ConfigReport:
    p = Path(path).expanduser()
    report = ConfigReport(str(p), p.is_file())
    if not report.exists:
        report.issues.append(ConfigIssue("error", "missing_file", f"Config file not found: {p}"))
        return report
    try:
        text = p.read_text()
    except OSError as exc:
        report.issues.append(ConfigIssue("error", "unreadable", f"Cannot read config: {exc}"))
        return report
    _check_permissions(p, report)

    sections: list[tuple[str, int, dict[str, tuple[str, int]]]] = []
    current: dict[str, tuple[str, int]] | None = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            current = {}
            sections.append((line[1:-1].strip(), n, current))
            continue
        if "=" not in line:
            report.issues.append(ConfigIssue("error", "syntax", f"Unparseable line: '{raw.strip()}'", n))
            continue
        if current is None:
            report.issues.append(ConfigIssue("error", "syntax", "Key outside of any [Section]", n))
            continue
        key, _, value = line.partition("=")
        current[key.strip().lower()] = (value.strip(), n)

    ifaces = [s for s in sections if s[0].lower() == "interface"]
    peers = [s for s in sections if s[0].lower() == "peer"]
    for name, n, _ in sections:
        if name.lower() not in {"interface", "peer"}:
            report.issues.append(ConfigIssue("warning", "unknown_section", f"Unknown section [{name}]", n))

    if len(ifaces) != 1:
        report.issues.append(ConfigIssue("error", "interface_section",
                                         f"Expected exactly one [Interface] section, found {len(ifaces)}"))
    else:
        _, n, iface = ifaces[0]
        pk = iface.get("privatekey")
        if not pk:
            report.issues.append(ConfigIssue("error", "missing_private_key", "[Interface] has no PrivateKey", n))
        elif not _valid_wg_key(pk[0]):
            report.issues.append(ConfigIssue("error", "invalid_private_key",
                                             "PrivateKey is not a valid 32-byte base64 WireGuard key", pk[1]))
        addr = iface.get("address")
        if not addr:
            report.issues.append(ConfigIssue("error", "missing_address", "[Interface] has no Address", n))
        else:
            addrs = [a.strip() for a in addr[0].split(",")]
            bad = [a for a in addrs if not _valid_cidr(a)]
            if bad:
                report.issues.append(ConfigIssue("error", "invalid_address", f"Invalid Address: {', '.join(bad)}", addr[1]))
            report.summary["address"] = addrs[0]
        if dns := iface.get("dns"):
            for entry in (d.strip() for d in dns[0].split(",")):
                try:
                    ipaddress.ip_address(entry)
                except ValueError:
                    # wg-quick allows search domains here; only warn
                    report.issues.append(ConfigIssue("warning", "dns_entry",
                                                     f"DNS entry '{entry}' is not an IP address (treated as search domain)", dns[1]))
            report.summary["dns"] = dns[0]
        if mtu := iface.get("mtu"):
            if not mtu[0].isdigit() or not 1280 <= int(mtu[0]) <= 1500:
                report.issues.append(ConfigIssue("warning", "mtu", f"Unusual MTU '{mtu[0]}' (expected 1280–1500)", mtu[1]))

    if not peers:
        report.issues.append(ConfigIssue("error", "no_peers", "No [Peer] section — the tunnel has nowhere to connect"))
    for _, n, peer in peers:
        pub = peer.get("publickey")
        if not pub:
            report.issues.append(ConfigIssue("error", "missing_public_key", "[Peer] has no PublicKey", n))
        elif not _valid_wg_key(pub[0]):
            report.issues.append(ConfigIssue("error", "invalid_public_key",
                                             "Peer PublicKey is not a valid 32-byte base64 WireGuard key", pub[1]))
        ep = peer.get("endpoint")
        if not ep:
            report.issues.append(ConfigIssue("warning", "missing_endpoint",
                                             "[Peer] has no Endpoint; this client can only receive connections", n))
        else:
            host, port = split_host_port(ep[0])
            if port is None or not 1 <= port <= 65535:
                report.issues.append(ConfigIssue("error", "invalid_endpoint",
                                                 f"Endpoint '{ep[0]}' must be host:port with a valid port", ep[1]))
            report.summary.setdefault("endpoint_host", host)
            report.summary.setdefault("endpoint_port", port)
        allowed = peer.get("allowedips")
        if not allowed:
            report.issues.append(ConfigIssue("error", "missing_allowed_ips",
                                             "[Peer] has no AllowedIPs — no traffic will be routed into the tunnel", n))
        else:
            bad = [a for a in allowed[0].split(",") if not _valid_cidr(a)]
            if bad:
                report.issues.append(ConfigIssue("error", "invalid_allowed_ips",
                                                 f"Invalid AllowedIPs: {', '.join(b.strip() for b in bad)}", allowed[1]))
        ka = peer.get("persistentkeepalive")
        if ka and not ka[0].isdigit():
            report.issues.append(ConfigIssue("error", "invalid_keepalive",
                                             f"PersistentKeepalive must be an integer, got '{ka[0]}'", ka[1]))
        elif not ka:
            report.issues.append(ConfigIssue("warning", "no_keepalive",
                                             "No PersistentKeepalive — tunnels behind NAT may silently go idle (25 is typical)", n))
    report.summary["peers"] = len(peers)
    return report


# ------------------------------------------------------------------ OpenVPN

_INLINE_BLOCKS = {"ca", "cert", "key", "tls-auth", "tls-crypt", "pkcs12"}


def validate_openvpn(path: str) -> ConfigReport:
    p = Path(path).expanduser()
    report = ConfigReport(str(p), p.is_file())
    if not report.exists:
        report.issues.append(ConfigIssue("error", "missing_file", f"Config file not found: {p}"))
        return report
    try:
        text = p.read_text()
    except OSError as exc:
        report.issues.append(ConfigIssue("error", "unreadable", f"Cannot read config: {exc}"))
        return report
    _check_permissions(p, report)

    directives: dict[str, list[tuple[list[str], int]]] = {}
    inline: set[str] = set()
    in_block: str | None = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if in_block:
            if line == f"</{in_block}>":
                inline.add(in_block)
                in_block = None
            continue
        if not line or line[0] in "#;":
            continue
        if line.startswith("<") and line.endswith(">") and not line.startswith("</"):
            in_block = line[1:-1]
            continue
        parts = line.split()
        directives.setdefault(parts[0].lower(), []).append((parts[1:], n))
    if in_block:
        report.issues.append(ConfigIssue("error", "unclosed_block", f"Inline block <{in_block}> is never closed"))

    if "client" not in directives and "tls-client" not in directives:
        report.issues.append(ConfigIssue("warning", "not_client", "Missing 'client' directive — is this a client config?"))

    remotes = directives.get("remote", [])
    if not remotes:
        report.issues.append(ConfigIssue("error", "no_remote", "No 'remote' directive — no server to connect to"))
    for args, n in remotes:
        if not args:
            report.issues.append(ConfigIssue("error", "invalid_remote", "'remote' needs a host", n))
            continue
        if len(args) > 1 and (not args[1].isdigit() or not 1 <= int(args[1]) <= 65535):
            report.issues.append(ConfigIssue("error", "invalid_remote", f"Invalid remote port '{args[1]}'", n))
        report.summary.setdefault("endpoint_host", args[0])
        report.summary.setdefault("endpoint_port", int(args[1]) if len(args) > 1 and args[1].isdigit() else 1194)
        if len(args) > 2:
            report.summary.setdefault("proto", args[2])

    dev = directives.get("dev")
    if not dev or not dev[0][0]:
        report.issues.append(ConfigIssue("error", "no_dev", "No 'dev' directive (expected 'dev tun' or 'dev tap')"))
    else:
        report.summary["dev"] = dev[0][0][0]

    if proto := directives.get("proto"):
        value = proto[0][0][0] if proto[0][0] else ""
        if value not in {"udp", "tcp", "tcp-client", "udp4", "udp6", "tcp4", "tcp6", "tcp4-client", "tcp6-client"}:
            report.issues.append(ConfigIssue("error", "invalid_proto", f"Unknown proto '{value}'", proto[0][1]))
        report.summary["proto"] = value
    report.summary.setdefault("proto", "udp")

    # Certificates / keys: file reference must exist, or be provided inline.
    for name in ("ca", "cert", "key"):
        if name in inline:
            continue
        refs = directives.get(name)
        if not refs:
            if name == "ca" or "auth-user-pass" not in directives:
                report.issues.append(ConfigIssue("error", f"missing_{name}",
                                                 f"No '{name}' provided (neither file path nor inline <{name}> block)"))
            continue
        args, n = refs[0]
        ref = (p.parent / args[0]) if args else None
        if not ref or not ref.is_file():
            report.issues.append(ConfigIssue("error", f"{name}_not_found",
                                             f"'{name}' file not found: {args[0] if args else '(empty)'}", n))

    if aup := directives.get("auth-user-pass"):
        args, n = aup[0]
        if args and not (p.parent / args[0]).is_file():
            report.issues.append(ConfigIssue("error", "auth_file_not_found",
                                             f"auth-user-pass file not found: {args[0]}", n))

    for args, n in directives.get("cipher", []):
        if args and args[0].upper() in {"BF-CBC", "DES-CBC", "DES-EDE3-CBC", "RC2-CBC"}:
            report.issues.append(ConfigIssue("warning", "weak_cipher",
                                             f"Cipher {args[0]} is deprecated/weak; use AES-256-GCM via 'data-ciphers'", n))
    if "comp-lzo" in directives:
        report.issues.append(ConfigIssue("warning", "compression",
                                         "'comp-lzo' is deprecated and enables VORACLE-style attacks; remove it",
                                         directives["comp-lzo"][0][1]))
    if "remote-cert-tls" not in directives and "verify-x509-name" not in directives:
        report.issues.append(ConfigIssue("warning", "no_server_verification",
                                         "No 'remote-cert-tls server' — client won't verify it is talking to a real server (MITM risk)"))
    return report


def validate(vpn_type: str, path: str) -> ConfigReport:
    return validate_wireguard(path) if vpn_type == "wireguard" else validate_openvpn(path)
