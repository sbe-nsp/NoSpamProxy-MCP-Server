# NoSpamProxy MCP Server

Der Server stellt NoSpamProxy-Konfiguration und Nachrichtenverfolgung über
[FastMCP](https://gofastmcp.com/) als MCP-Tools bereit, beispielsweise für
OpenWebUI. Aktuelle Version: **v0.1.12**, Build **20261215.1**;
Dokumentationsstand: 15.12.2026.

## Voraussetzungen

- Python 3.12 und Git
- Zugriff auf dieses Repository und auf das NoSpamProxy-WebApp per HTTPS
- Ein NoSpamProxy-API-Key mit den benötigten Leserechten; alternativ ein
  Bearer-Token

## Installation unter Windows

PowerShell öffnen und ausführen:

```powershell
git clone https://github.com/sbe-nsp/NoSpamProxy-MCP-Server.git C:\nsp-mcp
Set-Location C:\nsp-mcp
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install fastmcp httpx pydantic python-dotenv
if (Test-Path .env) {
    Write-Error "Die .env existiert bereits und wird nicht überschrieben."
} else {
    Copy-Item .env.example .env
}
notepad.exe .env
```

In `.env` die Platzhalter `NSP_BASE_URL` und `NSP_API_KEY` durch die
Portalbasisadresse und den eigenen API-Key ersetzen. Die URL darf keinen
API-Pfad enthalten. Alternativ `NSP_BEARER_TOKEN` setzen; ein nichtleerer
Token hat Vorrang vor dem API-Key und wird nicht automatisch erneuert.
Die Vorlage enthält alle Servervariablen mit sicheren Beispielwerten.
Eine vorhandene `.env` beim Update nicht überschreiben.

Die `.env` ist durch `.gitignore` vom Git-Tracking ausgeschlossen; sie darf
trotzdem nicht weitergegeben oder in ein Archiv aufgenommen werden.
Umgebungsvariablen, die bereits im Prozess gesetzt sind, haben Vorrang vor
Werten aus `.env`. Änderungen werden erst nach einem Neustart übernommen.

## Server starten

Mit der FastMCP-CLI:

```powershell
Set-Location C:\nsp-mcp
.\.venv\Scripts\fastmcp.exe run .\mcp-server.py:mcp --transport http --host 127.0.0.1 --port 8000 --path /
```

Die CLI lädt `.env` beim Import des Servers. Die gezeigten CLI-Optionen
bestimmen Transport, Bind-Adresse, Port und Pfad unabhängig von den
`MCP_*`-Einträgen in `.env`. Ohne `--path /` verwendet FastMCP einen
anderen Standardpfad. Fenster offen lassen; `Strg+C` beendet den Server.

Alternativ startet das Skript FastMCP direkt und übernimmt `MCP_TRANSPORT`,
`MCP_HOST` und `MCP_PORT` aus `.env`:

```powershell
.\.venv\Scripts\python.exe .\mcp-server.py
```

Bei obigen Einstellungen ist der HTTP-MCP-Endpunkt
`http://127.0.0.1:8000/`. In OpenWebUI eine MCP-Verbindung mit dieser
Adresse hinzufügen und anschließend `server_capabilities` aufrufen.
Bei Docker oder einem anderen Rechner ist `127.0.0.1` nicht der Windows-Host;
eine erreichbare Adresse und passende Bind-Adresse sind erforderlich.

**Sicherheit:** Der MCP-Endpunkt hat keine eigene Client-Authentifizierung.
Nicht ungeschützt ins Internet stellen; für Fernzugriff Netzwerkzugriff
beschränken und authentifiziertes TLS vorschalten. Schreibaktionen bleiben
bei leerer `NSP_ACTION_ALLOWLIST` gesperrt. Diagnose- und Konsolenlogs können
Betriebsdaten enthalten und müssen vor einer Weitergabe geprüft werden.

## OpenWebUI-Werkzeug für Sandbox-Wartezeiten

Das [Sandbox-Werkzeug](openwebui-werkzeuge/sandbox_wait_time.py) berechnet
Kandidaten für die Zeit zwischen einer sandboxbedingten temporären
Abweisung und einer späteren erfolgreichen Verarbeitung.

1. In OpenWebUI unter **Workspace → Tools → + → Import JSON** die Datei
   [sandbox_wait_time.json](openwebui-werkzeuge/sandbox_wait_time.json) importieren.
2. In den Werkzeug-**Valves** `MCP_URL` auf den HTTP-MCP-Endpunkt setzen.
   Standard ist `http://127.0.0.1:8000/`. Läuft der Server nicht in
   derselben Umgebung wie OpenWebUI, die dort erreichbare Adresse eintragen:
   In Docker bezeichnet `127.0.0.1` den Container selbst.
3. Das Werkzeug im Chat aktivieren und nach der Sandbox-Wartezeit fragen.

Der MCP-Server muss laufen; API-Key und Portal-URL bleiben in dessen `.env`.
Das Werkzeug benötigt FastMCP 4.x in der OpenWebUI-Python-Umgebung und ist
nicht mit der optionalen OpenWebUI-Tool-Sandbox kompatibel.

Die Auswertung kann mehrere Minuten dauern und liefert nur einen
Kandidatenmittelwert: Die Tracking-Zeitpunkte und Zuordnungen belegen keine
exakten SMTP-Annahmezeiten. Fehlende oder mehrdeutige Fälle werden gezählt;
`status: incomplete` kennzeichnet unvollständige Ergebnisse.

## Tests und weitere Dokumentation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Die Tests verwenden Mocks und benötigen keinen produktiven API-Key.

- [Ausführliche Windows-Installation](docs/INSTALLATION.md)
- [Betrieb, Konfiguration und Tool-Katalog](docs/BETRIEB.md)
- [Wissensbasis für OpenWebUI](docs/WISSENSBASIS_OPENWEBUI.md)
- [Versionshistorie](CHANGELOG.md) und [GitHub-Releases](https://github.com/sbe-nsp/NoSpamProxy-MCP-Server/releases)

`mcp-server.py` ist die einzige Serverversion im aktuellen Repository-Stand.
Die frühere Versionshistorie ist im Changelog dokumentiert; dieses Repository
beginnt mit einem neuen Git-Verlauf.

`nsp-probe.py` ist ein optionales älteres Entwicklungshilfsmittel, kein
Bestandteil des regulären Serverstarts. Es kann umfangreiche Portalabfragen
auslösen, darunter direkte `Operations`-Abfragen; nur bewusst und mit
passenden Leserechten einsetzen. Der erzeugte Bericht kann sensible
Betriebsdaten enthalten: vor Weitergabe prüfen. Er wird von Git ignoriert.

## Lizenz

Dieses Repository steht unter der [Apache License 2.0](LICENSE).
