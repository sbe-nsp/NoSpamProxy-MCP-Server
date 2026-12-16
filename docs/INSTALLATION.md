# Installation unter Windows – Schritt für Schritt

**Für:** eine erste Installation ohne vorhandenes Git, Python oder FastMCP

**Serverversion:** v0.1.14 · **Stand:** 16.12.2026

Ziel: Der Server liegt in `C:\nsp-mcp`, liest seine Einstellungen aus `.env`
und ist lokal über `http://127.0.0.1:8000/` erreichbar.
Du benötigst keine Programmierkenntnisse.

## 1. Was du vorher brauchst

- Einen Windows-10-/Windows-11-Rechner mit Internetzugang.
- Erlaubnis, Software zu installieren; Windows fragt gegebenenfalls nach
  einem Administratorkonto. Auf verwalteten Firmenrechnern die IT einbeziehen.
- Ein GitHub-Konto mit Zugriff auf das private Repository
  `sbe-nsp/NoSpamProxy-MCP-Server`. Leserechte reichen zum Herunterladen.
- Die HTTPS-Basisadresse deines NoSpamProxy-Portals und einen passenden
  NoSpamProxy-API-Key. Den Key nur lokal eintragen, niemals in einen Chat.
- Für den letzten Schritt eine bereits laufende OpenWebUI-Installation.
  Diese Anleitung installiert den MCP-Server, nicht OpenWebUI.

Die einfache Anleitung gilt, wenn OpenWebUI **direkt auf demselben
Windows-Rechner läuft, nicht in Docker oder WSL**. Für andere Aufstellungen
beachte Schritt 11; `localhost` funktioniert dort nicht automatisch.

### So benutzt du die Befehle

1. Öffne das Windows-Startmenü und suche **PowerShell**.
2. Öffne **Windows PowerShell** oder ein PowerShell-Tab im Windows Terminal.
3. Kopiere jeweils nur den Inhalt eines Befehlsblocks, füge ihn ein und
   drücke die Eingabetaste. Kein `PS C:\...>` davor kopieren.
4. Warte, bis wieder eine Eingabezeile erscheint. Bei roten Fehlermeldungen
   nicht blind fortfahren, sondern den passenden Hinweis am Ende lesen.

Nur zwei Werte müssen später angepasst werden: Portaladresse und API-Key.
Die restlichen Standardeinstellungen können übernommen werden.

## 2. Python und Git installieren

**Python** führt den Server aus. **Git** lädt die Dateien aus dem Repository.
**FastMCP** ist später ein Python-Paket, kein zusätzlich herunterzuladendes
Windows-Programm.

Prüfe zunächst den Windows-Paketmanager:

```powershell
winget --version
```

Wird eine Versionsnummer angezeigt, installiere Python 3.12 und Git:

```powershell
winget install --id Python.Python.3.12 --exact --source winget --accept-package-agreements --accept-source-agreements
```

```powershell
winget install --id Git.Git --exact --source winget --accept-package-agreements --accept-source-agreements
```

Bestätige gegebenenfalls die Windows-Sicherheitsabfrage.
Falls winget meldet, dass das Programm bereits vorhanden ist, prüfe unten
die Version, statt es zu deinstallieren.

**Schließe danach PowerShell und öffne ein neues PowerShell-Fenster.**
Erst das neue Fenster übernimmt die neuen Programmpfade zuverlässig.

Prüfe:

```powershell
py -3.12 --version
git --version
```

Erwartet: `Python 3.12...` und `git version ...`.
Bei einer späteren Neuauflage der Anleitung können andere Versionen gelten;
für diese Befehle wird ausdrücklich Python 3.12 verwendet.

### Wenn winget fehlt oder durch die IT gesperrt ist

Installiere Python 3.12 für Windows über <https://www.python.org/downloads/windows/>
und Git für Windows über <https://git-scm.com/downloads/win>.
Beim Python-Installer den Python-Launcher installieren; falls angeboten,
auch **Add python.exe to PATH** aktivieren. Bei Git können für diese
Anleitung die Standardoptionen verwendet werden.

Alternativ installiert die IT diese Programme. Danach PowerShell neu öffnen
und die beiden Versionsprüfungen wiederholen. Keine fremden
Installationsskripte aus unbekannten Quellen ausführen.

## 3. Serverdateien herunterladen

Öffne zunächst das Repository im Browser und melde dich mit dem berechtigten
GitHub-Konto an:

<https://github.com/sbe-nsp/NoSpamProxy-MCP-Server>

Falls du dort keinen Zugriff hast, muss der Repository-Verantwortliche
dein Konto zuerst berechtigen. Ein privates Repository ist nicht für
beliebige GitHub-Benutzer lesbar.

Prüfe in PowerShell, ob der Zielordner bereits existiert:

```powershell
Test-Path C:\nsp-mcp
```

- Bei **False**: den folgenden Klon-Befehl ausführen.
- Bei **True**: stoppen und prüfen, ob dort schon eine Installation liegt.
  Bestehende Dateien und `.env` nicht löschen. Für Updates gilt
  [Nutzung und Betrieb](BETRIEB.md).

```powershell
git clone https://github.com/sbe-nsp/NoSpamProxy-MCP-Server.git C:\nsp-mcp
```

Beim ersten Zugriff kann Git Credential Manager eine GitHub-Anmeldung
im Browser anbieten. Melde dich dort mit dem berechtigten Konto an und
folge dem Dialog. Falls stattdessen eine unbekannte Passwort-/Tokenabfrage
erscheint: keine Schlüssel in Befehle oder URLs einbauen; nutze die
Browser-/ZIP-Alternative unten oder bitte die IT um Hilfe.

Wechsle danach in den Ordner:

```powershell
Set-Location C:\nsp-mcp
Get-ChildItem
```

Du solltest unter anderem `mcp-server.py`, `README.md`, `docs` und `tests`
sehen.

### Alternative: ZIP statt git clone

Falls die Git-Anmeldung nicht funktioniert, lade im angemeldeten Browser
über **Code → Download ZIP** das Repository herunter.
Entpacke es mit **Alle extrahieren**. Lege `C:\nsp-mcp` im Explorer an und
kopiere den **Inhalt des entpackten Repository-Ordners** hinein.

Wichtig: Die Datei muss direkt unter `C:\nsp-mcp\mcp-server.py` liegen,
nicht etwa unter `C:\nsp-mcp\nsp-mcp-server-main\mcp-server.py`.
ZIP-Installationen enthalten kein `.git` und werden nicht per `git pull`
aktualisiert. Alle folgenden Python-Schritte funktionieren trotzdem.

## 4. Eigene Python-Umgebung erstellen

Die virtuelle Umgebung `.venv` enthält Python-Pakete nur für dieses
Projekt. Dadurch werden andere Python-Programme möglichst nicht beeinflusst.

```powershell
Set-Location C:\nsp-mcp
py -3.12 -m venv .venv
```

Dieser Schritt muss nur bei der Erstinstallation durchgeführt werden.
Installiere danach FastMCP und alle direkt verwendeten Python-Abhängigkeiten:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install fastmcp httpx pydantic python-dotenv
```

Warte auf den Abschluss. Pip installiert außerdem automatisch benötigte
Unterabhängigkeiten. Die Meldung „Requirement already satisfied“ ist kein Fehler.

| Paket | Wofür es benötigt wird |
|---|---|
| `fastmcp` | Stellt die MCP-Tools und den HTTP-Server bereit |
| `httpx` | Ruft die NoSpamProxy-API auf |
| `pydantic` | Prüft und beschreibt Tool-Argumente |
| `python-dotenv` | Liest die Einstellungen aus der Datei `.env` |

Prüfe die Installation:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import fastmcp, httpx, pydantic, dotenv; print('Alle benoetigten Pakete sind importierbar.')"
```

Erwartet: keine Abhängigkeitskonflikte und die Bestätigung der importierbaren
Pakete. Paketversionen sind derzeit nicht über eine Lockdatei festgelegt;
die Befehle installieren die jeweils angebotenen kompatiblen Versionen.
Eine erfolgreiche Installation ersetzt daher nicht die Prüfung in Schritt 9.

**Du musst `.venv` nicht aktivieren.** Alle Befehle verwenden den direkten
Python-Pfad. `Activate.ps1` und eine Änderung der PowerShell-Ausführungsrichtlinie
sind nicht erforderlich.

## 5. Ordnerstruktur verstehen

Nach den weiteren Schritten sieht der Ordner ungefähr so aus:

```text
C:\nsp-mcp\
|-- mcp-server.py             aktueller Server: diese Datei starten
|-- .env                      deine lokalen Einstellungen und dein API-Key
|-- .env.example              vollständige Vorlage mit Platzhaltern
|-- .gitignore                verhindert versehentliches Einchecken u. a. der .env
|-- .git\                     Git-Verwaltung, fehlt bei ZIP-Download
|-- .venv\                    lokale Python-Umgebung
|   `-- Scripts\
|       `-- python.exe        Python für genau diesen Server
|-- logs\                     wird beim ersten Serverstart angelegt
|   |-- nsp-diagnostics.jsonl  aktuelle Diagnose-Datei
|   `-- nsp-diagnostics.jsonl.1  entsteht später bei Rotation
|-- docs\
|   |-- INSTALLATION.md       diese Anleitung
|   `-- BETRIEB.md            laufender Betrieb und Fehlerbehebung
|-- tests\                    automatische Tests
|-- README.md                 Einstieg und Dokumentationslinks
|-- CHANGELOG.md              Änderungen pro Version
|-- AGENTS.md                 Arbeitsanweisungen für Code-/Dokumentationspflege
`-- nsp-probe.py              optionales älteres Entwicklungswerkzeug, kein Startschritt
```

Punkt-Dateien wie `.env` können im Explorer unauffällig sein.
`__pycache__` kann automatisch entstehen und ist normal.
Das Probe-Skript ist für den normalen Betrieb nicht erforderlich. Es kann
umfangreiche Portalabfragen auslösen, darunter direkte `Operations`-Abfragen.
Seinen von Git ignorierten Bericht vor einer Weitergabe auf sensible
Betriebsdaten prüfen.

## 6. Die .env-Datei anlegen

`.env` ist eine einfache Textdatei mit einer Einstellung pro Zeile.
Sie darf **nicht** `.env.txt` heißen.

Lege die Datei mit PowerShell an, damit der Name sicher stimmt:

```powershell
Set-Location C:\nsp-mcp
if (Test-Path .env) {
    Write-Error "Die .env existiert bereits und wird nicht überschrieben."
} else {
    Copy-Item .env.example .env -ErrorAction Stop
}
notepad.exe .env
```

Eine vorhandene `.env` nicht überschreiben: Vor dem Kopieren prüfen, ob sie
bereits existiert.
Eine vorhandene `.env` nicht ersetzen, sondern nur mit `notepad.exe .env`
öffnen und ihre Einstellungen prüfen.

Die Vorlage enthält den folgenden Inhalt:

```dotenv
# DIESE BEIDEN WERTE LOKAL ANPASSEN:
NSP_BASE_URL=https://portal.example.com
NSP_API_KEY=HIER_LOKAL_DEN_API_KEY_EINTRAGEN
NSP_BEARER_TOKEN=

# API-Verbindung und Abfragegrenzen:
NSP_VERIFY_TLS=true
NSP_TIMEOUT=30
NSP_MAX_RESULTS=100
NSP_PAGE_SIZE=500
NSP_MAX_CONNECTIONS=10
NSP_RETRIES=2

# Optional: bestätigtes Tracking-Linkmuster; leer lassen ohne Einrichtung:
NSP_TRACKING_URL_TEMPLATE=

# Konfiguration lesen; keine Schreibaktionen freigeben:
NSP_CONFIG_ENTITY_ALLOWLIST=*
NSP_ACTION_ALLOWLIST=

# MCP nur auf diesem Windows-Rechner erreichbar machen:
MCP_TRANSPORT=http
MCP_HOST=127.0.0.1
MCP_PORT=8000

# Diagnose-Dateien:
NSP_DIAGNOSTICS=true
NSP_DIAGNOSTIC_LOG=logs/nsp-diagnostics.jsonl
NSP_DIAGNOSTIC_MAX_BYTES=5242880
NSP_DIAGNOSTIC_BACKUPS=4

# Konsolen-Ausgaben:
LOG_LEVEL=INFO
HTTPX_LOG_LEVEL=WARNING
```

Jetzt die ersten beiden Werte ersetzen:

- `NSP_BASE_URL`: nur die HTTPS-Basisadresse, beispielsweise
  `https://portal.example.com`. **Nicht**
  `https://portal.example.com/odata/v4/$metadata`.
- `NSP_API_KEY`: den echten API-Key ausschließlich lokal in dieser Datei einfügen.
  Keine spitzen Klammern um den Wert setzen. Falls der Wert Leerzeichen oder
  ein `#` enthält, den vollständigen Wert in doppelte Anführungszeichen setzen.

Speichere mit **Strg+S** und schließe den Editor.
Zeilen mit `#` sind Kommentare. Die Variablennamen links vom `=` unverändert lassen.
`NSP_BEARER_TOKEN` bleibt für diese PAT-Anleitung leer: Ein nichtleerer
Bearer-Token hätte Vorrang vor dem API-Key.

### Optional: klickbare Message-Tracking-Links

Ab v7.3 kann der Server Links direkt liefern, ohne zusätzliche Portal-Abfragen.
Die leere Einstellung `NSP_TRACKING_URL_TEMPLATE=` ist sicher und funktionsfähig.
Für Links öffne eine bekannte Nachricht im eigenen NSP-Webportal und kopiere
ihre Detailadresse. Entferne Query (`?…`) und Fragment (`#…`) und ersetze nur
die Nachrichten-ID im Pfad durch `{id}`.

Beispiel mit **fiktiver** Portaladresse:

```dotenv
NSP_TRACKING_URL_TEMPLATE=https://portal.example.com/_global/monitoring/message-tracking/{id}
```

Dieses Beispiel nicht unverändert verwenden: Host und Pfad müssen am eigenen
Portal bestätigt sein. Die API-Adresse ist nicht automatisch die Portaladresse.
Das Muster muss HTTPS verwenden und darf keine Zugangsdaten, Query,
Fragmente oder weiteren Platzhalter enthalten. Keine Tokens hineinkopieren.
Bei falschem Muster meldet der Server einen Startfehler statt Links zu raten.
Datei speichern, Server neu starten und OpenWebUI-Tools neu laden.
Danach eine bekannte Nachricht abfragen und den gelieferten Link im Browser
prüfen. Ohne Muster bleiben `message_tracking_url`-Werte `null` und IDs erhalten.

### Was die wichtigsten Einstellungen bedeuten

- `NSP_VERIFY_TLS=true`: prüft das Zertifikat des NSP-Portals. Bei
  Zertifikatsfehlern die Vertrauenskette reparieren, nicht dauerhaft abschalten.
- `NSP_MAX_RESULTS=100`: begrenzt Listen-/Suchausgaben. Interne Seiten dürfen
  bis zu 500 Datensätze enthalten; das ist nicht dasselbe wie die Ausgabegrenze.
- `NSP_CONFIG_ENTITY_ALLOWLIST=*`: der MCP darf grundsätzlich die
  Konfigurationssets anfragen; der API-Key bestimmt weiterhin die tatsächlichen
  Rechte. Dies erteilt keine neuen NoSpamProxy-Berechtigungen.
- `NSP_ACTION_ALLOWLIST=`: absichtlich leer. Die angebotenen
  Konfigurations-Schreibaktionen bleiben gesperrt.
- `MCP_HOST=127.0.0.1`: nur lokale Verbindungen, keine automatische Freigabe
  für andere Rechner oder Docker.
- Diagnose-Einstellungen: maximal ungefähr 25 MiB, verteilt auf aktive Datei
  und vier Sicherungen. Die Datei enthält technische Diagnoseinformationen.

Den Key beim zuständigen NSP-Administrator mit den benötigten Leserechten
anfordern. Nicht einfach pauschal `manage:*`-Rechte vergeben.
Weitere Hinweise stehen im [Berechtigungsabschnitt](BETRIEB.md#5-berechtigungen-und-schreibschutz).

**Wichtig:** `.env` weder hochladen noch weitergeben. `.gitignore` schützt
nicht vor manuellem Kopieren, Screenshots oder der Weitergabe eines ganzen
Ordners als ZIP. Gib niemals den kompletten Installationsordner zur Analyse weiter.

Kontrolliere nur den Dateinamen, nicht den geheimen Inhalt:

```powershell
Get-Item C:\nsp-mcp\.env | Select-Object Name, FullName
```

Erwarteter Name: `.env`.

## 7. Automatische Tests ausführen

Die Tests brauchen keinen produktiven API-Key und schicken keine Anfragen
an dein NoSpamProxy-Portal:

```powershell
Set-Location C:\nsp-mcp
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Am Ende sollte `OK` erscheinen.

Bei einem Update auf v0.1.14 bleiben bestehende `.env` und die Installationsbefehle
unverändert. `get_blocking_reasons` ergänzt Ereignisanteile und deren Nenner;
diese sind keine Anteile eindeutiger Nachrichten und beweisen keine Kausalität.
Server neu starten und in OpenWebUI die Verbindung bzw.
Tool-Liste neu laden: Es werden jetzt 31 Tools angeboten, darunter
`analyze_content_filter_configuration`, `get_sandbox_analyses` und `get_message_operations`.
Die aktualisierte OpenWebUI-Wissensbasis ebenfalls ersetzen.
Für vergleichbare Reportzeiträume `end_utc` mit einem festen UTC-Zeitpunkt
setzen; Näheres zu den Grenzen und neuen Parametern steht in der Betriebsanleitung.

Regelprüfung im neuen Chat: „Rufe analyze_rule_usage mit days_back=90 und
evidence_limit=0 auf. Sortiere nach last_applied absteigend, unbekannte
Zeitpunkte zuletzt. Kennzeichne unbestätigte Namenszuordnungen und
behaupte keinen letzten Einsatz außerhalb des Zeitraums. Eine Blockquote
ist kein Nachweis einer Falschblockierung.“

Die URL-Übersicht verzichtet standardmäßig auf den langsamen Gesamtzähler;
bei Bedarf `include_global_total=true` setzen. Für URL-Klicks immer
`UrlVisits.UrlId` mit der konkreten `Urls.Id` verknüpfen und ungeklärte
Blockierungen oder fehlende Daten als unbekannt ausweisen. Ein leerer
`LastSeenOn`-Überblick belegt nicht, dass im Zeitraum keine Mail betroffen war.

v0.1 (vormals v7.9) beschleunigt Sandbox-Fundsuchen: `get_sandbox_analyses` kennt
`only_detections=true`, `$apply`-Antworten sind größenbegrenzt und
übernehmen `filter_expression`. Test im neuen Chat:
„Rufe get_sandbox_analyses mit hours_back=2400 und only_detections=true auf.
Liste nur Zeilen mit sandbox_detection.confirmed=true mit Dateiname,
Sandbox-Entscheidung, Absender, Empfänger, Datum und Tracking-Link.“

v7.8 korrigiert die Aktionsabfrage in der Konfigurationsanalyse:
Das Live-Schema besitzt für `ContentFilterActions` kein `Id`.
Die Abfrage verwendet jetzt die tatsächlich deklarierten Felder.
Nach dem Update einen **neuen Chat** beginnen; ein bereits überfüllter
Verlauf wird dadurch nicht repariert. Als erster Chat-Test:
„Rufe analyze_content_filter_configuration mit top=10 auf. Zeige je
Filtereintrag die Dateibedingungen und konfigurierten Sandbox-Aktionen.
Unterscheide Konfiguration von tatsächlichen Funden. Melde fehlende
Zuordnungen und weitere Seiten ausdrücklich. Keine Konfiguration ändern.“
Für einen bekannten Nachrichtenfall anschließend
`get_message_operations(message_id=...)` verwenden.
Direkte `Operations`-Abfragen sind nun gesperrt, da das Portal Filter
und Limits ignorierte. Alte Chats nicht unverändert als Beweis übernehmen.
Bei weiteren Seiten exakt `next_skip` verwenden, nicht das angeforderte
`top` auf `skip` addieren. Auch kompakte Seiten können bei sehr vielen
Aufrufen den Chatkontext füllen. Der Fehler „request ... exceeds the
available context size“ ist kein MCP-Verbindungsfehler.
Es sind keine neuen Pakete erforderlich; das Update erweitert keine Rechte.
Die neue Analyse benötigt Zugriff auf `ContentFilterSets`,
`ContentFilterEntries`, deren Bedingungen/Dateitypen und `ContentFilterActions`.
Falls diese bisher nicht freigegeben sind, bleiben Zugriffsfehler sichtbar:
`permission_hint` nennt deklarierte Anforderungen, keine automatisch
erteilten Rechte. Neue Rechte nur durch den Administrator prüfen lassen.
Die Tests verwenden eine temporäre Diagnose-Datei, nicht deine produktive.
Bei Fehlern nicht von einer funktionierenden Installation ausgehen.

## 8. Server starten

Mit der FastMCP-CLI (die CLI-Optionen bestimmen Transport, Adresse, Port
und Pfad unabhängig von den `MCP_*`-Werten aus `.env`):

```powershell
Set-Location C:\nsp-mcp
.\.venv\Scripts\fastmcp.exe run .\mcp-server.py:mcp --transport http --host 127.0.0.1 --port 8000 --path /
```

Alternativ direkt über Python starten; dann gelten die `MCP_*`-Werte aus
`.env`:

```powershell
Set-Location C:\nsp-mcp
.\.venv\Scripts\python.exe .\mcp-server.py
```

Erwartet werden unter anderem Meldungen wie:

```text
Application startup complete.
Uvicorn running on http://127.0.0.1:8000
```

**Das Fenster offen lassen.** Dass keine neue Eingabezeile erscheint, ist
normal: Der Server läuft im Vordergrund. Beenden mit **Strg+C**.
Wird das Fenster geschlossen oder Windows neu gestartet, läuft der Server
nicht automatisch weiter. Ein Windows-Dienst ist nicht Teil dieser Anleitung.

Ein erfolgreicher Start bestätigt noch nicht die Berechtigungen oder
die Verbindung zum NSP-Portal: Diese werden bei den ersten Tool-Aufrufen genutzt.

## 9. Lokale Erreichbarkeit prüfen

Öffne ein **zweites PowerShell-Fenster**, während der Server im ersten läuft:

```powershell
Test-NetConnection -ComputerName 127.0.0.1 -Port 8000
```

Erwartet: `TcpTestSucceeded : True`.
Dies bestätigt nur den offenen Port, noch keinen erfolgreichen MCP-/NSP-Aufruf.
Die URL einfach im Browser aufzurufen ist kein geeigneter vollständiger Test:
Der MCP-Endpunkt ist keine normale Webseite und kann GET-Anfragen ablehnen.

Prüfe außerdem:

```powershell
Get-ChildItem C:\nsp-mcp\logs
```

Nach dem Start sollte `nsp-diagnostics.jsonl` vorhanden sein.

## 10. OpenWebUI verbinden und erste Daten abrufen

Öffne in OpenWebUI die Administration und die Verwaltung externer
Tool-/MCP-Verbindungen. Je nach Version heißen die Menüs beispielsweise
**Einstellungen → Externe Tools** oder **Verbindungen**.
Falls du diese Menüs nicht siehst, muss ein OpenWebUI-Administrator helfen.

Lege eine Verbindung mit diesen Werten an:

| Feld | Wert |
|---|---|
| Name | `NoSpamProxy MCP` |
| Typ / Transport | MCP über HTTP / Streamable HTTP |
| URL | `http://127.0.0.1:8000/` |
| Authentifizierung | keine für diesen lokalen MCP-Endpunkt |

**Nicht** als OpenAPI-Server anlegen. Den NoSpamProxy-API-Key **nicht** in
OpenWebUI eintragen: Er steht nur lokal in `.env`.
Falls deine OpenWebUI-Version keine MCP-Verbindung anbietet, die
versionsspezifische Einrichtung mit dem Administrator klären.

Speichern, die Verbindung prüfen und die Tools für das verwendete Modell
bzw. den Chat aktivieren. Tool-Unterstützung muss im Modell funktionieren.

Beginne mit:

> Rufe das Tool server_capabilities auf und zeige die wichtigsten Einstellungen.

Erwartet wird ein sichtbarer Tool-Aufruf, nicht nur eine frei formulierte
Bestätigung des Modells. Danach ein echter lesender API-Test:

> Rufe get_configuration_metadata für ContentFilterSets auf.

Dies prüft den Metadatenabruf. Erst ein Datenabruf prüft den Zugriff auf das Set:

> Lies mit list_configuration_entities höchstens einen Eintrag aus ContentFilterSets.

Ein HTTP 403 bedeutet hier fehlende Rechte auf diese Ressource, nicht
automatisch eine misslungene Installation. Alternativ ein anderes Set
verwenden, für das dein Administrator Leserechte bestätigt hat.

Bei Bedarf:

> Rufe get_api_access_overview mit refresh=true auf.

Dieser letzte Aufruf prüft viele Ressourcen und verursacht zahlreiche
API-Anfragen. Einige 403/404-Antworten sind bei begrenzten Berechtigungen
erwartbar. Nicht nach jeder einzelnen Chatfrage erneut ausführen.

## 11. Wenn OpenWebUI in Docker, WSL oder auf einem anderen Rechner läuft

Die Adresse `127.0.0.1` bedeutet immer „dieses System“. Ein Container,
eine WSL-Umgebung oder ein anderer Rechner erreicht damit nicht automatisch
den Windows-MCP-Server.

- In Docker Desktop kann `host.docker.internal` den Windows-Host bezeichnen.
  Das allein reicht nicht: Der Server muss auf einer vom Container
  erreichbaren Adresse lauschen, und Netzwerk-/Firewallregeln müssen passen.
- Auf einem anderen Rechner muss eine erreichbare Windows-Hostadresse bzw.
  ein geschützter Proxy-Endpunkt verwendet werden.
- Die lokale Bindung `MCP_HOST=127.0.0.1` ist dafür absichtlich nicht ausreichend.

Diese Freigabe mit dem Administrator abstimmen. **Nicht als schnelle Lösung
eine öffentliche Portweiterleitung oder eine Firewallfreigabe für alle
Netze einrichten.** Das Skript hat keine eigene MCP-Client-Authentifizierung.
Der Portal-API-Key schützt nicht den MCP-Zugang. Für entfernten Zugriff
einen authentifizierten TLS-Zugang vorschalten und Netzwerkzugriff begrenzen.

## 12. Häufige Probleme

| Meldung / Problem | Was du tun kannst |
|---|---|
| `winget` nicht gefunden | App-Installer über Microsoft Store/IT bereitstellen lassen oder manuelle Downloads aus Schritt 2 nutzen |
| `py` oder `git` nicht gefunden | PowerShell schließen und neu öffnen; Installation/Launcher mit IT prüfen |
| Git: Repository nicht gefunden / Zugriff verweigert | Im Browser mit dem richtigen Konto prüfen; private Repository-Berechtigung erforderlich |
| `C:\nsp-mcp` kann nicht erstellt werden | Windows-Ordnerrechte durch IT freigeben lassen; Python-Server später nicht unnötig als Administrator betreiben |
| `No module named fastmcp` o. ä. | Installationsbefehl aus Schritt 4 mit `.\.venv\Scripts\python.exe` verwenden, nicht mit einem anderen Python |
| `NSP_BASE_URL must be an https:// URL` | Portaladresse in `.env` prüfen; `https://` und echte Basisadresse eintragen |
| `Set NSP_API_KEY or NSP_BEARER_TOKEN` | `.env` gespeichert? Richtiger Dateiname? Aus `C:\nsp-mcp` gestartet? |
| HTTP 401 | Key/Portaladresse lokal prüfen; bei neuem Key Server neu starten |
| HTTP 403 | Erforderliche Leserechte beim NSP-Administrator prüfen; keine Token posten |
| Zertifikatsfehler | Portalzertifikat, Firmen-CA oder HTTPS-Proxy durch IT prüfen lassen |
| Port 8000 bereits belegt / WinError 10048 | Prüfen, ob ein Serverfenster schon läuft; keine zweite Instanz starten. Bei anderem Dienst freien Port wählen und OpenWebUI-URL entsprechend ändern |
| OpenWebUI meldet Verbindungsfehler | Server noch offen? Lokaler Porttest erfolgreich? Docker-/WSL-Fall aus Schritt 11? Richtiger MCP-Verbindungstyp? |
| `.env.txt` statt `.env` | Korrekte Datei gemäß Schritt 6 anlegen; Explorer-Dateiendungen einblenden |
| Diagnose-Datei nicht schreibbar | Schreibrechte und freien Speicher für `C:\nsp-mcp\logs` prüfen |

Nicht unaufgefordert Virenschutz oder TLS-Prüfung abschalten und keine
PowerShell-Ausführungsrichtlinie ändern. Bei Hilfeanfragen nur bereinigte
Fehlermeldungen oder das Diagnose-Log bereitstellen, niemals `.env`.

## 13. Später wieder starten und aktualisieren

Nach einem Neustart von Windows genügt:

```powershell
Set-Location C:\nsp-mcp
.\.venv\Scripts\python.exe .\mcp-server.py
```

Die Pakete nicht bei jedem Start neu installieren.
Vor einem Update Server mit **Strg+C** stoppen, Versionshinweise in
`CHANGELOG.md` lesen, bestehende `.env` beibehalten und danach neu starten.
Die konkrete Update-Anleitung steht in [Nutzung und Betrieb](BETRIEB.md).

## 14. Optional: vorhandenes Gesamtsystem über eine Oberfläche starten

Wenn Docker Desktop, OpenWebUI und llama.cpp bereits eingerichtet sind,
kann der [NoSpamProxy-AI_Launcher](https://github.com/sbe-nsp/NoSpamProxy-AI_Launcher) den Start und das gemeinsame
Beenden übernehmen. Pfade und Modellargumente sind in seiner Oberfläche
änderbar. Er ersetzt keine Erstinstallation dieser Komponenten und
verändert nicht die vorhandene MCP-`.env`.
