#!/usr/bin/env python3
"""nssh - Host in NetBox nachschlagen und per SSH auf die primäre IP verbinden."""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

USAGE = """\
Usage: nssh [-u username] [--all] <hostname> [ssh-parameter ...]

  -u username   Benutzername für die SSH-Verbindung
  --all         alle Hosts in NetBox berücksichtigen (Standard: nur Status "active")
  -h, --help    diese Hilfe anzeigen

Alles nach dem Hostnamen wird unverändert an ssh übergeben, z. B.
  nssh web-01 -p 2222 -A
  nssh -u root web-01 uptime

Umgebungsvariablen: NETBOX_URL, NETBOX_API_TOKEN
"""

ENDPOINTS = ("/api/dcim/devices/", "/api/virtualization/virtual-machines/")
NO_IP = "(keine primäre IP)"
SEARCH_LIMIT = 50


class UsageError(Exception):
    pass


class NetboxError(Exception):
    pass


def parse_args(argv):
    """Zerlegt argv in (username, all_hosts, hostname, ssh_args).

    Eigene Optionen stehen vor dem Hostnamen; alles danach gehört ssh.
    """
    username = None
    all_hosts = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            raise UsageError()
        if arg == "--all":
            all_hosts = True
        elif arg == "-u":
            i += 1
            if i >= len(argv):
                raise UsageError("Option -u benötigt einen Benutzernamen")
            username = argv[i]
        elif arg.startswith("-u") and not arg.startswith("--"):
            username = arg[2:].lstrip("=")
        elif arg == "--":
            i += 1
            break
        elif arg.startswith("-"):
            raise UsageError(
                f"Unbekannte Option {arg} (ssh-Parameter gehören hinter den Hostnamen)"
            )
        else:
            break
        i += 1
    if i >= len(argv):
        raise UsageError("Hostname fehlt")
    return username, all_hosts, argv[i], argv[i + 1:]


def auth_header(token):
    # NetBox-v2-Token (ab 4.5, Präfix "nbt_") nutzen Bearer, v1-Token "Token".
    scheme = "Bearer" if token.startswith("nbt_") else "Token"
    return f"{scheme} {token}"


def netbox_get(base_url, token, endpoint, params):
    url = f"{base_url.rstrip('/')}{endpoint}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url, headers={"Authorization": auth_header(token), "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response).get("results", [])
    except urllib.error.HTTPError as err:
        raise NetboxError(f"NetBox antwortet mit {err.code} {err.reason} ({endpoint})")
    except (urllib.error.URLError, OSError, ValueError) as err:
        raise NetboxError(f"Fehler bei der NetBox-Abfrage: {err}")


def host_ip(host):
    address = (host.get("primary_ip") or {}).get("address")
    return address.split("/")[0] if address else None


def host_status(host):
    return (host.get("status") or {}).get("value") or "?"


def find_hosts(get, name_filter, hostname, all_hosts, limit):
    """Fragt Devices und VMs ab; ohne all_hosts nur Status "active"."""
    params = {name_filter: hostname, "limit": limit}
    if not all_hosts:
        params["status"] = "active"
    hosts = []
    for endpoint in ENDPOINTS:
        hosts.extend(get(endpoint, params))
    return hosts


def resolve(get, hostname, all_hosts):
    """Liefert (ip, None) bei exaktem Treffer, sonst (None, Meldung)."""
    for host in find_hosts(get, "name", hostname, all_hosts, 1):
        ip = host_ip(host)
        if ip:
            return ip, None

    lines = []
    if not all_hosts:
        inactive = find_hosts(get, "name", hostname, True, 1)
        if inactive:
            lines.append(
                f'Host {hostname} hat in NetBox den Status "{host_status(inactive[0])}"'
                " - mit --all trotzdem verbinden."
            )

    similar = find_hosts(get, "name__ic", hostname, all_hosts, SEARCH_LIMIT)
    if similar:
        if lines:
            lines.append("")
        lines.append(f'Kein exakter Treffer für "{hostname}". Ähnliche Geräte in NetBox:')
        lines.append("")
        width = max(30, max(len(h.get("name") or "") for h in similar))
        for host in similar:
            lines.append(
                f"  {host.get('name') or '':<{width}} {host_ip(host) or NO_IP:<18} "
                f"{host_status(host)}"
            )
    elif not lines:
        lines.append(f"Host {hostname} nicht in NetBox gefunden")
        if not all_hosts:
            lines[-1] += ' (nur Status "active" durchsucht, --all für alle Hosts)'
    return None, "\n".join(lines)


def main(argv=None):
    try:
        username, all_hosts, hostname, ssh_args = parse_args(
            sys.argv[1:] if argv is None else argv
        )
    except UsageError as err:
        if err.args:
            print(f"Fehler: {err}\n", file=sys.stderr)
        print(USAGE, end="", file=sys.stderr if err.args else sys.stdout)
        return 2 if err.args else 0

    base_url = os.environ.get("NETBOX_URL")
    token = os.environ.get("NETBOX_API_TOKEN")
    if not base_url or not token:
        print(
            "Die Umgebungsvariablen NETBOX_URL und NETBOX_API_TOKEN müssen gesetzt sein",
            file=sys.stderr,
        )
        return 1

    try:
        ip, message = resolve(
            lambda endpoint, params: netbox_get(base_url, token, endpoint, params),
            hostname,
            all_hosts,
        )
    except NetboxError as err:
        print(f"Fehler: {err}", file=sys.stderr)
        return 1

    if ip is None:
        print(message, file=sys.stderr)
        return 1

    target = f"{username}@{ip}" if username else ip
    try:
        # ssh ersetzt diesen Prozess: Terminal, Signale und Exit-Code gehören ssh.
        os.execvp("ssh", ["ssh", target, *ssh_args])
    except OSError as err:
        print(f"Fehler beim Start von ssh: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
