"""
title: NoSpamProxy Sandbox-Wartezeit
author: NoSpamProxy MCP Server contributors
version: 1.0.0
description: Wertet sandboxbedingte temporaere Abweisungen ueber einen NoSpamProxy-MCP-Server aus.
requirements: fastmcp~=4.0
"""

import asyncio
import json
import statistics
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

import httpx2
from fastmcp import Client
from fastmcp.exceptions import ClientError, FastMCPError, MCPError
from pydantic import BaseModel, Field


class AnalysisError(Exception):
    pass


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def _odata_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _identity(row: dict[str, Any]) -> tuple[str, str, bool] | None:
    sender = row.get("Sender")
    recipient = row.get("FirstRecipient")
    direction = row.get("WasReceivedFromRelayServer")
    if (
        row.get("RecipientCount") != 1
        or not isinstance(sender, str)
        or not sender
        or not isinstance(recipient, str)
        or not recipient
        or not isinstance(direction, bool)
    ):
        return None
    return sender.casefold(), recipient.casefold(), direction


def _id_batches(ids: list[str], max_chars: int = 1500) -> list[list[str]]:
    batches: list[list[str]] = []
    current: list[str] = []
    length = 0
    for message_id in ids:
        literal_length = len(_odata_string(message_id)) + 1
        if literal_length > max_chars:
            raise AnalysisError("Eine MessageId ist fuer die sichere Abfrage zu lang.")
        if current and (len(current) >= 25 or length + literal_length > max_chars):
            batches.append(current)
            current, length = [], 0
        current.append(message_id)
        length += literal_length
    if current:
        batches.append(current)
    return batches


class Tools:
    class Valves(BaseModel):
        MCP_URL: str = Field(
            default="http://127.0.0.1:8000/",
            description="HTTP-MCP-Endpunkt des laufenden NoSpamProxy-MCP-Servers.",
        )
        PAGE_SIZE: int = Field(default=100, ge=1, le=100, description="Maximale Treffer pro Abfrage.")
        MAX_OPERATION_PAGES: int = Field(
            default=200, ge=1, le=5000, description="Sicherheitslimit fuer Sandbox-Seiten."
        )
        MAX_LOOKUP_PAGES: int = Field(
            default=200, ge=1, le=5000, description="Sicherheitslimit pro MessageId-Abfrage."
        )
        CONCURRENCY: int = Field(default=4, ge=1, le=10, description="Parallele MessageId-Abfragen.")
        CALL_TIMEOUT_SECONDS: int = Field(default=120, ge=1, le=600, description="Timeout pro MCP-Aufruf.")

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def _emit(self, emitter: Callable[..., Awaitable[None]] | None, text: str, done: bool = False) -> None:
        if emitter:
            await emitter({"type": "status", "data": {"description": text, "done": done}})

    async def _query(self, client: Any, args: dict[str, Any]) -> dict[str, Any]:
        result = await client.call_tool(
            "query_message_tracking", args, timeout=self.valves.CALL_TIMEOUT_SECONDS
        )
        data = result.structured_content
        if not isinstance(data, dict) or not isinstance(data.get("value"), list):
            status = data.get("status", "unbekannt") if isinstance(data, dict) else "unbekannt"
            raise AnalysisError(f"Ungueltige Tracking-Antwort (Status: {status}).")
        if data.get("@odata.nextLink"):
            raise AnalysisError("Serverseitige OData-Fortsetzung wird nicht unterstuetzt.")
        if not all(isinstance(row, dict) for row in data["value"]):
            raise AnalysisError("Die Tracking-Antwort enthaelt ungueltige Datensaetze.")
        return data

    async def _pages(
        self, client: Any, args: dict[str, Any], page_size: int, max_pages: int,
        progress: Callable[..., Awaitable[None]] | None = None,
    ) -> tuple[list[dict[str, Any]], bool]:
        rows: list[dict[str, Any]] = []
        last_id: int | None = None
        for _ in range(max_pages):
            page_args = dict(args)
            if last_id is not None:
                page_args["filter_expression"] = f"({args['filter_expression']}) and Id lt {last_id}"
            page_args.update(top=page_size, order_by="Id desc")
            page = (await self._query(client, page_args))["value"]
            if len(page) > page_size:
                raise AnalysisError("Der Server hat die angeforderte Seitengroesse ueberschritten.")
            for row in page:
                row_id = row.get("Id")
                if isinstance(row_id, bool) or not isinstance(row_id, int):
                    raise AnalysisError("Eine Tracking-Seite enthaelt keine numerische Id.")
                if last_id is not None and row_id >= last_id:
                    raise AnalysisError("Die Tracking-Seiten sind nicht eindeutig absteigend sortiert.")
                last_id = row_id
            rows.extend(page)
            if progress and len(rows) % (page_size * 10) == 0:
                await self._emit(progress, f"{len(rows)} Sandbox-Vorgaenge geladen.")
            if len(page) < page_size:
                return rows, True
        return rows, False

    async def sandbox_wartezeit(
        self,
        days: int = 7,
        __event_emitter__: Callable[..., Awaitable[None]] | None = None,
    ) -> str:
        """
        Schaetzt die Zeit von der ersten sandboxbedingten temporaeren Abweisung
        bis zu einer spaeteren erfolgreichen Verarbeitung aus dem Tracking.
        Die Zuordnung ist ein Kandidat, kein Beweis einer SMTP-Annahme.

        :param days: Betrachtungszeitraum in Tagen, 1 bis 90; Standard 7.
        :return: JSON mit Kandidatenmittelwert, Ausschluessen und Aussagegrenzen.
        """
        try:
            if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= 90:
                raise AnalysisError("days muss eine ganze Zahl zwischen 1 und 90 sein.")
            url = urlsplit(self.valves.MCP_URL)
            if url.scheme not in ("http", "https") or not url.netloc or url.username or url.password:
                raise AnalysisError("MCP_URL muss ein HTTP(S)-Endpunkt ohne Zugangsdaten sein.")
            end = datetime.now(timezone.utc).replace(microsecond=0)
            start = end - timedelta(days=days)
            start_text = start.isoformat(timespec="seconds").replace("+00:00", "Z")
            end_text = end.isoformat(timespec="seconds").replace("+00:00", "Z")
            await self._emit(__event_emitter__, "Sandbox-Vorgaenge werden geladen.")
            async with Client(self.valves.MCP_URL, timeout=self.valves.CALL_TIMEOUT_SECONDS) as client:
                capabilities = (await client.call_tool(
                    "server_capabilities", {}, timeout=self.valves.CALL_TIMEOUT_SECONDS
                )).structured_content
                cap = capabilities.get("max_results") if isinstance(capabilities, dict) else None
                if isinstance(cap, bool) or not isinstance(cap, int) or cap < 1:
                    raise AnalysisError("Die MCP-Servergrenze max_results fehlt oder ist ungueltig.")
                page_size = min(self.valves.PAGE_SIZE, cap)
                operations, complete = await self._pages(
                    client,
                    {
                        "entity_set": "MessageOperations",
                        "select": "Id,MessageTrackId",
                        "filter_expression": (
                            f"MessageTrackSummary/Sent ge {start_text} and "
                            f"MessageTrackSummary/Sent lt {end_text} and "
                            "Operation/Type eq 'SandboxAnalysis' and "
                            "contains(Operation/Data,'TemporarilyRejectedUnknownAttachments')"
                        ),
                        "expand": (
                            "Operation($select=Type,Data),"
                            "MessageTrackSummary($select=Id,MessageId,Sent,Status,Sender,"
                            "FirstRecipient,RecipientCount,WasReceivedFromRelayServer)"
                        ),
                    },
                    page_size,
                    self.valves.MAX_OPERATION_PAGES,
                    __event_emitter__,
                )
                candidates: dict[str, list[tuple[datetime, dict[str, Any]]]] = {}
                excluded_missing = 0
                for row in operations:
                    operation = row.get("Operation")
                    if not isinstance(operation, dict):
                        raise AnalysisError("Sandbox-Abfrage lieferte einen Vorgang ohne Operation.")
                    try:
                        data = json.loads(operation.get("Data", ""))
                    except (TypeError, ValueError):
                        raise AnalysisError("Sandbox-Vorgang enthaelt ungueltige JSON-Daten.")
                    if (
                        operation.get("Type") != "SandboxAnalysis"
                        or not isinstance(data, dict)
                        or data.get("sandboxAnalysisStatus") != "TemporarilyRejectedUnknownAttachments"
                    ):
                        raise AnalysisError("Sandbox-Abfrage lieferte Datensaetze ohne passenden Sandbox-Beleg.")
                    summary = row.get("MessageTrackSummary")
                    sent = _timestamp(summary.get("Sent")) if isinstance(summary, dict) else None
                    if (
                        not isinstance(summary, dict)
                        or sent is None
                        or summary.get("Id") != row.get("MessageTrackId")
                        or summary.get("Status") != "TemporarilyBlocked"
                        or not isinstance(summary.get("MessageId"), str)
                        or not summary["MessageId"]
                        or _identity(summary) is None
                    ):
                        excluded_missing += 1
                        continue
                    if not start <= sent < end:
                        raise AnalysisError("Sandbox-Abfrage lieferte Datensaetze ausserhalb des Zeitfilters.")
                    candidates.setdefault(summary["MessageId"], []).append((sent, summary))

                batches = _id_batches(sorted(candidates))
                await self._emit(
                    __event_emitter__,
                    f"{len(operations)} Sandbox-Vorgaenge geladen; {len(batches)} Verknuepfungsabfragen laufen.",
                )
                semaphore = asyncio.Semaphore(self.valves.CONCURRENCY)
                completed_batches = 0

                async def lookup(batch: list[str]) -> tuple[list[dict[str, Any]], bool]:
                    nonlocal completed_batches
                    async with semaphore:
                        literals = ",".join(_odata_string(value) for value in batch)
                        result, batch_complete = await self._pages(
                            client,
                            {
                                "entity_set": "MessageTrackSummaries",
                                "select": (
                                    "Id,MessageId,Sent,Status,Sender,FirstRecipient,"
                                    "RecipientCount,WasReceivedFromRelayServer"
                                ),
                                "filter_expression": (
                                    f"Sent ge {start_text} and Sent lt {end_text} "
                                    f"and MessageId in ({literals})"
                                ),
                            },
                            page_size,
                            self.valves.MAX_LOOKUP_PAGES,
                        )
                        allowed = set(batch)
                        if any(
                            row.get("MessageId") not in allowed
                            or (sent := _timestamp(row.get("Sent"))) is None
                            or not start <= sent < end
                            for row in result
                        ):
                            raise AnalysisError("MessageId-Abfrage lieferte Datensaetze ausserhalb des Filters.")
                        completed_batches += 1
                        if completed_batches % 10 == 0:
                            await self._emit(
                                __event_emitter__,
                                f"Verknuepfungsabfragen: {completed_batches} von {len(batches)} abgeschlossen.",
                            )
                        return result, batch_complete

                tasks = [asyncio.create_task(lookup(batch)) for batch in batches]
                try:
                    lookups = await asyncio.gather(*tasks)
                finally:
                    for task in tasks:
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)

            by_message: dict[str, list[dict[str, Any]]] = {message_id: [] for message_id in candidates}
            for rows, batch_complete in lookups:
                complete = complete and batch_complete
                for row in rows:
                    by_message[row["MessageId"]].append(row)

            durations: list[float] = []
            ambiguous = 0
            no_success = 0
            for message_id, events in candidates.items():
                identities = {_identity(summary) for _, summary in events}
                related = by_message[message_id]
                identities.update(_identity(row) for row in related)
                successes = [row for row in related if row.get("Status") == "Success"]
                if None in identities or len(identities) != 1 or len(successes) > 1:
                    ambiguous += 1
                    continue
                if not successes:
                    no_success += 1
                    continue
                first_rejection = min(sent for sent, _ in events)
                success_time = _timestamp(successes[0].get("Sent"))
                if (
                    success_time is None
                    or success_time < first_rejection
                    or any(sent > success_time for sent, _ in events)
                    or any(
                        row.get("Status") == "TemporarilyBlocked" and sent > success_time
                        for row in related
                        if (sent := _timestamp(row.get("Sent"))) is not None
                    )
                ):
                    ambiguous += 1
                    continue
                durations.append((success_time - first_rejection).total_seconds())

            result = {
                "status": "complete_with_limitations" if complete else "incomplete",
                "period_utc": {"from_inclusive": start_text, "to_exclusive": end_text},
                "sandbox_operations": len(operations),
                "excluded_operations_missing_or_unsuitable_details": excluded_missing,
                "message_ids_with_usable_sandbox_evidence": len(candidates),
                "candidate_matches": len(durations),
                "no_success_in_period": no_success,
                "ambiguous_message_ids": ambiguous,
                "candidate_average_seconds": round(statistics.mean(durations), 2) if durations else None,
                "candidate_median_seconds": round(statistics.median(durations), 2) if durations else None,
                "limitations": [
                    "Nur SandboxAnalysis mit TemporarilyRejectedUnknownAttachments und TemporarilyBlocked.",
                    "MessageId, Absender, ein Empfaenger und Richtung sind Indizien, kein eindeutiger Zustellnachweis.",
                    "Sent der temporaeren Abweisung und des Success-Eintrags sind Tracking-Zeitpunkte, "
                    "keine exakten Zeitpunkte der SMTP-Abweisung oder finalen SMTP-Annahme.",
                    "Die erste beobachtete Abweisung kann vor dem Zeitraum liegen; "
                    "spaetere Erfolge nach dem Zeitraum fehlen.",
                    "Mehrere Empfaenger, fehlende Angaben und mehrdeutige Zuordnungen sind ausgeschlossen. "
                    "Details koennen geloescht oder fuer den API-Key nicht sichtbar sein.",
                    "Die Auswertung ist keine Stichprobe, aber zeigt nur die erreichbaren und "
                    "eindeutig zuordenbaren Kandidaten; Datenveraenderungen koennen Seiten beeinflussen.",
                ],
            }
            if not complete:
                result["limitations"].append(
                    "Das Seitenlimit wurde erreicht. Die Auswertung ist unvollstaendig und nicht repraesentativ."
                )
            await self._emit(__event_emitter__, "Sandbox-Auswertung abgeschlossen.", True)
            return json.dumps(result, ensure_ascii=False)
        except AnalysisError as exc:
            await self._emit(__event_emitter__, f"Sandbox-Auswertung abgebrochen: {exc}", True)
            return json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False)
        except (ClientError, FastMCPError, MCPError, httpx2.HTTPError, OSError, TimeoutError) as exc:
            await self._emit(__event_emitter__, "Sandbox-Auswertung wegen eines MCP-Fehlers abgebrochen.", True)
            return json.dumps(
                {"status": "error", "error": "MCP-Verbindung oder Abfrage fehlgeschlagen.",
                 "error_type": type(exc).__name__},
                ensure_ascii=False,
            )
