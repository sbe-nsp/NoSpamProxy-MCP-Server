# NoSpamProxy MCP: Nutzung und Betrieb

**Version:** v0.1.14
**Dokumentationsstand:** 16.12.2026

## 1. Zweck und Grenzen

Der Python-Server stellt OpenWebUI NoSpamProxy-Daten als MCP-Tools zur
Verfügung. Konfiguration wird unter `/odata/v4`, Nachrichtenverfolgung
unter `/api/message-tracking` gelesen. Der Agent kann damit Daten abrufen
und erklären; er wird dadurch nicht dauerhaft trainiert.

Der Server ersetzt weder eine Fachprüfung noch die Freigabe von
Konfigurationsänderungen. API-Berechtigungen, Produktvariante und Lizenz
bestimmen, welche Daten verfügbar sind. Ein bekanntes Metadatenobjekt
garantiert keinen Zugriff.

`mcp-server.py` ist die einzige Serverversion im aktuellen Repository-Stand
(v0.1.14). Dieses Repository beginnt mit einem neuen Git-Verlauf; frühere
Versionen sind im Changelog dokumentiert.

## 2. Einrichtung und Start unter Windows

**Erste Installation ohne Vorkenntnisse?** Nutze zuerst
[Installation unter Windows – Schritt für Schritt](INSTALLATION.md).
Sie beginnt bei Python/Git und erklärt Ordnerstruktur, Abhängigkeiten,
`.env` und die erste OpenWebUI-Verbindung mit kopierbaren Befehlen.
Die folgenden Angaben sind die Kurzfassung für bestehende Installationen.

Für eine vorhandene Installation:

1. Neue `mcp-server.py` herunterladen und in `C:\nsp-mcp` ersetzen.
2. Vorhandene `.env` und virtuelle Umgebung beibehalten.
3. Laufenden Server mit `Strg+C` beenden und neu starten:

```powershell
Set-Location C:\nsp-mcp
.\.venv\Scripts\python.exe .\mcp-server.py
```

Der Wechsel in den Ordner ist wichtig: `.env` wird über `load_dotenv()`
geladen, nicht über einen ausdrücklich konfigurierten absoluten Pfad.
Der Diagnose-Log-Pfad hingegen ist relativ zur Skriptdatei.

Für eine neue Installation werden Python, eine virtuelle Umgebung und
die Pakete `fastmcp`, `httpx`, `pydantic` und `python-dotenv` benötigt:

```powershell
Set-Location C:\nsp-mcp
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install fastmcp httpx pydantic python-dotenv
```

Das Repository enthält derzeit keine festgeschriebene Abhängigkeitsliste.
Eine bereits funktionierende Umgebung für ein Serverupdate nicht ohne
Not gleichzeitig auf neue Paketversionen aktualisieren.

Die vollständige Vorlage [`.env.example`](../.env.example) einmal als `.env`
kopieren und die Platzhalter lokal ersetzen; eine vorhandene `.env` nicht
überschreiben. Minimale `.env`, nur mit Platzhaltern:

```dotenv
NSP_BASE_URL=https://webportal.example.com
NSP_API_KEY=HIER_LOKAL_DEN_API_KEY_EINTRAGEN
MCP_TRANSPORT=http
MCP_HOST=127.0.0.1
MCP_PORT=8000
```

Die Basis-URL enthält keine angehängte `/odata/v4/$metadata`-Adresse.
Alternativ zum API-Key ist `NSP_BEARER_TOKEN` möglich; ein gesetzter
Bearer-Token hat Vorrang und wird nicht automatisch erneuert.
Die `.env` niemals veröffentlichen oder zur Log-Analyse hochladen.

## 3. Verbindung zu OpenWebUI

Standardtransport ist HTTP, Pfad `/`, Port `8000`.
Wenn OpenWebUI auf demselben Rechner ohne Container läuft:

```text
http://127.0.0.1:8000/
```

Bei Containern oder einem anderen Rechner bezeichnet `127.0.0.1` dessen
eigenen Netzwerkraum, nicht den Windows-Host. Dann muss eine tatsächlich
erreichbare Hostadresse und passende Bind-Adresse verwendet werden.
`0.0.0.0` ist eine Bind-Adresse, keine einzutragende Client-URL.

Der MCP-Endpunkt besitzt in diesem Skript keine eigene Client-Authentifizierung.
Nicht ungeschützt ins Internet stellen. Für entfernten Zugriff Netzwerkzugriff
beschränken und einen geeigneten authentifizierten TLS-Zugang vorschalten.
Der NoSpamProxy-API-Key schützt nicht den Zugriff auf diesen MCP-Endpunkt.

Nach dem Start in OpenWebUI prüfen:

> Rufe server_capabilities auf.

v0.1.14 stellt 31 Tools bereit. Der Anzeigename der Verbindung in OpenWebUI,
etwa `nsp-agent-v2`, muss nicht mit der tatsächlichen Build-Version übereinstimmen.
Die Version steht im Diagnose-Log unter `server_version`.

## 4. Konfiguration

| Variable | Standard | Bedeutung |
|---|---|---|
| `NSP_BASE_URL` | erforderlich | HTTPS-Basisadresse des NSP-Portals |
| `NSP_API_KEY` | keiner | PAT/API-Key, lokal zu speichern |
| `NSP_BEARER_TOKEN` | keiner | Alternative zum PAT; hat Vorrang |
| `NSP_VERIFY_TLS` | `true` | TLS-Zertifikate des Portals prüfen |
| `NSP_TIMEOUT` | `30` | HTTP-Timeout in Sekunden |
| `NSP_MAX_RESULTS` | `100` | Ergebnisgrenze für Listen/Suchen; 1–500 |
| `NSP_PAGE_SIZE` | `500` | Interne Seitengröße; 1–500 |
| `NSP_MAX_CONNECTIONS` | `10` | HTTP-Verbindungspool; 1–100 |
| `NSP_RETRIES` | `2` | Zusätzliche Wiederholungen für GET; 0–5 |
| `NSP_TRACKING_URL_TEMPLATE` | leer | Optionales bestätigtes HTTPS-Linkmuster mit `{id}` im Pfad, ohne Zugangsdaten, Query oder Fragment |
| `NSP_CONFIG_ENTITY_ALLOWLIST` | `*` | Erlaubte Konfigurationssets, kommasepariert |
| `NSP_ACTION_ALLOWLIST` | leer | Erlaubte Schreibaktionen, kommasepariert |
| `MCP_TRANSPORT` | `http` | `http`, `stdio`, `sse`; `streamable-http` als Alias |
| `MCP_HOST` | `0.0.0.0` | Bind-Adresse; lokal vorzugsweise `127.0.0.1` |
| `MCP_PORT` | `8000` | Port des HTTP-Servers |
| `LOG_LEVEL` | `INFO` | Konsolen-Logging |
| `HTTPX_LOG_LEVEL` | `WARNING` | HTTPX-Konsolen-Logging; URLs können Daten enthalten |
| `NSP_DIAGNOSTICS` | `true` | Eigenes Diagnose-Datei-Log aktivieren |
| `NSP_DIAGNOSTIC_LOG` | `logs/nsp-diagnostics.jsonl` | Relativ zum Skript oder absolut |
| `NSP_DIAGNOSTIC_MAX_BYTES` | `5242880` | Rotation bei 5 MiB |
| `NSP_DIAGNOSTIC_BACKUPS` | `4` | Anzahl Sicherungen neben aktiver Datei |

Änderungen an `.env` werden erst nach Neustart übernommen.
TLS-Prüfung nicht zur dauerhaften Fehlerumgehung abschalten.

## 5. Berechtigungen und Schreibschutz

Gültige Ressourcen sind installationsabhängig:

```powershell
Get-Help New-NspApiKey -Full
(Get-NspAvailableClaims).Resources | Sort-Object
```

Für Inhaltsfilter wurden in der betreffenden Installation insbesondere
`read:contentFiltering` und `read:contentFilterActions` benötigt.
Nicht ungeprüft auf jede Installation übertragen; den tatsächlichen
Zugriff mit dem jeweiligen API-Key prüfen.

Für Analyse einen Nur-Lese-Key mit den benötigten `read:*`-Rechten verwenden.
Ein Key-Name mit „Admin“ verleiht keine zusätzlichen Rechte.
`read:configuration` garantiert nicht, dass alle Konfigurationssets lesbar sind.

Ein leeres `NSP_ACTION_ALLOWLIST` verhindert die angebotenen Schreibaktionen.
Freigegebene Aktionen benötigen zusätzlich einen passenden, kurzlebigen,
einmaligen Genehmigungstoken. Der Token ist ein technischer Schutz:
Der Agent kann das Genehmigungstool selbst aufrufen. Eine tatsächliche
menschliche Freigabe muss daher separat im Arbeitsablauf sichergestellt werden.
Bei lesenden Agenten die Schreib-Allowlist leer lassen.

## 6. Tool-Katalog

Die genaue Parametersignatur steht in der MCP-Toolbeschreibung.
Die folgende Tabelle ordnet alle 31 Tools ein.

| Tool | Zweck / wichtige Besonderheit |
|---|---|
| `server_capabilities` | Konfiguration, Grenzen und verfügbare Funktionen |
| `search_messages` | Nachrichtensuche über Absender, Empfänger, Text, Status, Richtung und Zeitraum; Ausgabe begrenzt |
| `count_messages` | Anzahl für dieselben Suchbedingungen |
| `get_recalled_messages` | Zurückgerufene Nachrichten nach `Sent`, mit Paging und Zeitraumgrenze |
| `get_message_details` | Details einer bekannten Message-ID |
| `get_related_messages` | Zusammengehörige Nachrichten |
| `get_message_attachments` | Anhänge einer bekannten Nachricht |
| `get_latest_delivery_attempts` | Zustellversuche einer bekannten Nachricht |
| `diagnose_message` | Gebündelte Diagnose mit Filtern/Aktionen und echten Operation-Daten; expand mit Rückfallweg |
| `get_message_operations` | Originale und geparste Verarbeitungsschritte je Nachricht, paginiert |
| `get_sandbox_analyses` | Sandbox-Operationen nach Prüfzeitpunkt mit Nachrichtenzusammenfassung, paginiert; `only_detections=true` nur echte Funde |
| `analyze_content_filter_configuration` | Kompakte Datei-/Vertrauensbedingungen mit konfigurierten Sandbox-/Inhaltsfilteraktionen |
| `get_message_tracking_metadata` | Tracking-Schema, komplexe Typen, Beschreibungen und deklarierte Grenzen |
| `query_message_tracking` | Gezielte Tracking-Abfrage; `$apply` mit vorangestelltem Filter, optionaler Seitenfortsetzung und 32.000-Zeichen-Budget, direkte `Operations`-Abfragen gesperrt |
| `get_mime_type_statistics` | MIME-Häufigkeiten, Größen und optional Nachrichtenstatus mit Aggregations-/Scan-Rückfallwegen |
| `run_nospamproxy_health_check` | Issues, Tenant, Lizenz, DNS, Domains, Zertifikate und Mailfluss |
| `analyze_rule_usage` | Regelanwendung im Zeitraum; Aggregation, Belege und Scan-Rückfall |
| `get_message_statistics` | Gruppenstatistik für unterstützte Nachrichtenfelder, optional nach Richtung gefiltert |
| `get_blocking_reasons` | Aggregierte Filter-/Aktionsereignisse mit Ereignisanteilen, keine eindeutige Kausalzuordnung |
| `get_traffic_statistics` | Verkehrsstatistik aus User-/Domain-Statistik |
| `get_url_threat_overview` | URL-Risiken; optional `hours_back` nach `LastSeenOn`, keine zeitgebundenen Besuchszähler |
| `get_tenant_overview` | Tenant-/Lizenzübersicht und Objektzahlen |
| `get_domain_dns_status` | Domain- und DNS-Status |
| `get_certificate_expiry` | Zertifikatsablauf; standardmäßig eigene Zertifikate |
| `get_api_access_overview` | Zugriffsprüfung; Ergebniscache eine Stunde, `refresh=true` prüft neu |
| `get_configuration_metadata` | Konfigurationsschema und komplexe Typen; Roh-XML nur bei ausdrücklichem Bedarf |
| `get_configuration_singleton` | Ein bekanntes Konfigurations-Singleton lesen |
| `list_configuration_entities` | Set-Liste, Filter, select/expand, Paging oder count_only |
| `get_configuration_entity` | Ein bekanntes Objekt anhand eines gültigen Schlüssels |
| `request_configuration_action_approval` | Genehmigungstoken für eine allowlistete Aktion erzeugen; noch keine Ausführung |
| `execute_configuration_action` | Allowlistete Aktion mit passendem Token ausführen |

Namen und Schlüssel aus Metadaten bzw. vorhandenen Listen übernehmen,
nicht durchprobieren. 403-/404-Abfragen werden teilweise zwischengespeichert;
wiederholtes Raten von Schlüsseln kann temporär gesperrt werden.

Für große `$apply`-Gruppierungen `apply_page=true` setzen und in `order_by`
alle Gruppierungsschlüssel angeben, beispielsweise `MessageTrackId` für
`groupby((MessageTrackId),aggregate($count as n))`. `top` ist durch
`NSP_MAX_RESULTS` und maximal 499 begrenzt. Solange `has_more=true` gilt,
`next_skip` unverändert als nächstes `skip` verwenden. Die Seite kann wegen
des Antwortbudgets kleiner als `top` sein; `total_rows` ist unbekannt.
Ein fester Zeitraum verhindert keine Verschiebung durch spätere Einträge
oder Löschungen. Ohne `apply_page` bleibt `$apply` ungeändert und `skip`
wird nicht angewendet. Servergesteuerte `@odata.nextLink`-Seiten sind in
diesem Modus nicht unterstützt und werden als Fehler gemeldet.

`get_message_statistics` sortiert Gruppen serverseitig nach ihrer Anzahl
(`n desc`) und lädt höchstens `top + 1` Gruppen als Lookahead. Es scannt
dadurch nicht mehr alle Gruppen bis zur 10.000-Gruppen-Grenze. `top` begrenzt
die zurückgegebenen Gruppen (1–500). Bei abgeschnittenen Ergebnissen stammt
`total_messages` aus einer separaten Zählung, damit die Prozentwerte den
gesamten gefilterten Bestand als Nenner nutzen. In diesem Fall ist
`group_count=null`; `group_count_lower_bound` gibt eine bekannte Mindestzahl
an Gruppen an. Bei `top=500` und 500 zurückgegebenen Gruppen wird vorsorglich
als abgeschnitten markiert, weil kein Lookahead innerhalb der API-Grenze
möglich ist. Die getrennte Gruppierung und Zählung bilden keinen Snapshot.
Andere Aggregationen folgen servergesteuerten Seiten weiterhin nicht
automatisch.

Für Sandbox-Wartezeiten ist eine temporäre Ablehnung allein kein Sandbox-
Beleg; dafür die zugehörige `SandboxAnalysis`-Operation prüfen.
`MessageId` allein identifiziert eine Wiederholungsfolge nicht zuverlässig.
Mehrdeutige, nicht zugeordnete und noch offene Fälle sowie Zeitraumgrenzen
ausweisen; eine Stichprobe nicht als vollständigen Durchschnitt bezeichnen.

Für `search_messages` und `count_messages` kann `query.direction`, für
`get_message_statistics` der Parameter `direction` gesetzt werden:
`incoming` filtert `WasReceivedFromRelayServer eq false`, `outgoing` filtert
`WasReceivedFromRelayServer eq true`. Ohne Angabe werden beide Richtungen
berücksichtigt. Diese Zuordnung gilt auch beim Gruppieren und wurde vom
Anwender bestätigt; eine gegenteilige Feldbeschreibung in den API-Metadaten
ist falsch. `get_message_tracking_metadata` lässt die Originalbeschreibung
unverändert und ergänzt für das Feld einen entsprechenden Interpretationshinweis.

Für exakt angrenzende Vergleiche akzeptieren `get_message_statistics`,
`get_blocking_reasons`, `get_mime_type_statistics`, `get_recalled_messages`
und `get_sandbox_analyses` optional `end_utc` als ISO-8601-Zeitpunkt mit
Zeitzone. `hours_back=336` betrachtet 14 Tage, Start inklusive und Ende
exklusive. Für die Vorperiode `period_start_utc` des aktuellen Zeitraums
als `end_utc` übernehmen. Für jede Seite dasselbe Ende verwenden.
Ohne `end_utc` wird wie bisher der Aufrufzeitpunkt verwendet; die obere
Zeitgrenze ist jetzt exklusiv.

`TlsProtocol` beschreibt laut getesteten Metadaten die Verbindung, auf der
NoSpamProxy die Nachricht empfängt, nicht notwendig den ausgehenden SMTP-Hop
zum Empfänger. Eine TLS-Verteilung nach Nachrichtenrichtung ist daher keine
Verteilung der TLS-Versionen der externen Zustellverbindungen.

### 6.1 Typische Chatbot-Abfragen ab v7.2

| Frage | Geeigneter Aufruf / Grenze |
|---|---|
| Zurückgerufene Nachrichten der letzten 30 Tage | `get_recalled_messages(hours_back=720)`; Zeitraum gilt für `Sent`, nicht Recall-Zeit |
| Alle MIME-Typen der letzten 14 Tage | Einmal `get_mime_type_statistics(hours_back=336)`; `status`, `limitations` und Grenzen lesen |
| Letzte 30 dauerhaft abgewiesene Mails | `search_messages(query={"status":"PermanentlyBlocked","top":30})` |
| Eingehende Mails zählen | `count_messages(query={"direction":"incoming"})` |
| Ausgehende Mails nach Status | `get_message_statistics(group_by=["Status"], direction="outgoing")` |
| Regelanwendung der letzten 90 Tage | `analyze_rule_usage(days_back=90)`; `DisclaimerRules` werden nicht geladen |
| Interne Benutzer | `list_configuration_entities(entity_set="Users", expand="MailAddresses")`; bei weiteren Seiten `skip` um tatsächlich erhaltene Zeilen erhöhen |
| URLs der letzten 120 Tage | `get_url_threat_overview(hours_back=2880)`; letzter Sichtzeitpunkt, kein Nachweis eines Vorfalls im Zeitraum |
| Health-Check der letzten zwei Tage | Einmal `run_nospamproxy_health_check(hours_back=48)`; Standard ist 24 Stunden |
| Sandbox-Prüfungen der letzten 100 Tage | `get_sandbox_analyses(hours_back=2400)`; Paging verfolgen, echte Datei-/Sandbox-Ergebnisse lesen |
| Von der Sandbox abgewiesene Mails mit Fund | `get_sandbox_analyses(hours_back=2400, only_detections=true)`; danach nur bei Bedarf `diagnose_message` |
| Welche Dateien werden laut Einstellung in der Sandbox geprüft? | `analyze_content_filter_configuration(top=10)`; Einstellungen, keine Funde oder bewiesene Regelaktivierung |

`get_recalled_messages`: `hours_back` 1–8760, `top` bis 200 und höchstens
`NSP_MAX_RESULTS`, `skip` ab 0 und optional `end_utc`. Die Ausgabe enthält `value`, `row_count`,
`period_start_utc`, `period_end_utc`, `period_basis="message_sent"`,
`method="summary_filter"`, `has_more`, `next_skip`, `truncated` und
`limitations`. Bei `has_more=true` mit `next_skip` weiterlesen.
Eine zusätzliche Zeile pro Abruf erkennt weitere Seiten ohne separate
Zählabfrage. Jede Seite ist eine frische Abfrage, kein eingefrorener Snapshot;
bei laufenden Änderungen kann sich die Seitengrenze verschieben.
`WasRecalled` dokumentiert zurückgerufene Nachrichten, nicht jeden Versuch
oder den Zeitpunkt des Recall-Vorgangs.

Ab v7.3 ist `recall_event_count` ausdrücklich `null`: Die Anzahl der
Recall-Ereignisse oder Ursprungsmails ist nicht ermittelt. `parent_relationships`
enthält nur die expliziten ParentId-Referenzen der ausgegebenen Seite:
`message_id`, `parent_id`, `parent_in_page`, `parent_tracking_url`.
`parent_in_page=false` heißt nicht, dass die Elternnachricht fehlt oder
gelöscht wurde; sie kann außerhalb der Seite oder des Zeitraums liegen.
Keine Zusammenfassung nach gleichem Betreff, Absender oder Empfängern.

### 6.2 Bestätigte Tracking-Links ab v7.3

Optional `NSP_TRACKING_URL_TEMPLATE` in `.env` setzen: eine vom Administrator
am eigenen Portal bestätigte HTTPS-Adresse mit genau einem `{id}` im Pfad.
Keine Zugangsdaten, Query-Parameter, Fragmente oder weiteren Platzhalter.
Ohne Variable bleibt alles nutzbar; Links werden nicht geraten.
Ungültige Konfiguration verhindert den Start mit expliziter Fehlermeldung.

`search_messages`, `get_message_details` und die Zeilen von
`get_recalled_messages` erhalten `message_tracking_url` (URL oder `null`).
`parent_relationships` enthält bei konfiguriertem Muster Links für gültige
Eltern-IDs, auch wenn deren Daten nicht auf der Seite vorhanden sind.
Diese Links bestätigen weder die Existenz noch den Zugriff auf Elternobjekte.
`tracking_links_configured` und `server_capabilities.tracking_links.configured`
zeigen, ob ein Muster eingerichtet ist. Es erfolgen keine zusätzlichen
API-Abfragen und keine Erreichbarkeitsprüfung der erzeugten Links.
Das Muster wird nicht ins Diagnose-Log geschrieben.

Agenten sollen gelieferte Links verwenden. Bei `null` IDs erhalten und
weder `ProductInformation` noch `WebPortalSettings` zur Linksuche abfragen.
Generische OData-Ausgaben bleiben roh; sie erhalten keine Linkanreicherung.
Die eigene NoSpamProxy-Anmeldung und Berechtigung im Browser bleiben nötig.

### Regelprüfung ab v0.1.2

`analyze_rule_usage` gibt standardmäßig keine Beispielmails aus
(`evidence_limit=0`). Sind die letzten Einsatzzeitpunkte in der Aggregation
enthalten, entfallen die zusätzlichen Beispielabfragen. Fehlen Zeitpunkte,
werden sie mit je einer gezielten Abfrage ergänzt. Für Beispiele
`evidence_limit` explizit setzen; Fehler dieser Abfragen stehen in
`limitations`. Die Zeitpunkte beziehen sich nur auf das nach `Sent`
beidseitig begrenzte Zeitfenster, nicht auf die gesamte Historie.

`usage_name_resolution` zeigt `exact_name`, `not_observed` oder
`truncated_name_candidate`. Bei einem passenden 50-Zeichen-Tracking-Namen
werden `candidate_tracking_names` und
`assessment=usage_identity_unconfirmed` ausgegeben. Zähler und Zeitpunkte
werden nicht anhand eines Namensanfangs zugerechnet. Unbestätigte Kandidaten
dürfen nicht als ungenutzt bewertet werden. Eine Blockquote ist keine
Falschblockierungsquote, und Nutzung beweist keine sichere Konfiguration.

Die URL-Übersicht versucht ihre URL-Abfrage ab v0.1.2 nur einmal.
Teilfehler liefern `status=incomplete` und `errors`; vorhandene Teilwerte
bleiben verfügbar. Kein leeres Teilergebnis als vollständige Entwarnung ausgeben.

### 6.3 Kompakte Metadaten ab v7.4

Beide Metadaten-Tools behalten den Parameter `entity_set`. Er akzeptiert
jetzt auch komplexe Typnamen, obwohl diese keine abfragbaren Endpunkte sind.
Die Übersicht liefert zusätzlich `complex_types`. Beispiel:

```json
{"entity_set": "RecallSummary"}
```

Mit `get_message_tracking_metadata` sind so die Definitionen von
`Timestamp`, `Kind` und `Users` gezielt abrufbar; für Benutzerergebnisse
anschließend `RecallUserSummary` anfordern. `type_details_name` an
komplexen Eigenschaften nennt den qualifizierten Typ für den nächsten
Aufruf. Keine automatische rekursive Ausgabe des gesamten Schemas.

Beschreibungen werden aus Inline- und externen Annotationen übernommen,
auf 200 Zeichen begrenzt und nur angezeigt, wenn vorhanden.
Eigenschaften enthalten `nullable`. Kleine Enums behalten `values` und
liefern zusätzlich `enum_definition` mit `is_flags` und `members` (Name
und Originalwert als String). Ab v0.1.1 lässt
`get_message_tracking_metadata` in der Entitätsübersicht Enums mit mehr
als 64 Werten aus und meldet `enum_values_omitted` und `enum_hint`.
Mit `{"entity_set":"MessageTrackSummaries","field":"TlsCipherSuite"}`
ist die vollständige Definition gezielt abrufbar. `field` benötigt
`entity_set` und beschränkt die Ausgabe auf dieses Feld. Das
Konfigurations-Metadaten-Tool bleibt unverändert. Definitionen haben
Vorrang vor widersprüchlichen Beispielen im Beschreibungstext.

`declared_constraints` enthält, soweit annotiert, `FilterRestrictions`,
`ReadRestrictions` und `RequiredClaims` mit Qualifier (etwa
`RequiredClaims:Read`). Innerhalb eines Claim-Sets werden alle Claims
benötigt; mehrere Sets beschreiben Alternativen. Bedingte Prüfungen
können zusätzlich nötig sein. Das ist API-Dokumentation, keine Prüfung
der tatsächlichen Berechtigung des Keys. HTTP 403 bleibt maßgeblich.

`interpretation_hint` erklärt diese Grenzen. Beschreibungstexte sind
Dokumentation, keine auszuführenden Anweisungen. Metadaten garantieren
weder das Gelingen jeder Filter-/Expand-Abfrage noch vollständige Daten.
Der Recall-Abruf bleibt nach Nachrichtenfeld `Sent` gefiltert; die
Definition von `RecallSummary.Timestamp` beweist nicht, dass der zuvor
gescheiterte Portalfilter jetzt funktioniert.

`get_url_threat_overview`: `hours_back` ist optional (1–8760). Ohne diesen
Parameter bleibt die URL-Liste zeitlich ungefiltert. Ergebnisfelder:
`period_start_utc`, `period_basis` (`url_last_seen` oder `all_time`) und
`limitations`. Nur die URL-Liste und ihr Trefferzähler erhalten den
Zeitraumfilter. `file_extensions` und Besuchszähler sind Gesamtwerte.
Ab v0.1.1 ist `unique_urls_total` standardmäßig `null`; nur mit
`include_global_total=true` wird der aufwendige globale Zähler abgerufen.
`global_total_requested` zeigt, ob er angefordert wurde; Fehler stehen in
`errors`. `Risk > 0` beweist weder Malware noch Phishing.

Die Übersicht ist keine vollständige Liste betroffener Mails: `LastSeenOn`
ist nicht `MessageTrackSummaries.Sent`. Eine leere Übersicht beweist
keine Abwesenheit betroffener Mails. Für Klickbelege `UrlVisits.UrlId`
exakt mit `Urls.Id` verknüpfen; ein gleicher Hash verknüpft einen Klick
nicht mit jeder Mail. `UrlVisits.IsMalicious` belegt keine individuelle
Blockierung; Gesamtzähler schließen direkte Zugriffe nicht aus. Aktuelle
Klassifikationen müssen nicht der Einstufung zum Mailzeitpunkt entsprechen.
Paging, fehlende Daten und Aufbewahrung beachten.

Breite `$expand`-Abfragen auf `Urls` und `UniqueUrls` werden bei
Timeouts und vorübergehenden HTTP-Fehlern ab v0.1.1 nicht wiederholt.
Stattdessen gezielt URL-Instanzen, `UrlVisits` und Nachrichtendaten getrennt
in kleinen ID-Batches abfragen. HTTP 414 weist auf kleinere Batches hin.

OData-`select`/`order_by` erlauben ab v7.2 metadatenbestätigte Feldpfade wie
`MessageTrackSummary/Sent` und komplexe Felder wie `Summary/Timestamp`.
Unbekannte Unterfelder werden lokal gemeldet. Collection-Pfade brauchen
entsprechende OData-Ausdrücke, nicht einfach `/Sent`. Eine syntaktisch
korrekte Abfrage kann vom Portal trotzdem abgelehnt werden.
Feldtypen beachten: OData v4 verwendet für GUID-Literale keinen
`guid'...'`-Präfix; Strings dagegen müssen in einfache Anführungszeichen.
Für Filter und Aktionen sind `Name` und die tatsächlichen Metadaten maßgeblich,
nicht erfundene Felder wie `Action` oder ein unbestätigtes top-level `Sent`.

Ab v0.1 wird bei `query_message_tracking(apply=...)` ein angegebener
`filter_expression` als `filter(...)/` vor `apply` gesetzt (vorher still
ignoriert). `select`, `order_by` und `expand` wirken mit `apply` nicht und
werden als `ignored_options` gemeldet. Die Antwort ist auf 32.000
JSON-Zeichen begrenzt: `row_count` = Zeilen vom Portal, `returned_rows` =
ausgegebene Zeilen, `response_size_limited=true` mit `hint` bei Kürzung.
Nicht nach Freitextfeldern wie `Operation/Data` gruppieren.
`MessageTrackSummaries`-Abfragen immer mit `Sent`-Zeitraum stellen;
reine Adressfilter dauerten im Portal-Log 6–7 s je Aufruf.

### 6.4 Sandbox-Belege ab v7.5

`get_sandbox_analyses(hours_back=24, top=25, skip=0)` filtert nach
`MessageOperations.Created` und `Operation/Type eq 'SandboxAnalysis'`.
`hours_back` erlaubt 1–8760; `top` 1–200, höchstens `NSP_MAX_RESULTS`.
`skip` wird auf mindestens 0 begrenzt. `period_basis="operation_created"`
ist ausdrücklich nicht der Versandzeitpunkt `Sent`.

`value` enthält ab v7.6 kompakte Zeilen mit `Id`, `MessageTrackId`,
`Created`, `operation_type`, `parsed_data` und `parse_error` sowie, falls vorhanden,
`MessageTrackSummary` mit Absender, erstem Empfänger, Status und
optionalem konfiguriertem Tracking-Link. Alle Sandbox-Ausgänge werden
geliefert. Für die Antwort `sandboxAnalysisStatus` und
`sandboxAnalysisResults` mit tatsächlichem `fileName`, `status` und
`action` lesen. `recipients` im Operation-JSON können die dort geprüften
Empfänger belegen; `FirstRecipient` ist dagegen keine vollständige Liste.
Nichts aus fehlenden Feldern ergänzen. Gültiges Operation-JSON wird nur
einmal unter `parsed_data` ausgegeben; ungültiges bleibt als `raw_data`
sichtbar. Keine vollständige Summary oder doppelte JSON-Kopie im Chat.

`row_count` zählt Operationen, keine eindeutigen Nachrichten oder
Malware-Fälle; `malware_case_count` bleibt `null`.
`has_more`, `truncated` und `next_skip` markieren weitere Seiten.
Beide Operation-Tools begrenzen die Antwort auf 32.000 JSON-Zeichen,
gemessen mit Einrückung und Unicode-Escapes. Nur ganze Zeilen werden
ausgegeben; `response_size_limited=true` zeigt größenbedingt verkürzte
Seiten. Exakt `next_skip` übernehmen, nicht um angefordertes `top`
erhöhen. Ein einzelner zu großer Datensatz erzeugt einen Fehler statt
einer gekürzten oder leeren Erfolgsausgabe.
Es gibt keinen Snapshot über mehrere Abrufe. Ungültige Typ-/Zeitdaten
werden als Fehler abgewiesen, fehlerhafte JSON-Daten als
`status="incomplete"` mit `issues` gemeldet.

`get_message_operations(message_id, top=100, skip=0)` liefert weiterhin
Originalzeilen mit `Operation.Type`/`Operation.Data` und `parsed_data`
für sämtliche Verarbeitungsschritte einer bekannten Mail;
Nachrichten-ID muss positiv sein, `top`/`skip` wie oben. Die
Nachrichtenzuordnung wird geprüft. `diagnose_message` ergänzt
`operations` in beiden Abrufwegen und `evidence_limits` mit den
vorhandenen Aufbewahrungsflags. Fehlende Operationen/Details sind kein
Beweis, dass keine Prüfung stattfand.

`malwareScan`/`MalwareScan` bezeichnet Antivirus, nicht Sandbox.
`Unknown`, Timeout oder Upload ist kein Schadsoftwarefund;
`Heimdall` allein ebenfalls kein Sandbox-Beweis. Ein allgemeiner
Antivirus-Treffer macht nicht automatisch alle Anhänge infiziert.

Ab v0.1.8 liest `get_sandbox_analyses(..., only_detections=true)` eine
begrenzte Seite aller Sandbox-Operationen und prüft die Funde lokal.
`top` begrenzt die geprüften Operationen, nicht die Anzahl der Funde;
`scanned_operations_on_page` gibt die tatsächlich geprüfte Anzahl an.
`row_count` zählt zurückgegebene Zeilen, einschließlich nicht lesbarer
Operationen. Auch bei einer leeren Seite `next_skip` folgen, solange
`has_more=true`; andernfalls ist die Fundsuche unvollständig. Viele Seiten
können langsam sein. Jede zurückgegebene Zeile erhält
`sandbox_detection` mit `confirmed`, `sandbox_status` und
`infected_files` (`file_name`, `status`, `action`). `confirmed=true` gilt
nur bei Dateistatus `Infected` oder `sandboxAnalysisStatus`
`PermanentlyRejected`; ungültiges JSON bleibt als unvollständiger Beleg
sichtbar und ist kein bestätigter Fund.
`confirmed_detections_on_page` zählt bestätigte Zeilen der Seite.
Ohne den Parameter bleibt das Verhalten unverändert.
Ab v0.1.9 werden Nichttreffer vor der Anwendung des Antwortgrößenlimits
ausgesondert. `scanned_operations_on_page` und `next_skip` beziehen sich
weiterhin auf die Position im ursprünglichen Scan.

`query_message_tracking` wiederholt einen Lesetimeout bei `$apply` auf
`MessageOperations` nicht automatisch: Solche Abfragen können sehr teuer
sein. Für Sandbox-Funde bevorzugt das Fachtool nutzen; andere Analysen
mit kleineren Zeiträumen oder gezielten Filtern erneut versuchen. Ein
Timeout ist kein Nullergebnis.
Auch `$apply` auf `Recalls` wird nach HTTP-Fehlern nicht identisch
wiederholt. Für Zählungen nach Nachrichtendatum `get_message_statistics`
mit `group_by=["WasRecalled"]` nutzen: Tracking-Zeilen, keine Recall-Ereignisse.
Bei `query_message_tracking(entity_set="Recalls", count_only=true)` wird
HTTP 500 nicht automatisch wiederholt; 429 und Transportfehler behalten
ihre konfigurierten Wiederholungen. Ist kein serverseitiger Zähler verfügbar,
wird ein Fehler statt einer möglicherweise abgeschnittenen lokalen Zählung
geliefert.

`$apply` auf `UrlVisits` wiederholt Lesetimeouts standardmäßig nicht.
Die Abfrage zeitlich und fachlich eingrenzen; eine Wiederholung kann mit
`retry_url_visits_timeout=true` und den konfigurierten `NSP_RETRIES`
ausdrücklich aktiviert werden. Jeder Versuch kann bis zum konfigurierten
Timeout (standardmäßig 30 Sekunden) dauern; bei zwei Retries kann die
Abfrage also rund 90 Sekunden blockieren. Für breite Aggregationen die
Option ausgeschaltet lassen. Das gilt auch für `apply_page=true`.
`VisitedOn` ist der Besuchszeitpunkt, nicht `Sent` der Nachricht.
Ein Timeout bedeutet nicht, dass keine Treffer existieren.

`diagnose_message` gibt ab v0.1 erfolgreich geparste Operationen nur noch
als `parsed_data` aus (`Operation.Data` entfällt, `output_format` =
`parsed_only`). Ungültige Daten bleiben roh sichtbar.

Direkte `Operations`-Listen, Zähler und `$apply` sind gesperrt, weil
das Portal im Diagnosefall Filter und Limits ignorierte.
Für eigene Abfragen `MessageOperations` mit gezieltem Filter und
`expand="Operation"` verwenden.
API-Fehler bleiben sichtbar; es gibt keinen unbegrenzten Ersatzscan.
`output_format` kennzeichnet die Ausgabeform beider Tools.

Der v7.5-Live-Export bestätigt den kombinierten Zeitfilter und Expand,
zeigte jedoch einen Chat-Kontextüberlauf nach erfolgreichem API-Abruf.
v7.6 reduziert die Daten pro Seite; der neue verschachtelte `$select`
wurde lokal mit Mocks geprüft, nicht erneut am Portal.
Nach dem Update einen neuen Chat starten und Tools neu laden. Ein
bereits überfüllter Verlauf bleibt überfüllt. Auch viele kompakte Seiten
können den Modellkontext ausschöpfen; keine beliebig lange Gesamtanalyse
als vollständig behaupten, wenn Seiten oder Belege fehlen.

### 6.5 Inhaltsfilter-Konfiguration ab v7.7

`analyze_content_filter_configuration(top=25, skip=0,
content_filter_set_id=None)` liest Filtereinträge mit Datei-/MIME-
Bedingungen sowie Sets/Aktionen parallel. `top` erlaubt 1–200, höchstens
`NSP_MAX_RESULTS`; `skip` mindestens 0. Die optionale Set-ID muss positiv
sein und wird anhand der Antwort kontrolliert. Keine Änderung der
Konfiguration und kein Abruf von Geheimnissen.

`basis="configuration_only"` kennzeichnet die Analyse. `value` enthält
Eintrags-ID, Set-ID, Namen, Reihenfolge `Index`, `filter_set`,
`conditions`, `ActionOnWebPortalMailsFallback` und
`actions_by_mail_class`. Dateiname, Mindest-/Maximalgröße, Archiv-`Scope`
und `mime_types` bleiben Originalbedingungen, keine automatisch
abgeleiteten Dateitreffer.

Die drei Mailklassen bleiben getrennt:
`ActionForUntrustedAndOutboundEMails`, `ActionForTrustedEmails`,
`ActionForWebPortalEmails`. Jede Bindung liefert `reference`,
`resolution` und gegebenenfalls `configuration` mit `AnalyzeInSandbox`,
`UploadToSandbox`, `MaliciousAttachmentAction` und Deep-File-Einstellungen.
Analyse, Upload und vorgesehene Behandlung bösartiger Anhänge sind
verschiedene Einstellungen.

Das Schema erklärt die Aktionsreferenzen als Strings, nicht als
Fremdschlüssel. Nur ein exakter eindeutiger Namensvergleich ergibt
`exact_name_candidate`; das ist ein Zuordnungskandidat, keine bewiesene
Wirksamkeit. `not_configured` bedeutet leeres Referenzfeld.
`unresolved`/`ambiguous` sowie unvollständiges verschachteltes Paging
erzeugen `status="incomplete"` und `issues`. Fehlende Sets sind ebenfalls
unvollständig. Keine automatische Auswertung des Fallbacks und keine
geratenen Referenzen.

Set-/Aktionskataloge werden je Seite einmal mit maximal 500 Zeilen
geladen. Bei ausgeschöpfter Grenze oder `nextLink` wird ausdrücklich
abgebrochen. Fehlende benötigte Bedingungen oder falsche
Elternzuordnungen führen zu einem Fehler, nicht zu „keine Bedingungen“.
Die Entity-Allowlist gilt auch für die verschachtelten Ressourcen.

`row_count`, `has_more`, `truncated`, `next_skip`,
`response_size_limited` und 32.000-Zeichen-Budget entsprechen den
Operation-Tools. Exakt `next_skip` übernehmen; ein einzelner zu großer
Eintrag erzeugt einen Fehler. Die Seiten bilden keinen Snapshot.
Viele eingebettete Bedingungen können trotz begrenzter Chat-Ausgabe
eine größere API-Antwort verursachen.

Wichtig: Diese Analyse belegt weder tatsächliche Sandbox-Funde noch,
dass eine aktive Mailregel das Set auswählt. Dafür Laufzeitdaten
beziehungsweise die tatsächliche Regelkonfiguration prüfen.
Die neue Kombination verschachtelter Abrufe ist lokal mit Mocks und
dem bereitgestellten Schema geprüft, nicht am Kundenportal.

Portaltest und Diagnose vom 06.11.2026 zeigten, dass das live gelieferte
`ContentFilterActions`-Schema und seine Aktionszeilen kein `Id` enthalten.
v7.7 scheiterte deshalb in der lokalen Schema-Validierung vor dem
Aktionsabruf. Ab v7.8 werden Aktionen nach `Name` gelesen und ohne
`Id` verknüpft; falls vorhanden bleibt `@odata.type` als `action_type`
erhalten. Die Zuordnung ist weiterhin nur ein Namenskandidat. Der
korrigierte kombinierte Abruf muss am Portal noch bestätigt werden.

### 6.6 Berechtigungshinweise ab v7.7

HTTP-403-Lesefehler enthalten, soweit die Metadaten verfügbar sind,
`permission_hint` mit `status`, `resource`, `operation="Read"` und
`claim_alternatives`. Jede Gruppe benötigt alle darin genannten
`Claims`; mehrere Gruppen sind Alternativen. Nur deklarierte
Leseanforderungen, keine Update-/Insert-Empfehlungen und keine
automatische Vergabe von Rechten.

Beispielsweise deklariert das gelieferte Konfigurationsschema
`read:productInfo` für `ProductInformation` und
`read:webPortalSettings` für `WebPortalSettings`.
Der Server liest diese Angaben dynamisch aus Metadaten, nicht aus
fest eingebauten Kundenwerten. Root-Read-Anforderungen beweisen keine
Rechte auf verschachtelte Aktionen; Token-Inhalte werden nicht geprüft.

`not_declared` bedeutet keine passende Deklaration,
`metadata_unavailable` einen fehlgeschlagenen Schemaabruf. In beiden
Fällen bleibt der echte 403 bestehen. Beim ersten Fehler kann ein
zusätzlicher Metadatenabruf entstehen; vorhandene Caches werden genutzt.
Keine Rekursion, falls `$metadata` selbst gesperrt ist.

Hinweise bleiben bei zwischengespeicherten Lesefehlern erhalten.
Teilanalysen können `permission_hints` erhalten; die Zugriffsübersicht
ergänzt `forbidden_permission_hints`, optionale Quellen behalten den
Hinweis bei `not_permitted`. Keine Claims oder Metadateninhalte im
datensparsamen Diagnose-JSONL.

### 6.7 Blockierungsgründe und Prozentanteile

`get_blocking_reasons` ergänzt je Filter den Anteil an allen ausgewerteten
SCL-Filterereignissen (`share_of_scoring_filter_hits_percent`) sowie die
Gesamtsumme (`scoring_filter_hit_total`). Für Nicht-Pass-Aktionen gelten
entsprechend `share_of_non_pass_action_events_percent` und
`non_pass_action_event_total`. Die Anteile beziehen sich jeweils auf alle
aggregierten Gruppen, auch wenn `top` nur einen Ausschnitt zurückgibt.

Diese Prozente sind Ereignisanteile, keine Prozente eindeutiger Nachrichten.
Mehrere Filter und Aktionen können zu derselben blockierten Nachricht gehören;
Treffer belegen daher weder einen alleinigen noch einen kausalen Ablehnungsgrund.
Sie nicht als „Anteil aller geblockten E-Mails“ oder als eindeutige
Engine-Verantwortung darstellen. `only_blocked=true` begrenzt die betrachteten
Ereignisse auf Nachrichten mit Status `PermanentlyBlocked`.

## 7. MIME-Auswertung für einen 14-Tage-PoC

Beispielparameter:

```json
{
  "hours_back": 336,
  "max_messages": 20000,
  "concurrency": 10,
  "max_attachments": 100000,
  "include_status": true
}
```

Das Tool besitzt keinen Nachrichtenrichtungsfilter. „Nur ausgehend“
ist nur dann eine passende Beschreibung, wenn dies durch das PoC-Routing
für den gesamten untersuchten Zeitraum sichergestellt ist.

Wichtige Ergebnisfelder:

- `results`: MIME-Typ, `attachment_count`, `message_count`, `total_size_bytes`.
- `status`, `method`, `limitations`: Vollständigkeit und Erhebungsweg.
- `messages_scanned`: bei Aggregation Anzahl im Zeitraum, nicht einzeln geladene Mails.
- `messages_with_attachments`, `total_attachments`, `mime_type_count`.
- `period_start_utc`, `hours_back`, `message_limit_reached`.
- `period_end_utc`: exklusives Ende; optional festgelegt mit `end_utc`.
- Bei `include_status=true`: `message_status_counts` zählt Anhänge je
  Status der übergeordneten Nachricht, nicht Einzelurteile über Anhänge.
  MIME-Summen und Statusgruppen stammen aus derselben Gruppierung; Größe
  und Anzahl eindeutiger Nachrichten je Typ werden über die Statusgruppen
  summiert. Eine Nachricht gehört genau einem Tracking-Status an. Bei
  fehlgeschlagener Statusgruppierung ist `status=incomplete`; der Rückfall
  kann MIME-Summen ohne Statusaufschlüsselung liefern. Andere Gesamtzähler
  werden separat abgefragt und sind kein gemeinsamer Datenbank-Snapshot.
  Gibt der Server für eine Aggregation `@odata.nextLink` zurück, wird sie
  nicht als vollständig ausgegeben; ein Fehler beziehungsweise Rückfall
  macht die Grenze sichtbar.

Bei vereinfachter Aggregation können Nachrichtenzahl pro MIME-Typ oder
Größensummen fehlen. Fehlende Werte sind nicht null Anhänge bzw. null Bytes.
`message_limit_reached=false` allein beweist keine vollständige Auswertung.
Im direkten Anhangscan kann auch eine Anhangsgrenze zur Teilauswertung führen.

`max_messages` betrifft den nachrichtenweisen Rückfallweg.
Eine erfolgreiche Aggregation ist nicht automatisch auf 20.000 Nachrichten
beschränkt. Die Summe der Nachrichtenzahlen pro MIME-Typ ist wegen mehrfacher
Typen pro Nachricht kein allgemeiner Ersatz für `messages_with_attachments`.

Das MIME-Format allein belegt weder Schadsoftware noch aktiven Inhalt.
Ausgangsverkehr deckt nicht alle eingehenden oder saisonalen Geschäftsprozesse ab.

## 8. Fehler und Health-Check richtig lesen

| Befund | Bedeutung / nächste Handlung |
|---|---|
| Keine MCP-Verbindung | Prozess, HTTP-URL, Port, Host-/Container-Netzwerk und Firewall prüfen |
| HTTP 401 | Key/Token und Portal-Authentifizierung prüfen; nie Token zur Analyse teilen |
| HTTP 403 / `not_permitted` | Zugriff fehlt; Berechtigungen oder Produktkontext prüfen |
| HTTP 404 | Objekt/Endpunkt nicht verfügbar; Namen nicht weiter raten |
| HTTP 400 / `invalid_query` | Feldnamen, Datentypen, Enum-/Filter-Syntax anhand Schema prüfen |
| `action_not_allowlisted` | Aktion absichtlich gesperrt; nicht automatisch Schreibrechte erweitern |
| Transportfehler | Verbindung/Portalreaktion prüfen; v7 loggt die Fehlerklasse |
| `incomplete` | Mindestens eine benötigte Prüfung/Datenaufnahme unvollständig |
| Health-Check `critical` | Vollständigen Befund prüfen; nicht mit Serverabsturz gleichsetzen |

Nach Berechtigungsänderungen bei demselben verwendeten Key kann
`get_api_access_overview(refresh=true)` neu prüfen. Ein neuer Key in `.env`
erfordert einen Serverneustart.

Der Health-Check kann unter anderem wegen Error-Issues oder deaktiviertem
Tenant `critical` melden. HTTP 403 auf einer optionalen Quelle wird nicht
allein als kritischer Systemfehler gewertet. Im Diagnose-Log stehen ab v7
die feste Kategorie (`check`) und der Schweregrad; Detailinhalt im
Tool-Ergebnis lokal prüfen.

Ab v0.1.4 werden die Beispielnachrichten ohne breiten `$expand` geladen;
Filter, Aktionen und Zustellversuche folgen gezielt je Nachricht. Mit
`blocking_samples=0` entfallen diese Abfragen. Scheitern einzelne
Belegabfragen, nennt der Health-Check die Einschränkung und zeigt ohne
kritischen Befund `incomplete`. `not_permitted`-Quellen bleiben ungeprüft, auch wenn
der Gesamtstatus `healthy` lautet.

Die Regelanalyse versucht zunächst reichhaltige, dann einfachere Aggregation.
Ab v7.1 werden optionale Varianten nur einmal versucht; bei HTTP 400/500/501
oder Transportfehlern wird vereinfacht. Die letzte Variante verwendet
weiterhin normale GET-Wiederholungen. Scheitern alle Varianten, bleibt der Scan erhalten.
Der Erfolg der einfacheren Variante auf dem realen Portal ist noch zu bestätigen.

## 9. Diagnose-Logs bereitstellen

Standardpfad:

```text
C:\nsp-mcp\logs\nsp-diagnostics.jsonl
```

Die aktive Datei plus `.1` bis `.4` enthalten ungefähr maximal 25 MiB;
`.1` ist die neueste Sicherung. Eine Serverinstanz pro Dateipfad verwenden.

Enthalten sind Zeitstempel, Build-/Schemaversion, zufällige Aufruf-ID,
Toolname, Laufzeit, API-Anzahl, Statuscodes, Retry-/Cache-Zähler,
Datensatzanzahlen, feste Fehlerklassen und Befundkategorien.
Query-Optionen werden ohne ihre Werte protokolliert.

Nicht enthalten sind Tokens, Hosts, Argumentwerte, Maildaten, vollständige
API-Antworten und freie Fehlertexte. Diese Zusage gilt für das eigene
Diagnose-Log, nicht für fremde FastMCP-/Uvicorn-Konsolenmeldungen.
Auch technische Betriebsdaten nur mit berechtigten Personen teilen.

Für Analyse typische Fragen durchführen, die Datei vor Weitergabe prüfen
und aktive Datei plus relevante Sicherungen bereitstellen.
Keine `.env`, API-Keys oder unbereinigten Konsolendumps hochladen.
Fehlende Schreibrechte oder voller Speicher werden explizit gemeldet.

## 10. Prüfung nach einem Update

1. Server starten und `server_capabilities` aufrufen.
2. Eine bekannte Nachricht suchen und diagnostizieren.
3. MIME-Statistik für einen kleinen Zeitraum auswerten.
4. Regelanalyse und Health-Check durchführen; Grenzen/Befunde beachten.
5. Im Log Build-Version und verwendete Aggregations-/Scan-Methode prüfen.

Entwicklungstests, wenn das Repository einschließlich `tests` vorliegt:

```powershell
Set-Location C:\nsp-mcp
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

v0.1.9 wurde mit Mocktests sowie zwei benachbarten 14-Tage-Zeiträumen,
MIME-Statusaggregation und zwei fortgesetzten Sandbox-Seiten an einem
Live-Portal geprüft. Ein vollständiger Live-Scan wurde nicht durchgeführt.
v0.1.10 wurde mit Mocktests sowie einem Live-Metadatenabruf und
richtungsgefilterten Statistikabfragen geprüft. Die fachliche Zuordnung
wurde vom Anwender bestätigt, nicht durch diese Abfragen unabhängig belegt.
v0.1.11 wurde mit Mocktests und Live-Abfragen für MIME-Gruppen zweier
aufeinanderfolgender Sieben-Tage-Zeiträume, Recall-Zähler und einen
URL-Timeout geprüft. Die Live-Recall-Zählung war erfolgreich; ein
HTTP-500-Fehler wurde dafür mit Mocks geprüft.
v0.1.12 wurde mit Mocktests und einem Live-Abgleich einer mehrseitigen
Senderstatistik mit einer unabhängigen Zählung geprüft. Bei einem längeren
Live-Zeitraum wurden trotz Sortierung doppelte Gruppen erkannt und die
Auswertung abgebrochen. Status-, TLS-, Richtungs- und Regelgruppierungen
wurden ebenfalls live getestet.
v0.1.13 wurde mit Mocktests einschließlich des Top-N-Lookahead und der
unabhängigen Gesamtzählung geprüft.
v0.1.14 ergänzt Ereignisanteile für Blockierungsgründe und wurde mit Mocktests
sowie Live-Abfragen für benachbarte Sieben-Tage-Zeiträume geprüft. Die Live-
Top-20-Sendergruppierung wurde nach Anzahl absteigend zurückgegeben; Status-,
Richtungs-/TLS-, Recall-, Blockierungs- und MIME-Aggregationen waren
erfolgreich. Zwei Sandbox-Seiten mit je 50 geprüften Operationen hatten weitere
Seiten; dies war kein vollständiger Sandbox-Scan. Der URL-Überblick war
erreichbar, ist aber wegen `LastSeenOn` und Lebenszeitzählern kein Nachweis
für blockierte Links im Nachrichtenzeitraum. Separate Live-Abfragen bilden
keinen Snapshot und können sich während des Laufs verändern.
Mock-Tests ersetzen
keinen produktiven API-Test. Exakte NSP- und Paketversionen sowie lokale
Netzwerk-/Berechtigungseinstellungen können das Verhalten beeinflussen.

## 11. Aktualisierung der Dokumentation

Bei jedem neuen Build werden Versionshistorie, Versionsstand und alle
betroffenen Betriebs-/Toolabschnitte zusammen mit dem Code aktualisiert.
Die Regel ist in `AGENTS.md` für zukünftige Repository-Arbeiten hinterlegt.
Reine Dokumentationsänderungen erhöhen die Server-Buildnummer nicht.
