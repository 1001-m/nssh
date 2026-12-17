# nssh

`nssh` schlägt einen Host (Device oder Virtual Machine) in NetBox nach und öffnet
eine SSH-Verbindung auf dessen primäre IP-Adresse.

- eine einzelne Python-Datei, nur Standardbibliothek (Python ≥ 3.9)
- berücksichtigt standardmäßig nur Hosts mit Status `active`
- reicht beliebige zusätzliche Parameter an `ssh` durch

## Installation

```sh
git clone git@github.com:1001-m/nssh.git
install -m 755 nssh/nssh.py ~/.local/bin/nssh   # oder ein anderes Verzeichnis im PATH
```

## Verwendung

```
nssh [-u username] [--all] <hostname> [ssh-parameter ...]
```

| Option        | Bedeutung                                                              |
|---------------|------------------------------------------------------------------------|
| `-u username` | Benutzername für die SSH-Verbindung                                    |
| `--all`       | alle Hosts in NetBox berücksichtigen, nicht nur Status `active`        |
| `-h`, `--help`| Hilfe anzeigen                                                         |

Die eigenen Optionen stehen **vor** dem Hostnamen. Alles **nach** dem Hostnamen
geht unverändert an `ssh`: Optionen ebenso wie ein Remote-Kommando.

```sh
nssh web-01                      # ssh <primäre IP>
nssh -u root web-01              # ssh root@<primäre IP>
nssh web-01 -p 2222 -A           # zusätzliche ssh-Optionen
nssh web-01 -L 8080:localhost:80 # Portweiterleitung
nssh -u root web-01 uptime       # Remote-Kommando
nssh --all old-01                # auch Hosts, die nicht "active" sind
```

### Kein exakter Treffer

Gibt es keinen Host mit genau diesem Namen (oder hat er keine primäre IP), listet
`nssh` alle Hosts auf, deren Name den Suchbegriff enthält, mit Name, IP und Status:

```
$ nssh --all web
Kein exakter Treffer für "web". Ähnliche Geräte in NetBox:

  web-01                         10.0.0.1           active
  web-02                         (keine primäre IP) planned
  web-old                        10.0.0.9           offline
```

Ohne `--all` enthält die Liste nur aktive Hosts. Existiert der gesuchte Host,
ist aber nicht aktiv, weist `nssh` auf `--all` hin. In beiden Fällen endet
`nssh` mit Exit-Code 1; bei einer Verbindung gilt der Exit-Code von `ssh`.

## NetBox-API-Token

`nssh` liest zwei Umgebungsvariablen:

| Variable           | Inhalt                                           |
|--------------------|--------------------------------------------------|
| `NETBOX_URL`       | Basis-URL der NetBox, z. B. `https://netbox.example.com` |
| `NETBOX_API_TOKEN` | persönlicher API-Token                           |

### Token erzeugen

1. In NetBox anmelden.
2. Oben rechts auf den Benutzernamen klicken → **API Tokens** → **Add a Token**.
3. Felder ausfüllen:
   - **Description:** z. B. `nssh <Rechnername>`, damit der Token später zuzuordnen ist
   - **Write enabled:** **deaktivieren** – `nssh` liest nur
   - **Expires:** ein Ablaufdatum setzen (z. B. ein Jahr) und den Token danach erneuern
   - **Allowed IPs** (optional): auf das eigene Netz/VPN einschränken
4. Speichern und den Token **sofort kopieren** – NetBox zeigt ihn nur einmal im Klartext an.

Ab NetBox 4.5 haben neue Token (v2) die Form `nbt_<key>.<secret>`; `nssh` erkennt
das am Präfix `nbt_` und sendet `Authorization: Bearer …`. Ältere v1-Token
(40 Hex-Zeichen) werden als `Authorization: Token …` gesendet.

Der Benutzer, dem der Token gehört, braucht in NetBox Leserechte auf Devices
und Virtual Machines.

### Token hinterlegen

Den Token nicht im Klartext in `~/.zshrc`, in Skripte oder in ein Repository
schreiben. Besser liegt er in einem Secret-Store und wird beim Start der Shell
daraus gelesen.

**macOS-Schlüsselbund**

```sh
# einmalig ablegen (fragt den Token verdeckt ab, er landet nicht in der Shell-History)
security add-generic-password -U -a "$USER" -s netbox-api-token -w
```

```sh
# ~/.zshrc
export NETBOX_URL="https://netbox.example.com"
export NETBOX_API_TOKEN="$(security find-generic-password -a "$USER" -s netbox-api-token -w)"
```

**1Password CLI**

```sh
# ~/.zshrc
export NETBOX_URL="https://netbox.example.com"
export NETBOX_API_TOKEN="$(op read 'op://<Vault>/<Item>/credential')"
```

Soll der Token nur für den Aufruf geladen werden statt in jeder Shell:

```sh
alias nssh='NETBOX_API_TOKEN="$(op read "op://<Vault>/<Item>/credential")" command nssh'
```

**Linux**

Analog mit `secret-tool` (GNOME Keyring) oder `pass`, z. B.
`export NETBOX_API_TOKEN="$(pass show netbox/api-token)"`.

### Prüfen

```sh
nssh --all irgendein-teilname
```

Erscheint eine Trefferliste, stimmen URL und Token. `403 Forbidden` bedeutet:
Token ungültig, abgelaufen oder von dieser IP nicht erlaubt.

## Tests

```sh
python3 -m unittest
```
