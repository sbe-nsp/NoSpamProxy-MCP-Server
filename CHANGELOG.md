# Versionshistorie

Dieses Repository beginnt mit einem neuen Git-Verlauf. Die folgenden
Einträge dokumentieren frühere Builds und Vorgänge aus dem bisherigen
Repository; dort erwähnte Releases und Rückfallversionen sind hier nicht
automatisch vorhanden.

## v0.1.14 – 2026-12-16 10:05 UTC

- `get_blocking_reasons` ergänzt pro Filter den Prozentanteil an allen
  ausgewerteten SCL-Filterereignissen und pro Nicht-Pass-Aktion den Anteil an
  allen Nicht-Pass-Aktionsereignissen. Die jeweiligen Gesamtsummen bleiben
  auch bei begrenzter `top`-Ausgabe vollständig.
- Die Toolantwort und Dokumentation stellen ausdrücklich klar: Ereignisanteile
  sind keine Anteile eindeutiger blockierter Nachrichten; Filtertreffer und
  Aktionen belegen keine alleinige oder kausale Ursache der Ablehnung.
- Kompatibilität: 31 Tools, Parameter, `.env` und Installationsschritte
  unverändert. `get_blocking_reasons` erhält vier additive Felder:
  `scoring_filter_hit_total`, `non_pass_action_event_total` und die
  Prozentfelder `share_of_scoring_filter_hits_percent` sowie
  `share_of_non_pass_action_events_percent`. Server neu starten und
  Toolbeschreibung sowie OpenWebUI-Wissensbasis aktualisieren.
- Validierung: fokussierter Mocktest für Prozentnenner trotz `top`-Kürzung
  und Ereignis-/Kausalitätsgrenzen; vollständige Testsuite mit 118 Tests
  bestanden, Python-Syntaxprüfung erfolgreich. Live v0.1.13 geprüft:
  `$orderby=n desc` wurde für
  Top-20-Sendergruppierungen akzeptiert und die Ergebnisse waren absteigend
  sortiert; Status-, eingehende/ausgehende TLS-, Recall-, Blockierungs- und
  MIME-Abfragen für angrenzende Sieben-Tage-Zeiträume waren erfolgreich.
  Zwei Sandbox-Seiten mit je 50 geprüften Operationen hatten weitere Seiten
  und waren keine vollständige Fundsuche. Die URL-Übersicht ist keine
  zeitbezogene Liste geblockter Links. Separate Live-Abfragen bilden keinen
  Snapshot; dabei beobachtete Zählabweichungen sind daher keine
  widersprüchlichen Snapshot-Messungen.

## v0.1.13 – 2026-12-16 09:53 UTC

- `get_message_statistics` sortiert Gruppen serverseitig nach Anzahl
  (`n desc`) und lädt höchstens `top + 1` Gruppen statt alle Gruppen
  seitenweise abzurufen. Dadurch wird der im Diagnose-Log sichtbare
  10.000-Gruppen-Abbruch bei hochkardinalen Statistiken vermieden.
- Bei abgeschnittenen Ergebnissen wird `total_messages` separat gezählt,
  damit Gruppen-Prozente weiterhin den gesamten gefilterten Datenbestand
  als Nenner verwenden. `group_count` ist dann `null`; das neue Feld
  `group_count_lower_bound` gibt die bekannte Mindestzahl an Gruppen an.
  `top=500` bleibt konservativ als abgeschnitten markiert, wenn genau 500
  Gruppen zurückkommen, da die API-Höchstgrenze keine Lookahead-Gruppe zulässt.
- Diagnoselogs unterscheiden mehrere interne Aggregationsfehler nun mit
  spezifischen Codes. Die Beschreibung für optionale UrlVisits-Retries warnt
  deutlicher vor mehrfachen langen Timeouts; das Standardverhalten bleibt
  unverändert (keine Wiederholung von Lesetimeouts).
- Kompatibilität: 31 Tools, `.env` und Abhängigkeiten unverändert.
  Bei abgeschnittenen `get_message_statistics`-Ergebnissen ändert sich
  `group_count` von einer exakten Zahl zu `null`; Verbraucher können
  `group_count_lower_bound` verwenden. Server neu starten und
  OpenWebUI-Toolliste sowie Wissensbasis aktualisieren.
- Validierung: gezielte Mocktests für serverseitige Sortierung, Lookahead,
  unabhängige Gesamtzählung, abgeschnittene Ergebnisse, Fehler der Count-
  Abfrage und bisherige Fallbacks; vollständige Testsuite mit 117 Tests.
  Kein Live-Portal-Test dieser Änderung: Die `$orderby`-Sortierung eines
  Aggregat-Alias wurde gegen den NoSpamProxy-Endpunkt nicht live verifiziert.
  Die HTTP-400-Fehler bei `Recalls` konnten ohne konkrete Filter und
  API-Fehlermeldungen nicht weiter eingegrenzt werden.

## v0.1.12 – 2026-12-15 12:58 UTC

- `get_message_statistics` verarbeitet servergesteuerte Aggregationsseiten
  mit Sortierung nach allen Gruppierungsfeldern. Vor der Berechnung von
  Summen und Prozenten wird bei mehrseitigen Ergebnissen die Gruppensumme
  mit einer unabhängig abgefragten Nachrichtenanzahl verglichen.
- Fortsetzungen sind auf den erwarteten HTTPS-Ursprung, EntitySet-Pfad,
  unveränderte Abfrage und den nächsten Offset beschränkt. Ungültige Seiten,
  doppelte Gruppen, abweichende Gesamtzahlen sowie mehr als 10.000 Gruppen
  oder 32 Seiten führen zu einem Fehler statt zu unvollständigen Ergebnissen.
  Separate Abfragen bilden keinen Datenbank-Snapshot; ein bestandener
  Zählvergleich beweist keine unveränderte Datenlage.
- Andere Aggregationen und `query_message_tracking` folgen serverseitigen
  Aggregationsfortsetzungen weiterhin nicht automatisch.
- Kompatibilität: 31 Tools, `.env` und Abhängigkeiten unverändert. Server
  neu starten, Tool-Liste und OpenWebUI-Wissensbasis aktualisieren.
- Validierung: Mocktests für mehrseitige Ergebnisse, Prozentwerte,
  fehlerhafte Fortsetzungen, doppelte Gruppen und abweichende Zählungen.
  Live wurde eine mehrseitige Senderstatistik eines einstündigen Zeitraums
  mit einer unabhängigen Zählung abgeglichen; Status-, TLS-, Richtungs- und
  Regelgruppierungen wurden ebenfalls geprüft. Bei einem längeren Live-Zeitraum
  traten trotz Sortierung doppelte Gruppen auf; diese bleiben ein Fehler.
  Die HTTP-400-Ursachen aus dem Diagnose-Log konnten ohne konkrete Filter
  und API-Fehlermeldungen nicht bestimmt werden. Ein Timeout ist weiterhin
  kein Nachweis für fehlende Treffer.

## v0.1.11 – 2026-12-14 15:19 UTC

- MIME-Typen und zugehörige Nachrichtenstatus entstehen bei
  `include_status=true` aus einer gemeinsamen Aggregation statt zwei
  zeitlich getrennten Abfragen. Summen und Statusgruppen sind dadurch
  konsistent; andere Gesamtzähler bleiben separate Abfragen. Bei nicht
  unterstützter Statusgruppierung wird ein unvollständiger Rückfall mit
  MIME-Summen ohne Statusgruppen angeboten.
- Serverseitige `@odata.nextLink`-Fortsetzungen bei Aggregationen werden
  nicht mehr als vollständiges Ergebnis unterschlagen.
- `UrlVisits`-Aggregationen wiederholen Lesetimeouts standardmäßig nicht;
  `retry_url_visits_timeout=true` aktiviert die konfigurierten Retries.
  Ein Timeout bleibt ein Fehler, kein Nullergebnis.
- `Recalls`-Zählungen wiederholen HTTP 500 nicht automatisch und fallen
  bei nicht unterstützter Zählung nicht auf einen begrenzten lokalen Scan
  zurück. Hilfetexte unterscheiden Recall-Ereignisse von nachrichtenzeit-
  bezogenen Tracking-Zeilen und erklären das komplexe Feld `Summary`.
- Kompatibilität: 31 Tools und `.env` unverändert; der optionale
  Toolparameter und das Timeout-Verhalten sind neu. Server neu starten,
  OpenWebUI-Tools und Wissensbasis aktualisieren.
- Validierung: Mocktests für Gruppierungen, Fehler, Fortsetzungen und
  Retry-Verhalten. Live zwei feste Sieben-Tage-MIME-Vergleiche mit der
  bisherigen Gruppierung abgeglichen, Recall-Zählung erfolgreich und
  einen URL-Lesetimeout nach einem statt drei Versuchen geprüft. Der
  ursprüngliche Recall-HTTP-500 wurde nicht live reproduziert.

## v0.1.10 – 2026-12-14 14:09 UTC

- Die vom Anwender bestätigte Nachrichtenrichtung wird eindeutig dokumentiert:
  `WasReceivedFromRelayServer=false` bedeutet eingehend, `true` ausgehend.
  Eine gegenteilige API-Metadatenbeschreibung ist falsch. Die bestehenden
  Filter bleiben unverändert.
- `get_message_tracking_metadata` bewahrt die Originalbeschreibung und
  ergänzt bei diesem Feld einen korrigierenden Interpretationshinweis.
  Toolbeschreibungen, Serverfähigkeiten und Statistikantworten nennen
  statt einer ungeklärten Warnung die bestätigte Zuordnung.
- Kompatibilität: 31 Tools, `.env`, Abhängigkeiten und Filter unverändert.
  Server neu starten und OpenWebUI-Tool-Liste sowie Wissensbasis aktualisieren.
- Validierung: Mocktests für beide Richtungsfilter, Statistik-Hinweise und
  den Metadatenabruf; live Metadatenhinweis und richtungsgefilterte
  Statistikabfragen geprüft. Die fachliche Zuordnung wurde vom Anwender
  bestätigt, nicht durch diese Abfragen unabhängig nachgewiesen.

## v0.1.9 – 2026-12-14 14:01 UTC

- Sandbox-Fundsuche sortiert Nichttreffer vor dem Antwortgrößenlimit aus;
  `top`, `scanned_operations_on_page` und `next_skip` beziehen sich weiter
  auf die Rohoperationen. Leere Seiten können weitere Treffer haben.
- `get_message_statistics`, `get_blocking_reasons`, `get_mime_type_statistics`,
  `get_recalled_messages` und `get_sandbox_analyses` akzeptieren optional
  `end_utc` für feste Vergleichszeiträume. Die obere Zeitgrenze ist nun
  exklusiv; bestehende Aufrufe ohne Parameter verwenden den Aufrufzeitpunkt.
- `get_mime_type_statistics(include_status=true)` gruppiert Anhänge nach
  Nachrichtenstatus, nicht nach individuellem Anhangsurteil. Fehlende oder
  inkonsistente Statusgruppen werden als unvollständig ausgewiesen.
- `$apply` auf `Recalls` wird bei HTTP-Fehlern nicht identisch wiederholt.
  Für nach Nachrichtenzeit gezählte Recall-Kandidaten die Gruppierung nach
  `WasRecalled` verwenden; das zählt keine Recall-Ereignisse.
- Reporthinweise erläutern TLS-Aussagegrenzen, Ergebnisqualität und die
  ungeklärte Abweichung zwischen Richtungszuordnung und Portalmetadaten.
  Die bestehende Zuordnung wurde nicht verändert.
- Kompatibilität: 31 Tools, `.env` und Abhängigkeiten unverändert. Server
  neu starten, Tool-Liste und OpenWebUI-Wissensbasis aktualisieren.
- Validierung: Mocktests für Paging, Zeitfenster, MIME-Gruppen und Fehler;
  live zwei angrenzende 14-Tage-Zeiträume, MIME-Statusgruppen und zwei
  Sandbox-Seiten geprüft. Kein vollständiger Live-Scan.

## v0.1.8 – 2026-12-14 13:37 UTC

- Sandbox-Fundsuche liest begrenzte Seiten ohne langsamen Textfilter und
  prüft Funde lokal anhand der Operationen. Leere Ergebnisseiten können
  weitere Treffer haben: `next_skip` bis zum Ende folgen. Die neue Angabe
  `scanned_operations_on_page` zählt geprüfte Vorgänge, nicht Funde.
- Fehlerhafte Operationen bleiben sichtbar; eine größenbedingt verkürzte
  Seite behält die Kennzeichnung `response_size_limited`.
- `MessageOperations`-Aggregationen werden bei einem Lesetimeout nicht
  mehrfach identisch wiederholt; der Fehler empfiehlt eine engere Abfrage.
  Andere Fehler und Abfragen behalten ihre bisherigen Wiederholungsregeln.
- Kompatibilität: 31 Tools, `.env` und Abhängigkeiten unverändert. Server
  neu starten und OpenWebUI-Tool-Liste sowie Wissensbasis aktualisieren.
- Validierung: Mocktests für leere Seiten, Fortsetzung, Größenlimit,
  fehlerhafte Belege und Timeout; Live-Portaltest mit zwei fortgesetzten
  Sieben-Tage-Seiten erfolgreich. Kein vollständiger Live-Scan durchgeführt.

## v0.1.7 – 2026-12-10 09:49 UTC

- `query_message_tracking` unterstützt optional `apply_page=true` für
  serverseitig sortierte und paginierte `$apply`-Gruppierungen. `order_by`
  muss alle Gruppierungsschlüssel enthalten; `next_skip` berücksichtigt
  auch durch das 32.000-Zeichen-Budget verkürzte Seiten.
- Die Gesamtzahl der Gruppen ist unbekannt. Sich ändernde Daten können
  Offset-Seiten verschieben; servergesteuerte `@odata.nextLink`-Fortsetzungen
  werden ausdrücklich als nicht unterstützt gemeldet. Ohne `apply_page`
  bleibt das bisherige Verhalten erhalten.
- Sandbox-Verzögerungen: Temporäre Sandbox-Ablehnung anhand der
  `SandboxAnalysis`-Operation belegen; `MessageId` allein beweist weder
  eine eindeutige Zuordnung noch eine vollständige Wiederholungsfolge.
  Teilmengen und nicht zugeordnete Fälle nicht als Gesamtdurchschnitt ausgeben.
- Kompatibilität: 31 Tools, `.env` und Abhängigkeiten unverändert.
  Server neu starten und OpenWebUI-Tools sowie Wissensbasis neu laden.
- Validierung: 80 Mocktests und Syntaxprüfung erfolgreich; Live-Portaltest
  mit zwei sortierten, überschneidungsfreien Aggregationsseiten erfolgreich.
  Kein vollständiger Live-Scan und kein Gesamtdurchschnitt ermittelt.

## Repository-Bereinigung – 2026-12-07 13:38 UTC

- Alte Serverdateien und `old/` aus dem aktuellen Repository-Stand entfernt;
  `mcp-server.py` bleibt unverändert auf v0.1.6. Git-Historie und bestehende
  Releases bleiben erhalten.
- Entwicklungsanweisungen und Dateilisten auf eine aktuelle Serverversion
  umgestellt; der optionale Probe-Bericht wird von Git ignoriert.
- Die folgenden historischen Rückfall- und Pfadangaben beschreiben den
  jeweiligen damaligen Stand und gelten nicht für den aktuellen Dateibaum.

## v0.1.6 – 2026-12-07 13:30 UTC

- README als kompakte FastMCP-Installations- und Betriebsanleitung neu
  erstellt; die bisherigen README-Patchnotes stehen vollständig im Release.
- `.env.example` enthält alle Servereinstellungen mit Platzhaltern und
  sicherer lokaler Bind-Adresse. Die persönliche `.env` bleibt ignoriert.
- Repository unter Apache License 2.0 gestellt. Die Diagnoseversion lautet
  v0.1.6; Serverfunktionen, Tool-Schnittstellen und Abhängigkeiten sind
  unverändert. Rückfall: `mcp-server-v0.1.5.py`.
- Update: vorhandene `.env` beibehalten, Server neu starten und
  OpenWebUI-Tools neu laden.
- Validierung: 77 Mocktests; FastMCP-CLI und lokaler MCP-Endpunkt mit
  Platzhalterkonfiguration geprüft. Kein Live-Portaltest durchgeführt.

## v0.1.5 – 2026-12-06 21:33 UTC

- `search_messages` und `count_messages` unterstützen `query.direction`,
  `get_message_statistics` unterstützt `direction`: `incoming` filtert
  `WasReceivedFromRelayServer eq false`, `outgoing` filtert auf `true`.
- Die Zuordnung ist in Toolbeschreibungen, Serverfähigkeiten und der
  OpenWebUI-Wissensbasis hinterlegt. Ohne Richtung bleibt die Abfrage
  ungefiltert; bestehende Aufrufe und Abhängigkeiten bleiben kompatibel.
- Server neu starten und OpenWebUI-Tools neu laden. Die aktualisierte
  Wissensbasis in OpenWebUI ersetzen; Rückfall: `mcp-server-v0.1.4.py`.
- Validierung: 77 Mocktests einschließlich Empfänger-Rückfall und
  ungültiger Richtungen erfolgreich. Kein Live-Portaltest durchgeführt.

## v0.1.4 – 2026-12-02 19:47 UTC

- Der Health-Check lädt Beispielnachrichten ohne breiten `$expand` und
  ruft Filter, Aktionen und Zustellversuche gezielt pro Nachricht ab.
  Mit `blocking_samples=0` entfällt der Beispielabruf vollständig.
- Fehlende Einzelbelege erscheinen in `limitations` und führen ohne
  kritischen Befund zu `overall_status=incomplete`; Ergebnisse mit
  Fehlern bleiben sichtbar.
- Bestehende Toolnamen, Parameter und Abhängigkeiten bleiben unverändert.
  Server neu starten und OpenWebUI-Tools neu laden. Rückfallversion:
  `mcp-server-v0.1.3.py`.
- Validierung: 75 Mocktests und Syntaxprüfung erfolgreich. Im lesenden
  Live-Test benötigte der Health-Check 7,68 Sekunden und diagnostizierte
  drei Beispiele vollständig; mehrere optionale Konfigurationsquellen
  waren mangels Berechtigung nicht prüfbar. Die vereinfachte
  Statistikaggregation lieferte Ergebnisse ohne erfundene Größensummen.

## v0.1.3 – 2026-12-02 19:28 UTC

- Lesende OData-Seitenabfragen wiederholen HTTP 500 mit 2 und 4 Sekunden,
  unabhängig von der allgemeinen Backoff-Logik.
- Cursor-Scans folgen gültigen `@odata.nextLink`-Seiten derselben HTTPS-Ursprung,
  lehnen Seiten außerhalb des konfigurierten Ursprungs ab und prüfen die
  Seitengrenzen sowie die strikte Absteigung ganzzahliger `Id`-Werte.
- Wiederholte Next-Links und wiederholte geordnete Seiten liefern einen
  deutlichen Paging-Fehler statt stiller Teildaten.
- Kompatibilität: keine Änderung an Toolnamen, Parametern oder Abhängigkeiten.
- Rückfall: `mcp-server-v0.1.2.py`.
- Validierung: gezielte Mock-Regressionstests für Retry, Next-Link-Paging und
  Cursor-Konsistenz; Live-Prüfung am Portal folgt mit dem bereitgestellten Schlüssel.

## Dokumentation – 2026-11-07 08:40 UTC

Der Windows-Launcher (bisher `launcher/`, `downloads/`, `docs/LAUNCHER.md`,
Versionen v0.1.0–v0.1.2) wurde in das eigene Repository
[NoSpamProxy-AI_Launcher](https://github.com/sbe-nsp/NoSpamProxy-AI_Launcher) verschoben. Code, Downloads und
Launcher-Versionshistorie werden nur noch dort gepflegt. MCP-Server bleibt
v0.1.2; API und Konfiguration unverändert.

## v0.1.2 – 2026-11-06 20:09 UTC

Der neue Export bestätigt einen verbliebenen Timeout der URL-Übersicht:
dreimal 30 Sekunden trotz fehlgeschlagener URL-Abfrage, im Diagnoseabschluss
als `ok` gemeldet. Die Regelanalysen benötigten 38–41 API-Aufrufe und
lieferten mit Beispielen rund 72–95 KB; ein separater vollständiger
Regel-Expand lieferte rund 355 KB.

- `get_url_threat_overview` begrenzt auch die eigene URL-Abfrage auf einen
  Versuch. Bei Teilfehlern wird `status=incomplete` zurückgegeben; vorhandene
  Daten und `errors` bleiben erhalten. Die optionalen anderen Abfragen
  behalten ihr Verhalten.
- `analyze_rule_usage` nutzt standardmäßig `evidence_limit=0` statt 5.
  Vollständige Aggregationszeitpunkte benötigen damit keine zusätzlichen
  Beispielabfragen. Fehlende letzte Zeitpunkte werden auch ohne Beispiele
  mit einer gezielten `Id,Sent`-Abfrage ergänzt. Beispielmails bleiben über
  `evidence_limit` ausdrücklich abrufbar; Fehler stehen in `limitations`.
- Das Zeitfenster wird oben und unten nach `Sent` begrenzt.
  `usage_name_resolution` kennzeichnet exakte Namen, nicht beobachtete Namen
  oder `truncated_name_candidate`. Passende 50-Zeichen-Namen werden nur als
  `candidate_tracking_names` ausgewiesen; Bewertung
  `usage_identity_unconfirmed`, keine automatische Zähler-/Zeitzuordnung.
- Hinweise grenzen den letzten Einsatz im Zeitraum von der gesamten
  Historie ab. Blockquoten belegen keine Falschblockierungen; Nutzung
  beweist keine korrekte oder sichere Konfiguration. Die weitreichenden
  Aussagen des Chatberichts sind damit nicht automatisch bestätigt.

31 Tools, unveränderte Abhängigkeiten und `.env`. Für Beispiele
`evidence_limit` explizit setzen. Server neu starten und Tools neu laden.
Rückfall: `mcp-server-v0.1.1.py`; v7.8 wurde nach `old/` verschoben.
Validierung: 69 Mock-Tests und Syntaxprüfung; keine Live-Prüfung des neuen
Builds am Portal. Die großen generischen Regel-/Tenant-Abfragen bleiben
unverändert und sollten nur für tatsächlich benötigte Details verwendet werden.

## v0.1.1 – 2026-11-06 19:32 UTC

### URL-Analyse: Laufzeit und Beleggrenzen

Der Portal-Export zeigt eine erfolgreiche Sandbox-Abfrage in unter einer
Sekunde. Bei der anschließenden URL-Analyse benötigte dagegen ein globaler
URL-Zähler 21 Sekunden; zwei breite URL-Expands liefen jeweils dreimal in
einen Timeout und dauerten dadurch je rund 92 Sekunden. Eine große
ID-Abfrage scheiterte mit HTTP 414. Die Tracking-Metadaten einer Entität
umfassten rund 74 KB, überwiegend wegen einer großen TLS-Enum.

- `get_url_threat_overview` verzichtet standardmäßig auf den globalen
  Gesamtzähler. `unique_urls_total` ist dann `null`, und
  `global_total_requested=false` kennzeichnet die Auslassung. Mit
  `include_global_total=true` wird der bisherige Zähler explizit abgerufen;
  Fehler bleiben in `errors` sichtbar. Die Liste und Dateiendungen bleiben
  unverändert.
- `query_message_tracking` versucht GET-Abfragen mit `$expand` auf `Urls`
  und `UniqueUrls` nur einmal, auch bei vorübergehenden HTTP-Fehlern.
  Andere Abfragen behalten ihre konfigurierten Wiederholungen. Bei
  ReadTimeout empfiehlt die Fehlermeldung getrennte, gezielte Abfragen;
  bei HTTP 414 kleinere ID-Batches. URL-Ergebnisse erhalten
  `interpretation_hints` zu Zeitraum, Klickzuordnung und Beleglücken.
- `get_message_tracking_metadata` lässt bei Entity-Übersichten Enums mit
  mehr als 64 Werten aus und meldet `enum_values_omitted` und `enum_hint`.
  Mit `entity_set` und `field` wird ein einzelnes Feld einschließlich der
  vollständigen Enum-Definition geladen. Kleinere Enums bleiben unverändert.
- Eine Null in der Übersicht nach `LastSeenOn` belegt keine vollständige
  Nachrichtensuche nach `Sent`. Klicks müssen über `UrlVisits.UrlId` einer
  konkreten `Urls.Id` zugeordnet werden. `IsMalicious` belegt für sich
  weder eine individuelle Blockierung noch das Ausbleiben direkter Zugriffe.

31 Tools; bestehende `.env` und Abhängigkeiten bleiben gleich. Aufgrund der
bewussten Standardänderung beim Gesamtzähler gegebenenfalls
`include_global_total=true` setzen. Server neu starten, OpenWebUI-Tools neu
laden und einen neuen Chat beginnen. Rückfall: `mcp-server-v0.1.py`;
`mcp-server-v7.7.py` wurde nach `old/` verschoben.

Validierung: 66 Mock-Tests und Python-Syntaxprüfung; der Chat-Export und das
Diagnose-Log stammen vom Portal mit v7.9. Der neue Build wurde noch nicht
live am Portal getestet.

## Neue Versionierung – 2026-11-06 19:10 UTC

Nur Organisation, keine Codeänderung außer `server_version`:
Der bisherige Build v7.9 heißt jetzt **v0.1**; Diagnose-Logs schreiben
ab sofort `server_version: v0.1`. Nächste Builds: v0.1.1, v0.1.2 usw.
Im Hauptordner bleiben nur die drei letzten Builds (`mcp-server.py`,
`mcp-server-v7.8.py`, `mcp-server-v7.7.py`); v2 bis v7.6 liegen in `old/`.
Bei jedem neuen Build wird der viertletzte Build nach `old/` verschoben.
Nutzeraktion: neue `mcp-server.py` übernehmen und Server neu starten.
Validierung: 61 Mock-Tests erfolgreich.

## v0.1 (vormals v7.9) – 2026-11-06 18:59 UTC

### Lange Laufzeit bei der Sandbox-Fundsuche behoben

Analyse des Chat-Exports und Diagnose-Logs zur Anfrage „abgewiesene Mails,
bei denen die Sandbox etwas gefunden hat“: Die Anfrage war korrekt
(3 EICAR-Testfunde), dauerte aber sehr lange. Die Summe aller Tool-Laufzeiten
betrug nur rund 70 s. Ursache war die Kontextmenge: 30 Tool-Aufrufe,
etwa 1,5 Mio. Input-Tokens insgesamt und zuletzt 233.000 Prompt-Tokens.

- `query_message_tracking` mit `apply` verwarf `filter_expression` still.
  Ein `groupby((Operation/Data))` lief deshalb über alle Operationstypen,
  brauchte 29 s und lieferte 512 Zeilen bzw. 433 KB ohne Größenlimit.
  Jetzt wird der Filter als `filter(...)/` vorangestellt; `select`,
  `order_by` und `expand` werden als `ignored_options` gemeldet.
  Die Ausgabe ist auf 32.000 JSON-Zeichen begrenzt; `row_count` bleibt die
  Gesamtzahl, `returned_rows` die ausgegebene Zahl, mit Hinweis bei Kürzung.
  Mit den exportierten Echtdaten: 433.649 → 31.057 Zeichen.
- `get_sandbox_analyses` hatte keinen Fundfilter. Das Modell blätterte vier
  Seiten (je ~31 KB) mit ausschließlich `NoMalwareFound` und
  `TemporarilyRejectedUnknownAttachments` durch; ein eigener
  `contains(...,'MalwareFound')` traf auch `NoMalwareFound`.
  Neu: `only_detections=true` filtert serverseitig auf `Infected` oder
  `PermanentlyRejected` im Operation-JSON und prüft jede Zeile lokal:
  `sandbox_detection.confirmed` nur bei Dateistatus `Infected` oder
  `sandboxAnalysisStatus="PermanentlyRejected"`. Ein Dateiname mit
  „Infected“ allein ergibt keinen Fund. Mit den Echtdaten: 3/3 Funde
  erkannt, 0 Fehltreffer in 100 normalen Sandbox-Zeilen.
- `diagnose_message` entfernt `Operation.Data`, wenn `parsed_data` gültig
  ist (ungültige Daten bleiben roh sichtbar; `output_format="parsed_only"`).
  Im Export 11.804 → 7.324 Zeichen Operationsteil je Nachricht.
  `get_message_operations` liefert weiterhin Original und geparste Daten.
- Tool-Hinweis: `MessageTrackSummaries` immer mit `Sent`-Zeitraum
  abfragen; reine Empfängerfilter dauerten im Log je 6–7 s.

31 Tools, Parameter abwärtskompatibel (`only_detections` optional,
Standard `false`). `.env` und Abhängigkeiten unverändert. Server neu
starten, Tool-Liste in OpenWebUI neu laden und einen neuen Chat beginnen.
Rückfallversion: `mcp-server-v7.8.py`.

Validierung: 61 Mock-Tests erfolgreich; Größenbegrenzung und
Fund-Klassifizierung zusätzlich lokal gegen die exportierten
Portalantworten geprüft. Der serverseitige Filter mit `only_detections`
wurde noch nicht live am Portal ausgeführt (der gleichartige
`contains(Operation/Data,...)`-Filter wurde im Export vom Portal angewendet).

---

# Historische Versionen (vor v0.1)

## v7.8 – 2026-11-06 18:35 UTC

### Fehler aus dem Portaltest behoben

Der v7.7-Test schlug lokal mit `Configuration schema does not support the
required ContentFilterActions fields` fehl. Im vom laufenden Portal
gelieferten `ContentFilterActions`-Schema ist `Id` nicht deklariert und
die Live-Antworten enthalten dieses Feld nicht. v7.7 hatte `Id` dennoch
in `$select` und `$orderby` verlangt und beim Join einen numerischen
Aktionsschlüssel erzwungen. Der Fehler geschah in lokaler Feldvalidierung,
vor dem HTTP-Abruf von `ContentFilterActions`.

- Aktionsabfrage selektiert nur laut Live-Schema vorhandene
  Namens-/Sandbox-/Deep-File-Felder und sortiert nach `Name`; kein `Id`
  nötig. Einträge, die tatsächlich `@odata.type` enthalten, behalten
  diesen Typdiscriminator im `action_type`.
- Aktionsreferenzen bleiben exact-name candidates. Das Schema garantiert
  keinen Fremdschlüssel; weder Aktionswirksamkeit noch eine Sandbox-
  Ausführung wird behauptet.
- Bestehender Portaltest: Metadatenzugriff, 12 Sets und 11 Einträge
  erfolgreich; v7.7 brach anschließend vor dem Aktionsabruf ab.
  Diagnose zählt 4 HTTP-Anfragen im ersten Aufruf (Authentifizierung,
  Metadaten und erfolgreiche begrenzte Set-/Eintragsabrufe); beim
  Wiederholungsversuch war Authentifizierung/Metadaten gecacht.
  Der Chatbot konnte danach mit Einzelabfragen weiterarbeiten.

31 Tools; Konfiguration und Abhängigkeiten unverändert.
Update-Datei ersetzen, Server neu starten und Tool-Liste neu laden.
Rückfallversion: `mcp-server-v7.7.py`.

58 Mock-Tests und statische Prüfung erfolgreich. Die bereitgestellte
Live-Antwort bestätigt die fehlende `Id`-Property; der korrigierte
kombinierte Tool-Aufruf wurde nicht erneut am Portal ausgeführt.

## v7.7 – 06.11.2026

### Metadatenbasierte Berechtigungshinweise

- HTTP 403 auf GET erhält `permission_hint` aus den aktuellen
  Metadaten: `resource`, `operation="Read"`, `status` und
  `claim_alternatives`. Gruppen und gemeinsam benötigte Claims bleiben
  strukturiert; `manage`-Deklarationen für Update/Insert werden nicht
  als Leseempfehlung übernommen.
- Hinweise bleiben bei der 403-Ressourcensperre und beim separaten
  Collection-Sperrcache erhalten. Optionale Datenquellen und teilweise
  erfolgreiche Tools erhalten ebenfalls Hinweise, soweit der betreffende
  HTTP-Abruf im Aufrufkontext erfolgte. Die Zugriffsübersicht ergänzt
  `forbidden_permission_hints`.
- Keine festen Claims aus Kundenexporten, keine Token-Inhaltsprüfung
  oder automatische Rechtevergabe. Root-Read-Deklarationen sind kein
  Beleg für Berechtigungen auf verschachtelte Operationen.
- Fehlende Deklaration ergibt `not_declared`; nicht abrufbare/ungültige
  Metadaten ergeben `metadata_unavailable`. Der ursprüngliche 403 bleibt
  erhalten. Kein rekursiver Metadatenabruf bei gesperrtem `$metadata`.
  Ohne Metadatencache kann beim ersten 403 ein zusätzlicher Abruf
  entstehen; bestehende Metadaten-/Berechtigungscaches werden verwendet.

### Kompakte Inhaltsfilter-/Sandbox-Konfiguration

Neues `analyze_content_filter_configuration(top=25, skip=0,
content_filter_set_id=None)` liest Filtereinträge samt Bedingungen und
MIME-Typen sowie Sets/Aktionen parallel. Ausgabe enthält Originalgrenzen,
Archiv-Scope, Reihenfolge, Webportal-Fallback, getrennte Einstellungen
für Sandbox-Analyse/Upload und vorgesehene Malware-Aktion.

Aktionsreferenzen sind laut Schema Strings ohne Fremdschlüssel.
Nur eindeutige exakte Namensübereinstimmungen werden als
`exact_name_candidate` ausgewiesen, nicht als bewiesene Wirksamkeit.
Fehlende/mehrdeutige Zuordnungen oder verschachteltes Paging erzeugen
`incomplete` und `issues`; keine geratenen Ersatzaktionen.
Fehlende benötigte Daten, ungültige Zuordnungen oder Zugriffsfehler sind
explizite Fehler statt leerer erfolgreicher Analysen.

Die Metadatenprüfung trennt nun auch bei mehrfach verschachteltem
`$expand` nur die äußeren Kommas; innere `$select`-Felder werden nicht
mehr fälschlich als Navigationen behandelt.

### Grenzen und Umstellung

- Konfiguration ist kein Malware-Fund und kein Nachweis der Aktivierung
  eines Filtersets durch Regeln. Runtime-Funde bleiben Aufgabe von
  `get_sandbox_analyses`.
- Eintragsseiten bis 200, höchstens `NSP_MAX_RESULTS`; `skip` mindestens 0.
  Optionaler Setfilter verlangt eine positive ID. Kataloge sind auf
  jeweils 500 begrenzt; bei ausgeschöpfter Grenze oder `nextLink`
  expliziter Fehler, keine unvollständige Zusammenführung.
- Maximal 32.000 JSON-Zeichen pro Analyseseite, nur ganze Einträge.
  `next_skip` entspricht den tatsächlich ausgegebenen Zeilen.
  Einzelne übergroße Einträge erzeugen einen Fehler; kein Snapshot über
  Seiten. Umfangreiche verschachtelte API-Antworten können weiterhin
  Aufwand beim Portal verursachen.
- Bestehende Entity-Allowlist gilt auch für Sets, Aktionen und
  verschachtelte Bedingungsressourcen. Keine Schreibaktion freigeschaltet.

31 Tools; `.env`, URL und Pakete unverändert. Datei ersetzen, neu starten
und OpenWebUI-Tools neu laden, vorzugsweise neuen Chat beginnen.
Rückfallversion: `mcp-server-v7.6.py`.

58 Mock-Tests, statische Prüfung und lokale HTTP-MCP-Prüfung mit dem
bereitgestellten Konfigurationsschema. Kein Live-Test am Kundenportal;
die neuen verschachtelten Abrufe und Zuordnungskandidaten müssen dort
noch bestätigt werden. Keine privaten XML-/Chatdaten übernommen.

## v7.6 – 06.11.2026

### Kontextüberlauf nach erfolgreichem API-Abruf

Der neue Chat-Export belegt: `get_sandbox_analyses` lieferte in etwa
1,45 Sekunden erfolgreich 200 Sandbox-Operationen. Das Chatmodell brach
anschließend mit `request (243607 tokens) exceeds the available context
size (235776 tokens)` ab. Rund 638 KB Tool-Daten enthielten vollständige
Nachrichtensummaries und Operation-JSON doppelt. Es war kein MCP-
Verbindungsfehler und keine API-Ablehnung. Die neue Zeitfilter-/Expand-
Kombination aus v7.5 ist durch diesen Live-Export nun bestätigt.

- `get_sandbox_analyses` hat standardmäßig `top=25`; der bisherige
  zulässige Bereich bleibt erhalten, die Ausgabegröße begrenzt jedoch
  die tatsächlich gelieferte Seite.
- Summary-Expand nutzt `$select` für ID, Absender, HeaderFrom, ersten
  Empfänger, Empfängeranzahl, Versandzeit, Status und Aufbewahrungsflag.
  Lokale Projektion entfernt zusätzliche Felder auch bei ignoriertem
  `$select`.
- Kompakte Zeilen enthalten `Id`, `MessageTrackId`, `Created`,
  `operation_type`, `MessageTrackSummary`, `parsed_data` und `parse_error`.
  Kein doppeltes `Operation.Data` bei gültigem JSON; ungefilterte
  JSON-Belege einschließlich Dateiergebnissen/Empfängern bleiben erhalten.
  Fehlerhafte JSON-Daten bleiben über `raw_data` sichtbar.
- Beide Operation-Tools erhalten ein Budget von 32.000 JSON-Zeichen
  (mit Einrückung und Unicode-Escapes gemessen). Nur ganze Zeilen werden
  ausgegeben. `response_size_limited`, `has_more`, `truncated`,
  `row_count` und `next_skip` berücksichtigen die tatsächliche Seite.
  Ein einzelner zu großer Datensatz führt zu einem ausdrücklichen Fehler.
- `get_message_operations` behält Originaldaten plus geparstes JSON,
  jetzt ebenfalls größenbegrenzt; `diagnose_message` nutzt dies mit.
  `output_format` zeigt `compact` oder `original_and_parsed`.

30 Tools, gleiche Konfiguration, URL und Abhängigkeiten. Server ersetzen,
neu starten, OpenWebUI-Tools neu laden und einen neuen Chat beginnen:
ein bereits überfüllter Verlauf wird durch das Update nicht verkleinert.
Über alle Seiten kann der Chat erneut anwachsen; die Seitengrenze ist
keine Garantie für beliebig lange Gespräche. Bei `next_skip` exakt diesen
Wert verwenden, nicht um das angeforderte `top` erhöhen.
Sandbox-Ausgänge werden weiterhin nicht automatisch als Malware-Fälle
klassifiziert. Rückfallversion: `mcp-server-v7.5.py`.

46 Mock-Tests, statische Prüfung, lokale HTTP-MCP-Prüfung und lokale
Wiedergabe der bereitgestellten Antwort zur Messung der Ausgabegröße.
Keine neue Live-Abfrage und keine Kundendaten im Repository.
Der neue verschachtelte Summary-`$select` ist lokal geprüft; eine
API-Ablehnung bleibt sichtbar.

## v7.5 – 06.11.2026

### Fehler im Sandbox-Chat

Der Chat schrieb integrierte Antivirus-Abweisungen (`malwareScan`) der
Sandbox zu. Ein anderer Operation-Typ, `SandboxAnalysis`, enthält die
eigentlichen Sandbox-Ergebnisse. Der beobachtete Status
`TemporarilyRejectedUnknownAttachments` mit Dateistatus `Unknown` ist
keine bestätigte Malware-Erkennung. `Heimdall` allein ist ebenfalls
kein belegter Sandbox-Nachweis.

Direkte `Operations`-Abfragen ignorierten im bereitgestellten Export
Filter, Auswahl und Limits: selbst anders gefilterte Abrufe lieferten
globale Daten; Diagnosewerte zeigen etwa 56.000 Zeilen und bis etwa
20 Sekunden Laufzeit. Gefilterte Zähler sind damit unzuverlässig.

### Änderungen und Grenzen

- Direkte Listen-, Zähl- und Aggregationsabfragen auf `Operations` werden
  vor dem HTTP-Aufruf explizit abgelehnt. Alternative: `MessageOperations`
  mit Filter und `expand="Operation"`; dessen Sandbox-Navigationsfilter
  lieferte im Export einen Zähler, der begrenzte expandierte Abruf echte
  Operation-Daten.
- `get_sandbox_analyses(hours_back=24, top=100, skip=0)` liest
  Sandbox-Operationen nach `Created` samt `MessageTrackSummary`.
  Typ und Zeitgrenzen werden an den Antwortzeilen überprüft.
  Originaldaten sowie geparste JSON-Objekte bleiben erhalten.
  Alle Sandbox-Ausgänge werden geliefert, nicht nur Schadsoftware.
  Zeilen sind Operationen, keine eindeutigen Mails/Fälle;
  `malware_case_count` bleibt unbekannt.
- `get_message_operations(message_id, top=100, skip=0)` liest belegte
  Verarbeitungsschritte und prüft die Nachrichtenzuordnung.
  Ungültige JSON-Daten oder fehlende Operationen werden ausdrücklich als
  unvollständige Belege mit `issues` gemeldet, nicht verschwiegen.
- `diagnose_message` ergänzt diese Operationen in beiden Abrufwegen und
  kennzeichnet Lösch-/Aufbewahrungsgrenzen. Eine zusätzliche begrenzte
  Operation-Abfrage läuft parallel zu den bisherigen Zusatzabfragen.
- Paging mit `has_more`/`next_skip`; keine globale Vollständigkeitszusage,
  kein unbegrenzter Rückfallscan, keine Infektionszuordnung allein anhand
  vorhandener Anhänge oder identischer Dateinamen.

30 Tools; bestehende Konfiguration, Pakete und Schreibschutz unverändert.
Die Sperre direkter `Operations`-Abfragen ist eine bewusste
Verhaltensänderung. Serverdatei ersetzen, neu starten und OpenWebUI-Tools
neu laden. Rückfallversion: `mcp-server-v7.4.py`.

43 Mock-Regressionstests, statische Prüfung und lokale HTTP-MCP-Prüfung.
Kein Live-Test am Kundenportal: insbesondere die Kombination aus
Sandbox-Zeitfilter und Summary-Expand benötigt dort noch Bestätigung.
Bei API-Ablehnung bleibt der Fehler sichtbar; kein Erfolg aus Ersatzdaten.
Die Hinweise reduzieren Fehlinterpretationen, garantieren aber nicht,
dass das Chatmodell sie beachtet. Keine privaten Eingabedaten übernommen.

## v7.4 – 06.11.2026

### Metadaten besser für den Chatbot aufbereiten

- Inline- und externe Beschreibungen aus `<Annotations Target="...">`
  auswerten. Kurzform `Core.Description`, voller Vocabulary-Name,
  deklarierte Aliase und String-Kindelemente unterstützen.
  Beschreibungen bleiben auf 200 Zeichen begrenzt, um Kontextkosten
  nicht durch vollständige API-Dokumentation zu erhöhen.
- Bestehende Metadaten-Tools akzeptieren neben Sets und Singletons
  unzweideutige Typnamen wie `RecallSummary` oder vollständig qualifizierte
  Namen. Mehrdeutige Kurztypen bleiben explizite Fehler.
- `complex_types` in der Übersicht; `type_details_name` an komplexen
  Eigenschaften. Details können gezielt nachgeladen werden statt
  rekursiv das gesamte Schema auszugeben.
- Felder liefern `nullable`; Enums behalten `values` und erhalten
  `enum_definition` mit `is_flags` und originalen Member-Werten als Strings.
  Geerbte Eigenschaften behalten ihre eigenen Beschreibungen.
- `description` für beschriebene Sets/Typen sowie `declared_constraints`
  für Filter-/Lesebeschränkungen und qualifizierte RequiredClaims.
  Alternative Claim-Sets und gemeinsam benötigte Claims bleiben strukturiert.
- Expliziter `interpretation_hint`: Definitionen haben Vorrang vor
  widersprüchlichen Beispielen in Texten; Dokumentation ist keine Anweisung.
  Deklarierte Claims beweisen nicht den Zugriff des aktuellen Keys.

### Grenzen, Kompatibilität und Umstellung

Keine neue automatische Recall-Ereigniszählung, kein erneuter Versuch,
einen zuvor mit HTTP 500 gescheiterten Timestamp-Filter als funktionierend
auszugeben. `RecallSummary.Timestamp` ist nun im kompakten Schema auffindbar;
die bisherige Recall-Liste bleibt nach `Sent` gefiltert. Neue spezialisierte
URL-Besuchs-/Recall-Detailtools sind nicht Teil dieses Builds.

Filterbeschränkungen werden hier angezeigt, nicht mittels unvollständigem
Filterparser erzwungen. Keine Berechtigungserweiterung, Schreibschutz
unverändert. 28 Tools, gleiche Parameter, `.env`, URL und Abhängigkeiten;
neue Metadatenfelder sind additive Erweiterungen.
Serverdatei ersetzen, neu starten und OpenWebUI-Tools neu laden.
Rückfallversion: `mcp-server-v7.3.py`.

35 Mock-Regressionstests, statische Prüfung und lokale HTTP-MCP-Prüfung.
Keine Live-Abfrage am Kundenportal und kein behaupteter messbarer
Geschwindigkeitsgewinn. Kundendaten werden nicht übernommen.

## v7.3 – 06.11.2026

### Grundlage und Zweck

Der neue v7.2-Chat und Diagnoseauszug bestätigen einen erfolgreichen
Recall-Abruf (9 Zeilen, rund 1,06 Sekunden einschließlich Authentifizierung).
Zwei HTTP-403-Antworten auf Portal-Singletons sind Zugriffsbeschränkungen,
kein Serverabsturz. Der Chat leitete aus Tracking-Zeilen unbelegt vier
Recall-Ereignisse ab und fragte für Links unnötig Portal-Einstellungen ab.
Dieser Build verbessert Dateninterpretation und Linkbereitstellung;
er ist kein behauptetes GPU-/API-Geschwindigkeitsupdate.

### Änderungen

- `get_recalled_messages` erhält `recall_event_count: null` und explizite
  Hinweise: `row_count` zählt Tracking-Zeilen, keine Ereignisse oder
  Ursprungsmails. Keine Gruppierung nach Betreff, Absender oder Empfängern.
- Neue `parent_relationships`: `message_id`, `parent_id`, `parent_in_page`,
  `parent_tracking_url`. Nur positive ganzzahlige `ParentId`-Referenzen der
  zurückgegebenen Seite; kein vollständiger Stammbaum und keine Ereignisgruppen.
  Eltern außerhalb der Seite bleiben ausdrücklich nicht aufgelöst.
- Optionale `.env`-Variable `NSP_TRACKING_URL_TEMPLATE`: ein lokal vom
  Administrator bestätigtes HTTPS-Linkmuster mit genau einem `{id}` im Pfad.
  Zugangsdaten, Query, Fragment und weitere Platzhalter sind nicht erlaubt;
  ungültige Konfiguration führt zu einem sichtbaren Startfehler.
- Neues `message_tracking_url` in Recall-Zeilen, Suchzeilen und
  Nachrichtendetails, `tracking_links_configured` im Recall-Ergebnis sowie
  `server_capabilities.tracking_links`. Ohne Muster sind Links `null`.
  Keine automatische Ableitung aus API-Adresse oder Kundendaten.
- Links und ParentId-Referenzen werden lokal erzeugt, ohne weitere Requests.
  Rohfelder, IDs, Paging und Schreibschutz bleiben erhalten.
- Tool-Hinweise: keine Portal-Singletons für Links durchprobieren;
  bei fehlendem Muster IDs ausgeben. Ein Modell kann Hinweise dennoch
  missachten; die Ausgabe garantiert keine korrekte Chat-Zusammenfassung.

### Umstellung und Prüfung

`mcp-server.py` ersetzen, neu starten und OpenWebUI-Tools neu laden.
28 Tools, keine neuen Abhängigkeiten, gleiche MCP-URL. Bestehende `.env`
funktioniert ohne Änderungen; Tracking-Links optional nach Anleitung
konfigurieren. Rückfallversion: `mcp-server-v7.2.py`.

30 Mock-Regressionstests, statische Prüfung und lokale HTTP-MCP-Prüfung.
Neue Link-/Beziehungsfelder nicht erneut gegen das Kundenportal geprüft.
Keine Kundendaten oder Chat-Exports ins Repository übernommen.

## v7.2 – 06.11.2026

### Grundlage

Neun OpenWebUI-Chat-Exports mit echten Tool-Aufrufen: Recall-Listen,
MIME-Häufigkeiten, Benutzer, Regelanwendung, abgewiesene Nachrichten,
Health-Checks und Bedrohungsanalysen. Die Exports wurden nur lokal ausgewertet
und werden nicht ins Repository übernommen.

### Änderungen

- Neues lesendes Tool `get_recalled_messages(hours_back=720, top=100, skip=0)`.
  Eine direkte Summary-Abfrage pro Seite statt Metadaten-/EntitySet-Raten
  und problematischer Recalls-Filter. Sortierung: `Sent desc,Id desc`.
  `has_more`, `next_skip` und `truncated` kennzeichnen weitere Seiten.
  Der Zeitraum betrifft den Versand-/Tracking-Zeitpunkt, nicht den Recall-Vorgang.
  Ungültige Antworten bleiben Fehler statt scheinbar leerer Listen.
- Feldpfade in `select`/`order_by` zulassen und vollständig gegen Metadaten
  prüfen, einschließlich komplexer und geerbter Eigenschaften. Unbekannte
  Zielpfade und direkte Pfade durch Collections werden lokal zurückgewiesen.
  Dies beseitigt die lokale Ablehnung gültiger Pfade, garantiert aber nicht,
  dass das Portal jede OData-Abfrage unterstützt.
- Optionales `hours_back` für `get_url_threat_overview`. Filter nach
  `LastSeenOn` korrekt mit den Risikokriterien kombinieren.
  Ohne Parameter bleibt die bisherige Gesamtübersicht erhalten.
  Besuchszähler, Gesamtzahl und Dateiendungsstatistik bleiben Gesamtwerte;
  sie werden nicht als Ereigniszahlen im gewählten Zeitraum ausgegeben.
- Tool-Beschreibungen und `server_capabilities.task_routing` präzisieren
  den geeigneten Aufruf für die beobachteten Aufgaben. MIME-Statistik:
  ein Tool-Aufruf, üblicherweise drei API-Anfragen, kein pauschales
  5.000-Nachrichtenlimit bei erfolgreicher Aggregation.
- Schreibschutz, Berechtigungsgrenzen und kritische Tenant-Befunde unverändert.

### Umstellung und Prüfung

`mcp-server.py` ersetzen, Server neu starten und in OpenWebUI die Tools neu
laden (jetzt 28). Bestehende Aufrufe, `.env`, URL und Abhängigkeiten bleiben
kompatibel. Rückfallversion: `mcp-server-v7.1.py`.

24 Mock-Regressionstests und lokale HTTP-MCP-Prüfung mit Tool-Liste und
Tool-Aufrufen. Keine erneute Live-Prüfung am Kundenportal; kein behaupteter
Live-Geschwindigkeitsgewinn. HTML-Layout, Faktenbewertung und Auswahl des
richtigen Tools bleiben auch vom Agenten-Prompt und Modell abhängig.

## v7.1 – 06.11.2026

- Log-Auswertung: v7s vereinfachte Regelaggregation funktioniert, jedoch
  scheitern optionale Nachrichtenstatistiken mit HTTP 500.
- Optionale Aggregationsvarianten ohne Wiederholungen versuchen, danach
  vereinfachen. Die letzte Variante behaelt normale GET-Wiederholungen.
- Einfachere Aggregation auch bei HTTP 500 versuchen; keine Garantie,
  dass damit jede serverseitige Stoerung behoben ist.
- Aggregationsantwort ohne `value`-Liste explizit als Fehler melden.
- Finalen HTTP-Status bei abgefangenen Tool-Fehlern protokollieren.
- Kritische Tenant-Befunde und Schreibschutz unveraendert.
- Keine neuen Abhaengigkeiten, gleiche `.env`, URL und Tool-Parameter.
- Umstellung: `mcp-server.py` ersetzen und Server neu starten.
- Rueckfallversion: `mcp-server-v7.py`.
- Validierung: Mock-Regressionstests und lokale MCP-Protokollpruefung;
  neue Rueckfalllogik noch nicht am Kundenportal bestaetigt.
- Kuenftige Builds werden in 0,1-Schritten nummeriert.

Die aktuelle Datei heißt immer `mcp-server.py`. Eine Archivdatei
`mcp-server-vN.py` enthält den jeweiligen älteren Stand.
Historische Einträge fassen die bisherigen Änderungen zusammen; sie sind
keine nachträgliche Bestätigung aller Funktionen gegen das produktive Portal.

## v7 – 06.11.2026

- Regelanalyse: Nach erschöpften Transport-Wiederholungen wird eine einfachere
  Aggregation versucht, bevor ein Nachrichtenscan verwendet wird.
- Erfolgreiche einfachere Aggregationsvarianten werden für 15 Minuten
  bevorzugt. Fehlende min/max-Zeitwerte werden nicht erfunden.
- `get_api_access_overview(refresh=true)` leert auch Berechtigungs- und
  Collection-Sperrcaches.
- Diagnose-Schema 2: Transportfehlerklassen, nummerierte Aggregationsversuche,
  feste Fehlercodes und Health-Check-Befundkategorien, ohne freie Fehlertexte.
- Schreibschutz bleibt unverändert.
- Kompatibilität: gleiche `.env`, URL und Tool-Parameter.
- Umstellung: Datei austauschen und Server neu starten.
- Rückfallversion: `mcp-server-v6.py`.
- Validierung: 14 Mock-Regressionstests, pyflakes, Diff-Prüfung und lokaler
  HTTP-MCP-Start mit 27 Tools. Die neue Aggregationsvariante wurde noch nicht
  gegen das Kundenportal bestätigt.
- Dokumentation: Betriebsanleitung, Tool-Katalog und verbindliche
  Aktualisierungsvorgabe im Repository ergänzt.
- Windows-Erstinstallation für Einsteiger ergänzt: Python/Git,
  Repository-Zugriff, virtuelle Umgebung, Abhängigkeiten, Ordnerstruktur,
  vollständiges `.env`-Beispiel, Prüfungen und OpenWebUI-Anbindung.
  Dokumentationsänderung ohne neue Server-Buildnummer.

## v6 – 05.11.2026

- Rotierendes JSONL-Diagnose-Log, standardmäßig aktiv.
- Laufzeiten, korrelierte Tool-/API-Aufrufe, HTTP-Status, Wiederholungen,
  Datensatzanzahlen und Berechtigungs-Cache-Treffer.
- Keine Argumentwerte, Nachrichteninhalte, Tokens oder freien Fehlertexte
  im Diagnose-Log.
- Standard: aktive Datei plus vier Sicherungen à 5 MiB.
- Regressionstests für Logging, Rotation, Datenschutz und parallele Aufrufe.
- Umstellung: Datei austauschen und neu starten; keine `.env`-Änderung nötig.
- Rückfallversion: `mcp-server-v5.py`.

## v5 – 05.11.2026

- Werte außerhalb geprüfter Zahlenbereiche werden auf erlaubte Grenzen gesetzt.
- Strukturierte Fehlerantworten mit Korrekturhinweisen statt Tool-Tracebacks
  für abgefangene `ValueError`-/`NspError`-Fehler.
- Vorabprüfung von select/order_by/expand-Feldnamen anhand der Metadaten.
- HTTP-400-Antworten bei Konfigurationslisten enthalten gültige Feldnamen.
- Rückfallversion: `mcp-server-v4.py`.

## v4 – 05.11.2026

- Optimierung anhand des vom Benutzer ausgeführten API-Probes.
- Serverseitige Aggregation mit Rückfallwegen für Statistiken und Analysen.
- Interne Seitengröße maximal 500, Berechtigungs-Cache und robustere Zählung.
- Empfängersuche über alle Empfänger, Diagnose mit gebündelten expand-Abfragen.
- Neue Tools für Nachrichten-, Blockierungs- und Verkehrsstatistiken,
  URL-Bedrohungen, Tenant, DNS, Zertifikate und API-Zugriff.
- Health-Check um Lizenz-, Domain-, DNS- und Zertifikatsprüfungen erweitert.
- Rückfallversion: `mcp-server-v3.py`.

## v3 – historischer Stand

- Vertiefte Optimierung anhand der Konfigurations- und Tracking-Metadaten.
- Kompakte, zwischengespeicherte Metadaten und optimierte Datenabrufe.
- Probe-Skript zur lesenden Ermittlung tatsächlicher API-Fähigkeiten ergänzt.
- Rückfallversion: `mcp-server-v2.py`.

## v2 – historischer Stand

- Fehlerkorrekturen und HTTP-Anbindung für OpenWebUI.
- Kein genaueres historisches Build-Datum in dieser Dokumentation festgelegt.
