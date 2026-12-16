import asyncio
from dataclasses import replace
import importlib.util
import json
import logging
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastmcp import Client
from fastmcp.exceptions import ToolError


class DiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.path = Path(cls.directory.name) / "diagnostics.jsonl"
        with patch.dict(os.environ, {
            "NSP_BASE_URL": "https://private-host.example",
            "NSP_BEARER_TOKEN": "PRIVATE_TOKEN",
            "NSP_DIAGNOSTICS": "true",
            "NSP_DIAGNOSTIC_LOG": str(cls.path),
        }):
            spec = importlib.util.spec_from_file_location(
                "diagnostic_server", Path(__file__).resolve().parents[1] / "mcp-server.py")
            cls.server = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = cls.server
            spec.loader.exec_module(cls.server)

    @classmethod
    def tearDownClass(cls):
        for handler in cls.server.DIAGNOSTIC_LOG.handlers[:]:
            handler.close()
            cls.server.DIAGNOSTIC_LOG.removeHandler(handler)
        cls.directory.cleanup()
        sys.modules.pop("diagnostic_server", None)

    async def asyncSetUp(self):
        self.start = len(self.records())
        self.server.CLIENT.forbidden.clear()
        self.server.AGGREGATE_VARIANT_CACHE.clear()
        self.server.ACCESS_CACHE.clear()
        self.server.ODATA_COLLECTION_GUARD.clear()

    async def asyncTearDown(self):
        await self.server.CLIENT.close()

    def content_configuration_metadata(self):
        definitions = {
            "ContentFilterEntries": ("Id,ContentFilterSetId,Index,Name,ActionForUntrustedAndOutboundEMails,"
                                    "ActionForTrustedEmails,ActionForWebPortalEmails,ActionOnWebPortalMailsFallback"),
            "ContentFilterSets": "Id,Name,MessageSizeLimit,WebPortalUploadThreshold,NestedArchiveLimit",
            "ContentFilterActions": ("Name,AnalyzeInSandbox,UploadToSandbox,MaliciousAttachmentAction,"
                                    "AnalyzeInDeepFileAnalyzer,DeepFileAnalyzerStrictness,DeepFileAnalyzerFailureMode"),
        }
        types = "".join(
            f'<EntityType Name="{name}">' +
            "".join(f'<Property Name="{field}" Type="Edm.String"/>' for field in fields.split(",")) +
            ('<NavigationProperty Name="ContentFilterEntryConditions" Type="Collection(Test.Condition)"/>'
             if name == "ContentFilterEntries" else "") + "</EntityType>"
            for name, fields in definitions.items())
        sets = "".join(f'<EntitySet Name="{name}" EntityType="Test.{name}"/>' for name in definitions)
        return self.server.MetadataIndex(
            '<Edmx xmlns="http://docs.oasis-open.org/odata/ns/edm"><Schema Namespace="Test">' +
            types + '<EntityContainer Name="Container">' + sets + '</EntityContainer>' +
            '<Annotations Target="Test.Container/ContentFilterActions">'
            '<Annotation Term="Test.RequiredClaims" Qualifier="Read"><Collection><Record>'
            '<PropertyValue Property="Claims"><Collection><Record>'
            '<PropertyValue Property="Type" String="read"/>'
            '<PropertyValue Property="Value" String="contentFilterActions"/>'
            '</Record></Collection></PropertyValue></Record></Collection></Annotation>'
            '<Annotation Term="Test.RequiredClaims" Qualifier="Update"><Collection><Record>'
            '<PropertyValue Property="Claims"><Collection><Record>'
            '<PropertyValue Property="Type" String="manage"/>'
            '<PropertyValue Property="Value" String="contentFilterActions"/>'
            '</Record></Collection></PropertyValue></Record></Collection></Annotation>'
            '</Annotations></Schema></Edmx>')

    def content_configuration_data(self):
        return {
            "ContentFilterEntries": {"value": [
                {"Id": 1, "ContentFilterSetId": 2, "Name": "PDF", "Index": 0,
                 "ActionForUntrustedAndOutboundEMails": "Sandbox",
                 "ActionForTrustedEmails": None, "ActionForWebPortalEmails": "",
                 "ActionOnWebPortalMailsFallback": "ActionForTrustedMails",
                 "ContentFilterEntryConditions": [{
                     "Id": 3, "ContentFilterSetEntryId": 1, "FileName": "*.pdf",
                     "MinSize": 0, "MaxSize": 1000, "Scope": "FilesInsideArchivesOnly",
                     "FileTypes": [{"Id": 4, "ContentFilterSetEntryConditionId": 3,
                                    "MimeType": "application/pdf"}]}]}]},
            "ContentFilterSets": {"value": [{"Id": 2, "Name": "Inbound"}]},
            "ContentFilterActions": {"value": [
                {"@odata.type": "#Netatwork.NoSpamproxy.SmtpContentFilterAction",
                 "Name": "Sandbox", "AnalyzeInSandbox": True,
                 "UploadToSandbox": False, "MaliciousAttachmentAction": "RejectMailPermanently"}]},
        }

    async def test_content_configuration_links_conditions_and_candidate_actions(self):
        data = self.content_configuration_data()
        requests = []

        def handler(request):
            requests.append(request)
            name = request.url.path.rsplit("/", 1)[-1]
            return httpx.Response(200, json=data[name])

        await self.transport(handler)
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=self.content_configuration_metadata())):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("analyze_content_filter_configuration",
                                                {"content_filter_set_id": 2})
        out = result.structured_content
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["basis"], "configuration_only")
        self.assertEqual(len(requests), 3)
        entry = out["value"][0]
        self.assertEqual(entry["filter_set"]["Name"], "Inbound")
        self.assertEqual(entry["conditions"][0]["mime_types"], ["application/pdf"])
        self.assertEqual(entry["conditions"][0]["Scope"], "FilesInsideArchivesOnly")
        action = entry["actions_by_mail_class"]["ActionForUntrustedAndOutboundEMails"]
        self.assertEqual(action["resolution"], "exact_name_candidate")
        self.assertTrue(action["configuration"]["AnalyzeInSandbox"])
        self.assertFalse(action["configuration"]["UploadToSandbox"])
        self.assertEqual(action["configuration"]["MaliciousAttachmentAction"], "RejectMailPermanently")
        self.assertEqual(action["action_type"], "#Netatwork.NoSpamproxy.SmtpContentFilterAction")
        self.assertEqual(entry["actions_by_mail_class"]["ActionForTrustedEmails"]["resolution"], "not_configured")
        entry_request = next(r for r in requests if r.url.path.endswith("/ContentFilterEntries"))
        self.assertEqual(entry_request.url.params["$filter"], "ContentFilterSetId eq 2")
        self.assertLessEqual(len(json.dumps(out, indent=2)), 32000)
        action_request = next(r for r in requests if r.url.path.endswith("/ContentFilterActions"))
        self.assertNotIn("Id", action_request.url.params["$select"].split(","))
        self.assertEqual(action_request.url.params["$orderby"], "Name")

    async def test_content_configuration_unresolved_and_ambiguous_names_are_not_guessed(self):
        data = self.content_configuration_data()
        data["ContentFilterActions"]["value"].append({"Name": "Sandbox"})
        data["ContentFilterEntries"]["value"][0]["ActionForTrustedEmails"] = "Missing"
        await self.transport(lambda r: httpx.Response(200, json=data[r.url.path.rsplit("/", 1)[-1]]))
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=self.content_configuration_metadata())):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("analyze_content_filter_configuration")
        out = result.structured_content
        self.assertEqual(out["status"], "incomplete")
        bindings = out["value"][0]["actions_by_mail_class"]
        self.assertEqual(bindings["ActionForUntrustedAndOutboundEMails"]["resolution"], "ambiguous")
        self.assertIsNone(bindings["ActionForUntrustedAndOutboundEMails"]["configuration"])
        self.assertEqual(bindings["ActionForTrustedEmails"]["resolution"], "unresolved")

    async def test_content_configuration_rejects_incomplete_catalogs_and_invalid_associations(self):
        for broken in ("catalog", "catalog_bound", "conditions", "mime", "filter",
                       "oversized_entry", "empty_next_page"):
            data = self.content_configuration_data()
            if broken == "catalog":
                data["ContentFilterActions"]["@odata.nextLink"] = "more"
            elif broken == "catalog_bound":
                data["ContentFilterActions"]["value"] *= 500
            elif broken == "conditions":
                data["ContentFilterEntries"]["value"][0].pop("ContentFilterEntryConditions")
            elif broken == "mime":
                data["ContentFilterEntries"]["value"][0]["ContentFilterEntryConditions"][0]["FileTypes"][0][
                    "ContentFilterSetEntryConditionId"] = 99
            elif broken == "filter":
                data["ContentFilterEntries"]["value"][0]["ContentFilterSetId"] = 99
            elif broken == "oversized_entry":
                data["ContentFilterEntries"]["value"][0]["Name"] = "x" * 40000
            else:
                data["ContentFilterEntries"] = {"value": [], "@odata.nextLink": "more"}
            await self.transport(lambda r: httpx.Response(200, json=data[r.url.path.rsplit("/", 1)[-1]]))
            with patch.object(self.server, "metadata_index", AsyncMock(return_value=self.content_configuration_metadata())):
                async with Client(self.server.mcp) as client:
                    result = await client.call_tool("analyze_content_filter_configuration",
                                                    {"content_filter_set_id": 2})
            self.assertEqual(result.structured_content["status"], "error", broken)
            await self.server.CLIENT.close()

    async def test_content_configuration_size_bound_and_next_skip(self):
        data = self.content_configuration_data()
        first = data["ContentFilterEntries"]["value"][0]
        data["ContentFilterEntries"]["value"] = [
            {**first, "Id": i, "Name": "x" * 3000, "ContentFilterEntryConditions": []} for i in range(1, 26)]
        await self.transport(lambda r: httpx.Response(200, json=data[r.url.path.rsplit("/", 1)[-1]]))
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=self.content_configuration_metadata())):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("analyze_content_filter_configuration",
                                                {"top": 25, "skip": 10})
        out = result.structured_content
        self.assertTrue(out["response_size_limited"])
        self.assertLessEqual(len(json.dumps(out, indent=2)), 32000)
        self.assertEqual(out["next_skip"], 10 + out["row_count"])
        self.assertGreater(out["row_count"], 0)

    async def test_content_configuration_respects_allowlist(self):
        handler = AsyncMock()
        await self.transport(handler)
        with patch.object(self.server, "SETTINGS", replace(self.server.SETTINGS,
                                                          config_allowlist=frozenset({"ContentFilterEntries"}))):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("analyze_content_filter_configuration")
        self.assertEqual(result.structured_content["status"], "error")
        handler.assert_not_called()

    async def test_permission_hints_are_read_only_and_preserved_by_collection_cache(self):
        index = self.content_configuration_metadata()
        requests = []
        await self.transport(lambda r: (requests.append(r) or httpx.Response(403)))
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=index)):
            async with Client(self.server.mcp) as client:
                first = await client.call_tool("list_configuration_entities", {"entity_set": "ContentFilterActions"})
                cached = await client.call_tool("list_configuration_entities", {"entity_set": "ContentFilterActions"})
        hint = first.structured_content["permission_hint"]
        self.assertEqual(hint["claim_alternatives"], [
            {"Claims": [{"Type": "read", "Value": "contentFilterActions"}]}])
        self.assertNotIn("manage", json.dumps(hint))
        self.assertEqual(cached.structured_content["permission_hint"], hint)
        self.assertEqual(len(requests), 1)

    async def test_permission_metadata_failure_preserves_original_403_without_recursion(self):
        self.server._METADATA_CACHE.clear()
        requests = []
        await self.transport(lambda r: (requests.append(r) or httpx.Response(403)))
        with self.assertRaises(self.server.NspError) as raised:
            await self.server.CLIENT.request("GET", self.server.CONFIG + "/ProductInformation")
        self.assertEqual(raised.exception.status_code, 403)
        self.assertEqual(raised.exception.permission_hint["status"], "metadata_unavailable")
        self.assertEqual(len(requests), 2)
        with self.assertRaises(self.server.NspError):
            await self.server.CLIENT.request("GET", self.server.CONFIG + "/ProductInformation")
        self.assertEqual(len(requests), 2)

    async def test_permission_hints_singleton_and_optional_source(self):
        index = self.server.MetadataIndex('''<Edmx xmlns="http://docs.oasis-open.org/odata/ns/edm">
          <Schema Namespace="Test"><EntityType Name="Product"><Property Name="Name" Type="Edm.String"/></EntityType>
          <EntityContainer Name="C"><Singleton Name="ProductInformation" Type="Test.Product"/></EntityContainer>
          <Annotations Target="Test.C/ProductInformation"><Annotation Term="Test.RequiredClaims" Qualifier="Read">
          <Collection><Record><PropertyValue Property="Claims"><Collection><Record>
          <PropertyValue Property="Type" String="read"/><PropertyValue Property="Value" String="productInfo"/>
          </Record></Collection></PropertyValue></Record></Collection>
          </Annotation></Annotations></Schema></Edmx>''')
        await self.transport(lambda r: httpx.Response(403))
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=index)):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("get_configuration_singleton", {"name": "ProductInformation"})
            optional = await self.server.optional_source(
                self.server.CLIENT.request("GET", self.server.CONFIG + "/ProductInformation"))
        self.assertEqual(result.structured_content["http_status"], 403)
        self.assertEqual(optional["status"], "not_permitted")
        self.assertEqual(result.structured_content["permission_hint"], optional["permission_hint"])
        self.assertEqual(optional["permission_hint"]["claim_alternatives"][0]["Claims"][0]["Value"], "productInfo")

    async def test_permission_hint_preserves_alternative_claim_groups(self):
        index = self.content_configuration_metadata()
        annotation = index.annotations["Test.Container/ContentFilterActions"][0]
        value = self.server.MetadataIndex._annotation_value(annotation)
        value[0]["Claims"].append({"Type": "read", "Value": "second"})
        value.append({"Claims": [{"Type": "read", "Value": "alternative"}]})
        with patch.object(index, "describe", return_value={
                "declared_constraints": {"RequiredClaims:Read": value}}):
            with patch.object(self.server, "metadata_index", AsyncMock(return_value=index)):
                hint = await self.server.declared_read_permission(self.server.CONFIG + "/ContentFilterActions")
        self.assertEqual(hint["claim_alternatives"], value)
        self.assertEqual(len(hint["claim_alternatives"][0]["Claims"]), 2)
        self.assertEqual(len(hint["claim_alternatives"]), 2)

    async def test_content_configuration_permission_error_is_not_empty_success(self):
        data = self.content_configuration_data()

        def handler(request):
            name = request.url.path.rsplit("/", 1)[-1]
            return httpx.Response(403) if name == "ContentFilterActions" else httpx.Response(200, json=data[name])

        await self.transport(handler)
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=self.content_configuration_metadata())):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("analyze_content_filter_configuration")
        self.assertEqual(result.structured_content["status"], "error")
        self.assertEqual(result.structured_content["http_status"], 403)
        self.assertEqual(result.structured_content["permission_hint"]["resource"], "ContentFilterActions")
        self.assertNotIn("value", result.structured_content)

    async def test_content_configuration_nested_paging_is_explicitly_incomplete(self):
        data = self.content_configuration_data()
        data["ContentFilterEntries"]["value"][0]["ContentFilterEntryConditions"][0]["FileTypes@odata.nextLink"] = "more"
        await self.transport(lambda r: httpx.Response(200, json=data[r.url.path.rsplit("/", 1)[-1]]))
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=self.content_configuration_metadata())):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("analyze_content_filter_configuration")
        self.assertEqual(result.structured_content["status"], "incomplete")
        self.assertEqual(result.structured_content["issues"][0]["error_code"], "mime_conditions_paged")

    def test_nested_expand_split_keeps_inner_commas_and_rejects_bad_parentheses(self):
        value = "Conditions($select=Id,Scope;$expand=FileTypes($select=Id,MimeType)),Actions($select=Name)"
        self.assertEqual(self.server.split_query_fields(value), [
            "Conditions($select=Id,Scope;$expand=FileTypes($select=Id,MimeType))", "Actions($select=Name)"])
        for invalid in ("Conditions(", "Conditions)"):
            with self.assertRaisesRegex(ValueError, "Unbalanced"):
                self.server.split_query_fields(invalid)

    async def test_direct_operations_queries_blocked_without_api_requests(self):
        handler = AsyncMock()
        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            for arguments in ({}, {"count_only": True, "filter_expression": "Type eq 'SandboxAnalysis'"},
                              {"apply": "filter(true)/groupby((Type),aggregate($count as n))"}):
                result = await client.call_tool("query_message_tracking",
                                                {"entity_set": "Operations", **arguments})
                self.assertEqual(result.structured_content["status"], "error")
                self.assertIn("disabled", result.structured_content["message"])
        handler.assert_not_called()

    async def test_sandbox_analyses_time_type_summary_and_paging(self):
        def handler(request):
            self.assertIn("Operation/Type eq 'SandboxAnalysis'", request.url.params["$filter"])
            self.assertIn("Created ge", request.url.params["$filter"])
            self.assertIn("Created lt", request.url.params["$filter"])
            self.assertEqual(request.url.params["$expand"],
                             "Operation,MessageTrackSummary($select=Id,Sender,HeaderFrom,"
                             "FirstRecipient,RecipientCount,Sent,Status,DetailsWereDeleted)")
            self.assertEqual(request.url.params["$skip"], "2")
            return httpx.Response(200, json={"value": [
                {"Id": i, "MessageTrackId": 7, "Created": "2026-11-05T12:00:00Z",
                 "MessageTrackSummary": {"Id": 7, "Status": "TemporarilyBlocked"},
                 "Operation": {"Type": "SandboxAnalysis", "Data":
                               '{"sandboxAnalysisStatus":"TemporarilyRejectedUnknownAttachments"}'}}
                for i in (4, 3, 2)]})

        await self.transport(handler)
        fixed_now = self.server.datetime.fromisoformat("2026-11-06T12:00:00+00:00")
        with patch.object(self.server, "datetime", wraps=self.server.datetime) as clock:
            clock.now.return_value = fixed_now
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("get_sandbox_analyses",
                                                {"hours_back": 48, "top": 2, "skip": 2})
        data = result.structured_content
        self.assertEqual(data["period_basis"], "operation_created")
        self.assertEqual(data["row_count"], 2)
        self.assertEqual(data["next_skip"], 4)
        self.assertIsNone(data["malware_case_count"])
        self.assertEqual(data["value"][0]["MessageTrackSummary"]["Id"], 7)
        self.assertEqual(data["value"][0]["parsed_data"]["sandboxAnalysisStatus"],
                         "TemporarilyRejectedUnknownAttachments")

    def test_compact_sandbox_page_avoids_duplicate_data_and_large_summary(self):
        rows = [{"Id": 1, "MessageTrackId": 7, "Created": "2026-11-05T12:00:00Z",
                 "Operation": {"Type": "SandboxAnalysis", "Data": json.dumps({
                     "sandboxAnalysisStatus": "TemporarilyRejectedUnknownAttachments",
                     "sandboxAnalysisResults": [{"fileName": "example.pdf", "status": "Unknown"}],
                     "recipients": [{"localPart": "sales", "domain": "example.invalid"}]})},
                 "MessageTrackSummary": {"Id": 7, "Sender": "sender@example.invalid",
                                         "Subject": "irrelevant" * 5000}}]
        data = self.server.operation_page(rows, 25, 0, {}, compact=True)
        self.assertLess(len(json.dumps(data, indent=2)), 32000)
        self.assertNotIn("Operation", data["value"][0])
        self.assertNotIn("Subject", data["value"][0]["MessageTrackSummary"])
        self.assertEqual(data["value"][0]["operation_type"], "SandboxAnalysis")
        self.assertEqual(data["value"][0]["parsed_data"]["sandboxAnalysisResults"][0]["fileName"],
                         "example.pdf")
        self.assertEqual(data["value"][0]["parsed_data"]["recipients"][0]["localPart"], "sales")

    def test_operation_response_budget_preserves_paging_without_skipping_rows(self):
        rows = [{"Id": i, "MessageTrackId": 7, "Operation": {
            "Type": "SandboxAnalysis", "Data": json.dumps({"fileName": "x" * 4000})}}
                for i in range(201)]
        for compact in (False, True):
            data = self.server.operation_page(rows, 200, 10, {}, compact=compact)
            self.assertLessEqual(len(json.dumps(data, indent=2)), 32000)
            self.assertGreater(data["row_count"], 0)
            self.assertLess(data["row_count"], 200)
            self.assertTrue(data["response_size_limited"])
            self.assertTrue(data["has_more"])
            self.assertEqual(data["next_skip"], 10 + data["row_count"])
            self.assertEqual(data["value"][-1]["Id"], data["row_count"] - 1)
            self.assertEqual(data["value"][-1]["parsed_data"]["fileName"], "x" * 4000)

    def test_oversized_single_operation_is_explicit_error_not_empty_success(self):
        rows = [{"Id": 1, "Operation": {"Type": "SandboxAnalysis",
                                       "Data": json.dumps({"fileName": "x" * 40000})}}]
        with self.assertRaisesRegex(self.server.NspError, "exceeds"):
            self.server.operation_page(rows, 25, 0, {}, compact=True)

    async def test_sandbox_only_detections_scans_pages_and_verifies_rows(self):
        infected = json.dumps({"sandboxAnalysisStatus": "PermanentlyRejected", "sandboxAnalysisResults": [
            {"fileName": "test.docx", "status": "Infected", "action": "RejectMailPermanently"}]})
        false_hit = json.dumps({"sandboxAnalysisStatus": "NoMalwareFound", "sandboxAnalysisResults": [
            {"fileName": "Infected-report.pdf", "status": "Clean"}]})
        seen = []

        def handler(request):
            seen.append(request.url.params["$filter"])
            return httpx.Response(200, json={"value": [
                {"Id": 2, "MessageTrackId": 9, "Created": "2026-11-05T12:00:00Z",
                 "MessageTrackSummary": {"Id": 9, "Sender": "a@example.invalid"},
                 "Operation": {"Type": "SandboxAnalysis", "Data": infected}},
                {"Id": 1, "MessageTrackId": 8, "Created": "2026-11-05T11:00:00Z",
                 "MessageTrackSummary": {"Id": 8},
                 "Operation": {"Type": "SandboxAnalysis", "Data": false_hit}}]})

        await self.transport(handler)
        fixed_now = self.server.datetime.fromisoformat("2026-11-06T12:00:00+00:00")
        with patch.object(self.server, "datetime", wraps=self.server.datetime) as clock:
            clock.now.return_value = fixed_now
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("get_sandbox_analyses",
                                                {"hours_back": 2400, "only_detections": True})
                plain = await client.call_tool("get_sandbox_analyses", {"hours_back": 48})
        data = result.structured_content
        self.assertNotIn("contains(Operation/Data", seen[0])
        self.assertNotIn("Infected", seen[1])
        self.assertEqual(data["hours_back"], 2400)
        self.assertEqual(data["scanned_operations_on_page"], 2)
        self.assertEqual(data["confirmed_detections_on_page"], 1)
        detection = data["value"][0]["sandbox_detection"]
        self.assertTrue(detection["confirmed"])
        self.assertEqual(detection["infected_files"][0]["file_name"], "test.docx")
        self.assertEqual(data["row_count"], 1)
        self.assertFalse(plain.structured_content["only_detections"])

    async def test_sandbox_empty_detection_page_advances_by_scanned_rows(self):
        requests = []
        def handler(request):
            skip = int(request.url.params["$skip"])
            requests.append(skip)
            rows = [
                {"Id": i, "MessageTrackId": i, "Created": "2026-11-05T12:00:00Z",
                 "Operation": {"Type": "SandboxAnalysis", "Data": json.dumps({
                     "sandboxAnalysisStatus": "PermanentlyRejected" if i == 1 else "NoMalwareFound"})}}
                for i in (3, 2, 1)
            ]
            return httpx.Response(200, json={"value": rows[skip:skip+3]})

        await self.transport(handler)
        fixed_now = self.server.datetime.fromisoformat("2026-11-06T12:00:00+00:00")
        with patch.object(self.server, "datetime", wraps=self.server.datetime) as clock:
            clock.now.return_value = fixed_now
            async with Client(self.server.mcp) as client:
                first = (await client.call_tool("get_sandbox_analyses",
                         {"hours_back": 48, "top": 2, "only_detections": True})).structured_content
                second = (await client.call_tool("get_sandbox_analyses",
                          {"hours_back": 48, "top": 2, "skip": first["next_skip"],
                           "only_detections": True})).structured_content
        self.assertEqual(first["value"], [])
        self.assertTrue(first["has_more"])
        self.assertEqual(first["scanned_operations_on_page"], 2)
        self.assertEqual(first["next_skip"], 2)
        self.assertEqual(second["confirmed_detections_on_page"], 1)
        self.assertEqual(second["value"][0]["Id"], 1)
        self.assertFalse(second["has_more"])
        self.assertEqual(requests, [0, 2])

    async def test_sandbox_detection_scan_surfaces_unparseable_evidence(self):
        await self.transport(lambda request: httpx.Response(200, json={"value": [{
            "Id": 1, "MessageTrackId": 1, "Created": "2026-11-05T12:00:00Z",
            "Operation": {"Type": "SandboxAnalysis", "Data": "not-json"}}]}))
        fixed_now = self.server.datetime.fromisoformat("2026-11-06T12:00:00+00:00")
        with patch.object(self.server, "datetime", wraps=self.server.datetime) as clock:
            clock.now.return_value = fixed_now
            async with Client(self.server.mcp) as client:
                result = (await client.call_tool("get_sandbox_analyses",
                          {"hours_back": 48, "only_detections": True})).structured_content
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["value"][0]["parse_error"], "operation_data_invalid_json")
        self.assertEqual(result["confirmed_detections_on_page"], 0)

    async def test_sandbox_detection_scans_unmatched_before_response_budget(self):
        rows = [{"Id": i, "MessageTrackId": i, "Created": "2026-11-05T12:00:00Z",
                 "Operation": {"Type": "SandboxAnalysis", "Data": json.dumps({
                     "sandboxAnalysisStatus": "NoMalwareFound", "data": "x" * 14000})}}
                for i in (3, 2, 1)]
        await self.transport(lambda request: httpx.Response(200, json={"value": rows}))
        fixed_now = self.server.datetime.fromisoformat("2026-11-06T12:00:00+00:00")
        with patch.object(self.server, "datetime", wraps=self.server.datetime) as clock:
            clock.now.return_value = fixed_now
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("get_sandbox_analyses",
                        {"hours_back": 48, "top": 3, "only_detections": True})).structured_content
        self.assertFalse(data["response_size_limited"])
        self.assertFalse(data["has_more"])
        self.assertEqual(data["value"], [])
        self.assertEqual(data["scanned_operations_on_page"], 3)
        self.assertIsNone(data["next_skip"])

    async def test_sandbox_detection_continuation_respects_response_size(self):
        rows = [{"Id": i, "MessageTrackId": i, "Created": "2026-11-05T12:00:00Z",
                 "Operation": {"Type": "SandboxAnalysis", "Data": json.dumps({
                     "sandboxAnalysisStatus": "PermanentlyRejected" if i != 3 else "NoMalwareFound",
                     "data": "x" * 20000})}}
                for i in (3, 2, 1)]
        await self.transport(lambda request: httpx.Response(200, json={"value": rows}))
        fixed_now = self.server.datetime.fromisoformat("2026-11-06T12:00:00+00:00")
        with patch.object(self.server, "datetime", wraps=self.server.datetime) as clock:
            clock.now.return_value = fixed_now
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("get_sandbox_analyses",
                        {"hours_back": 48, "top": 3, "only_detections": True})).structured_content
        self.assertTrue(data["response_size_limited"])
        self.assertTrue(data["has_more"])
        self.assertEqual([row["Id"] for row in data["value"]], [2])
        self.assertEqual(data["scanned_operations_on_page"], 2)
        self.assertEqual(data["next_skip"], 2)

    async def test_apply_folds_filter_and_bounds_response(self):
        seen = []

        def handler(request):
            seen.append(request.url.params)
            return httpx.Response(200, json={"value": [
                {"Operation": {"Data": "x" * 900}, "n": 1} for _ in range(512)]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("query_message_tracking", {
                "entity_set": "Actions", "filter_expression": "Name eq 'a@b.example'",
                "apply": "groupby((Name),aggregate($count as n))", "order_by": "Name", "skip": 7})
        data = result.structured_content
        params = [p for p in seen if "$apply" in p][0]
        self.assertEqual(params["$apply"],
                         "filter(Name eq 'a@b.example')/groupby((Name),aggregate($count as n))")
        self.assertNotIn("$filter", params)
        self.assertEqual(data["row_count"], 512)
        self.assertTrue(data["response_size_limited"])
        self.assertGreater(data["returned_rows"], 0)
        self.assertLess(data["returned_rows"], 512)
        self.assertEqual(data["ignored_options"], ["order_by", "skip"])
        self.assertLessEqual(len(json.dumps(data, indent=2)), 32000)

    async def test_apply_page_continues_after_budget_and_preserves_every_row(self):
        requests = []
        rows = [{"Name": f"{i:03}", "payload": "x" * 1500} for i in range(45)]

        def handler(request):
            params = request.url.params
            if "$apply" not in params:
                return httpx.Response(404)
            requests.append(params)
            skip, top = int(params["$skip"]), int(params["$top"])
            return httpx.Response(200, json={"value": rows[skip:skip + top]})

        await self.transport(handler)
        seen = []
        skip = 0
        async with Client(self.server.mcp) as client:
            while True:
                result = await client.call_tool("query_message_tracking", {
                    "entity_set": "Actions", "apply": "groupby((Name),aggregate($count as n))",
                    "filter_expression": "Decision eq 'Pass'", "order_by": "Name",
                    "apply_page": True, "top": 30, "skip": skip})
                data = result.structured_content
                self.assertLessEqual(len(json.dumps(data, indent=2)), 32000)
                self.assertIsNone(data["total_rows"])
                seen.extend(row["Name"] for row in data["value"])
                if not data["has_more"]:
                    self.assertIsNone(data["next_skip"])
                    break
                self.assertGreater(data["next_skip"], skip)
                skip = data["next_skip"]
        self.assertEqual(seen, [row["Name"] for row in rows])
        self.assertEqual(requests[0]["$top"], "31")
        self.assertEqual(requests[0]["$orderby"], "Name")
        self.assertIn("filter(Decision eq 'Pass')/", requests[0]["$apply"])
        self.assertLess(int(requests[1]["$skip"]), 30)

    async def test_apply_page_rejects_unstable_and_unsupported_paging(self):
        async with Client(self.server.mcp) as client:
            for arguments in (
                {"apply_page": True, "order_by": "Name"},
                {"apply_page": True, "apply": "groupby((Name,Decision),aggregate($count as n))",
                 "order_by": "Name"},
                {"apply_page": True, "apply": "aggregate($count as n)", "order_by": "Name"},
            ):
                result = await client.call_tool("query_message_tracking", {"entity_set": "Actions", **arguments})
                self.assertEqual(result.structured_content["status"], "error")
        await self.transport(lambda request: httpx.Response(
            200, json={"value": [{"Name": "x"}], "@odata.nextLink": "https://example.invalid/next"}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("query_message_tracking", {
                "entity_set": "Actions", "apply": "groupby((Name),aggregate($count as n))",
                "order_by": "Name", "apply_page": True})
        self.assertEqual(result.structured_content["status"], "error")

    async def test_apply_page_fails_when_one_row_cannot_fit(self):
        await self.transport(lambda request: httpx.Response(
            200, json={"value": [{"Name": "x", "payload": "x" * 33000}]}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("query_message_tracking", {
                "entity_set": "Actions", "apply": "groupby((Name),aggregate($count as n))",
                "order_by": "Name", "apply_page": True})
        self.assertEqual(result.structured_content["status"], "error")

    async def test_sandbox_analyses_rejects_wrong_engine_and_time(self):
        for row in ({"Operation": {"Type": "MalwareScan"}, "Created": "2026-11-05T12:00:00Z"},
                    {"Operation": {"Type": "SandboxAnalysis"}, "Created": "2000-01-01T00:00:00Z"},
                    {"Operation": {"Type": "SandboxAnalysis"}, "Created": "invalid"}):
            await self.transport(lambda request: httpx.Response(200, json={"value": [row]}))
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("get_sandbox_analyses")
            self.assertEqual(result.structured_content["status"], "error")
            await self.server.CLIENT.close()

    async def test_sandbox_analyses_does_not_hide_permission_errors(self):
        await self.transport(lambda request: httpx.Response(403, json={"error": "Forbidden"}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_sandbox_analyses")
        self.assertEqual(result.structured_content["http_status"], 403)
        self.assertEqual(result.structured_content["status"], "error")

    async def test_message_operations_preserve_engine_identity_and_unknown_result(self):
        requests = []
        rows = [
            {"Id": 1, "MessageTrackId": 7, "Operation": {"Type": "MalwareScan", "Data":
             '{"action":"RejectPermanent","infectedMailParts":["example.bin"]}'}},
            {"Id": 2, "MessageTrackId": 7, "Operation": {"Type": "SandboxAnalysis", "Data":
             '{"sandboxAnalysisStatus":"TemporarilyRejectedUnknownAttachments",'
             '"sandboxAnalysisResults":[{"fileName":"sample.pdf","status":"Unknown","action":"None"}]}'}},
            {"Id": 3, "MessageTrackId": 7, "Operation": {"Type": "Heimdall", "Data": '{"aggregatedAction":"None"}'}},
        ]

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"value": rows})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_message_operations", {"message_id": 7, "top": 2})
        data = result.structured_content
        self.assertEqual(data["value"][0]["Operation"]["Type"], "MalwareScan")
        self.assertEqual(data["value"][1]["parsed_data"]["sandboxAnalysisResults"][0]["status"], "Unknown")
        self.assertTrue(data["has_more"])
        self.assertEqual(data["next_skip"], 2)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].url.params["$filter"], "MessageTrackId eq 7")
        self.assertEqual(requests[0].url.params["$expand"], "Operation")
        self.assertNotIn("malware_findings", data)

    async def test_message_operations_invalid_payload_is_explicit_incomplete(self):
        rows = [{"Id": 1, "MessageTrackId": 7, "Operation": {"Type": "SandboxAnalysis", "Data": "invalid"}},
                {"Id": 2, "MessageTrackId": 7, "Operation": None}]
        await self.transport(lambda request: httpx.Response(200, json={"value": rows}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_message_operations", {"message_id": 7})
        self.assertEqual(result.structured_content["status"], "incomplete")
        self.assertEqual(len(result.structured_content["issues"]), 2)
        self.assertEqual(result.structured_content["value"][0]["Operation"]["Data"], "invalid")

    async def test_message_operations_rejects_ignored_filter(self):
        await self.transport(lambda request: httpx.Response(200, json={"value": [
            {"Id": 1, "MessageTrackId": 8, "Operation": {"Data": "{}"}}]}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_message_operations", {"message_id": 7})
        self.assertEqual(result.structured_content["status"], "error")
        self.assertIn("ignored", result.structured_content["message"])

    async def test_diagnosis_includes_operations_and_retention_limits(self):
        def handler(request):
            if request.url.path.endswith("/MessageOperations"):
                return httpx.Response(200, json={"value": []})
            if request.url.path.endswith("(7)"):
                return httpx.Response(200, json={"Id": 7, "DetailsWereDeleted": True,
                                                "UrlSafeguardInfoWasDeleted": True})
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("diagnose_message", {"message_id": 7})
        self.assertEqual(result.structured_content["operations"]["row_count"], 0)
        self.assertTrue(result.structured_content["evidence_limits"]["details_were_deleted"])
        self.assertTrue(result.structured_content["evidence_limits"]["url_safeguard_info_was_deleted"])

    async def test_diagnosis_sends_parsed_operation_data_once(self):
        def handler(request):
            if request.url.path.endswith("/MessageOperations"):
                return httpx.Response(200, json={"value": [
                    {"Id": 1, "MessageTrackId": 7, "Operation": {"Type": "SandboxAnalysis",
                                                                 "Data": '{"sandboxAnalysisStatus":"X"}'}},
                    {"Id": 2, "MessageTrackId": 7, "Operation": {"Type": "Other", "Data": "invalid"}}]})
            if request.url.path.endswith("(7)"):
                return httpx.Response(200, json={"Id": 7})
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("diagnose_message", {"message_id": 7})
        rows = result.structured_content["operations"]["value"]
        self.assertNotIn("Data", rows[0]["Operation"])
        self.assertEqual(rows[0]["Operation"]["Type"], "SandboxAnalysis")
        self.assertEqual(rows[0]["parsed_data"]["sandboxAnalysisStatus"], "X")
        self.assertEqual(rows[1]["Operation"]["Data"], "invalid")

    def query_metadata(self):
        return self.server.MetadataIndex('''<edmx:Edmx
          xmlns:edmx="http://docs.oasis-open.org/odata/ns/edmx">
          <edmx:DataServices><Schema Namespace="Test"
          xmlns="http://docs.oasis-open.org/odata/ns/edm">
          <EntityType Name="Base"><Property Name="Id" Type="Edm.Int32"/></EntityType>
          <ComplexType Name="RecallSummary"><Property Name="Timestamp" Type="Edm.DateTimeOffset"/></ComplexType>
          <EntityType Name="Summary" BaseType="Test.Base">
          <Property Name="Sent" Type="Edm.DateTimeOffset"/>
          </EntityType>
          <EntityType Name="Recall" BaseType="Test.Base">
          <Property Name="Summary" Type="Test.RecallSummary"/>
          <NavigationProperty Name="MessageTrackSummary" Type="Test.Summary"/>
          <NavigationProperty Name="Messages" Type="Collection(Test.Summary)"/>
          </EntityType><EntityContainer Name="Container">
          <EntitySet Name="Recalls" EntityType="Test.Recall"/>
          </EntityContainer></Schema></edmx:DataServices></edmx:Edmx>''')

    def annotated_metadata(self):
        return self.server.MetadataIndex('''<Edmx xmlns="http://docs.oasis-open.org/odata/ns/edm">
          <Schema Namespace="Test">
          <EnumType Name="Decision" IsFlags="true"><Member Name="Pass" Value="1"/></EnumType>
          <ComplexType Name="RecallSummary"><Property Name="Timestamp" Type="Edm.DateTimeOffset"
          Nullable="false"/></ComplexType>
          <EntityType Name="Base"><Property Name="Decision" Type="Test.Decision" Nullable="false">
          <Annotation Term="Org.OData.Core.V1.Description"><String>Do not invent Quarantine enum.</String></Annotation>
          </Property></EntityType>
          <EntityType Name="Recall" BaseType="Test.Base"><Property Name="Summary" Type="Test.RecallSummary"/>
          <Property Name="Id" Type="Edm.Int32"/></EntityType>
          <EntityContainer Name="Container"><EntitySet Name="Recalls" EntityType="Test.Recall">
          <Annotation Term="Capabilities.FilterRestrictions"><Record>
          <PropertyValue Property="RequiresFilter" Bool="true"/>
          <PropertyValue Property="NonFilterableProperties"><Collection><PropertyPath>Id</PropertyPath>
          </Collection></PropertyValue></Record></Annotation></EntitySet></EntityContainer>
          <Annotations Target="Test.Container/Recalls">
          <Annotation Term="Core.Description" String="Recall entries, not deduplicated events."/>
          <Annotation Term="Test.RequiredClaims" Qualifier="Read"><Collection><Record>
          <PropertyValue Property="Claims"><Collection><Record>
          <PropertyValue Property="Type" String="read"/><PropertyValue Property="Value" String="messageTracking"/>
          </Record></Collection></PropertyValue></Record></Collection></Annotation></Annotations>
          <Annotations Target="Test.Recall/Summary"><Annotation Term="Core.Description" String="Recall details."/></Annotations>
          <Annotations Target="Test.RecallSummary/Timestamp"><Annotation Term="Core.Description" String="Recall time."/></Annotations>
          </Schema></Edmx>''')

    def test_external_descriptions_and_real_enum_definition(self):
        data = self.annotated_metadata().describe("Recalls")
        self.assertEqual(data["description"], "Recall entries, not deduplicated events.")
        fields = {p["name"]: p for p in data["properties"]}
        self.assertEqual(fields["Summary"]["description"], "Recall details.")
        self.assertEqual(fields["Summary"]["type_details_name"], "Test.RecallSummary")
        self.assertEqual(fields["Decision"]["values"], ["Pass"])
        self.assertEqual(fields["Decision"]["enum_definition"],
                         {"is_flags": True, "members": [{"name": "Pass", "value": "1"}]})
        self.assertFalse(fields["Decision"]["nullable"])
        self.assertIn("Quarantine", fields["Decision"]["description"])
        self.assertNotIn("Quarantine", fields["Decision"]["values"])

    def test_declared_claims_and_filter_restrictions_are_exposed(self):
        data = self.annotated_metadata().describe("Recalls")
        constraints = data["declared_constraints"]
        self.assertEqual(constraints["FilterRestrictions"],
                         {"RequiresFilter": True, "NonFilterableProperties": ["Id"]})
        self.assertEqual(constraints["RequiredClaims:Read"],
                         [{"Claims": [{"Type": "read", "Value": "messageTracking"}]}])
        self.assertIn("do not prove", data["interpretation_hint"])

    def test_complex_type_descriptions_and_nullable_defaults(self):
        index = self.annotated_metadata()
        short = index.describe("RecallSummary")
        self.assertEqual(short["kind"], "ComplexType")
        self.assertEqual(short["properties"][0]["description"], "Recall time.")
        self.assertFalse(short["properties"][0]["nullable"])
        self.assertEqual(short["properties"], index.describe("Test.RecallSummary")["properties"])
        self.assertIn("Test.RecallSummary", index.overview()["complex_types"])
        self.assertTrue(index.describe("Recalls")["properties"][0]["nullable"])

    def test_description_alias_resolution_and_length_limit(self):
        index = self.server.MetadataIndex('''<Edmx xmlns="http://docs.oasis-open.org/odata/ns/edm">
        <Reference><Include Alias="C" Namespace="Org.OData.Core.V1"/></Reference>
        <Schema Namespace="Test"><ComplexType Name="Info"><Property Name="Value" Type="Edm.String">
        <Annotation Term="C.Description" String="''' + "x" * 250 + '''"/>
        </Property></ComplexType></Schema></Edmx>''')
        self.assertEqual(len(index.describe("Info")["properties"][0]["description"]), 200)

    async def test_metadata_tool_can_describe_complex_type_without_extra_requests(self):
        index = self.annotated_metadata()
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=index)):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("get_message_tracking_metadata",
                                                {"entity_set": "RecallSummary"})
                self.assertEqual(result.structured_content["kind"], "ComplexType")
                result = await client.call_tool("get_configuration_metadata",
                                                {"entity_set": "Test.RecallSummary"})
                self.assertEqual(result.structured_content["properties"][0]["name"], "Timestamp")

    async def test_tracking_metadata_large_enum_is_available_on_demand(self):
        members = "".join(f'<Member Name="Item{i}" Value="{i}"/>' for i in range(337))
        index = self.server.MetadataIndex(
            '<Edmx xmlns="http://docs.oasis-open.org/odata/ns/edm"><Schema Namespace="Test">'
            f'<EnumType Name="Large">{members}</EnumType>'
            '<EntityType Name="Summary"><Property Name="Cipher" Type="Test.Large"/>'
            '<Property Name="Id" Type="Edm.Int32"/></EntityType>'
            '<EntityContainer Name="Container"><EntitySet Name="MessageTrackSummaries" '
            'EntityType="Test.Summary"/></EntityContainer></Schema></Edmx>')
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=index)):
            async with Client(self.server.mcp) as client:
                overview = await client.call_tool(
                    "get_message_tracking_metadata", {"entity_set": "MessageTrackSummaries"})
                prop = overview.structured_content["properties"][0]
                self.assertEqual(prop["enum_values_omitted"], 337)
                self.assertNotIn("values", prop)
                self.assertNotIn("enum_definition", prop)
                self.assertLess(len(json.dumps(overview.structured_content)), 5000)
                detail = await client.call_tool("get_message_tracking_metadata", {
                    "entity_set": "MessageTrackSummaries", "field": "Cipher"})
                prop = detail.structured_content["properties"][0]
                self.assertEqual(len(prop["values"]), 337)
                self.assertEqual(len(prop["enum_definition"]["members"]), 337)
                self.assertEqual(detail.structured_content["selected_field"], "Cipher")
                missing = await client.call_tool("get_message_tracking_metadata", {
                    "entity_set": "MessageTrackSummaries", "field": "Missing"})
                self.assertEqual(missing.structured_content["status"], "error")
                no_entity = await client.call_tool("get_message_tracking_metadata", {"field": "Cipher"})
                self.assertEqual(no_entity.structured_content["status"], "error")

    async def test_nested_fields_are_validated_against_target_type(self):
        index = self.query_metadata()
        self.server.validate_query_options("Id,MessageTrackSummary/Sent", "Summary/Timestamp desc", None)
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=index)):
            valid = await self.server.field_problems(
                self.server.TRACKING, "Recalls", "MessageTrackSummary/Id", "Summary/Timestamp desc", None)
            self.assertIsNone(valid)
            invalid = await self.server.field_problems(
                self.server.TRACKING, "Recalls", "MessageTrackSummary/Invented,Messages/Sent", None, None)
            self.assertEqual(invalid["unknown_fields"], ["MessageTrackSummary/Invented", "Messages/Sent"])
        with self.assertRaises(ValueError):
            self.server.validate_query_options("Id;$filter=Id", None, None)

    async def test_nested_query_reaches_api_unchanged(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        with patch.object(self.server, "metadata_index", AsyncMock(return_value=self.query_metadata())):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("query_message_tracking", {
                    "entity_set": "Recalls", "select": "MessageTrackSummary/Id",
                    "order_by": "Summary/Timestamp desc"})
                self.assertEqual(result.structured_content["value"], [])
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0].url.params["$orderby"], "Summary/Timestamp desc")

    async def test_recalled_messages_uses_one_summary_query_and_marks_next_page(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"value": [{"Id": n, "WasRecalled": True} for n in (3, 2, 1)]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_recalled_messages", {"hours_back": 720, "top": 2, "skip": 4})
        data = result.structured_content
        self.assertEqual([row["Id"] for row in data["value"]], [3, 2])
        self.assertTrue(data["has_more"])
        self.assertEqual(data["next_skip"], 6)
        self.assertEqual(data["period_basis"], "message_sent")
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertTrue(request.url.path.endswith("/MessageTrackSummaries"))
        self.assertEqual(request.url.params["$top"], "3")
        self.assertEqual(request.url.params["$skip"], "4")
        self.assertIn("WasRecalled eq true and Sent ge", request.url.params["$filter"])
        self.assertIn(" and Sent lt ", request.url.params["$filter"])
        self.assertEqual(request.url.params["$orderby"], "Sent desc,Id desc")
        self.assertNotIn("MessageTrackSummary", request.url.params.get("$expand", ""))

    async def test_recalled_messages_empty_result_is_not_an_error(self):
        await self.transport(lambda request: httpx.Response(200, json={"value": []}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_recalled_messages", {})
        self.assertEqual(result.structured_content["row_count"], 0)
        self.assertFalse(result.structured_content["has_more"])
        self.assertIsNone(result.structured_content["next_skip"])

    async def test_recall_rows_with_same_subject_are_not_merged(self):
        rows = [{"Id": 1, "ParentId": None, "Subject": "Same"},
                {"Id": 2, "ParentId": None, "Subject": "Same"},
                {"Id": 3, "ParentId": 1, "Subject": "Same"},
                {"Id": 4, "ParentId": 99, "Subject": "Same"}]
        await self.transport(lambda request: httpx.Response(200, json={"value": rows}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_recalled_messages", {})
        data = result.structured_content
        self.assertEqual(data["row_count"], 4)
        self.assertIsNone(data["recall_event_count"])
        self.assertEqual(data["parent_relationships"], [
            {"message_id": 3, "parent_id": 1, "parent_in_page": True, "parent_tracking_url": None},
            {"message_id": 4, "parent_id": 99, "parent_in_page": False, "parent_tracking_url": None}])
        self.assertTrue(all(row["message_tracking_url"] is None for row in data["value"]))

    async def test_recall_parent_relationships_only_include_returned_page(self):
        rows = [{"Id": 3, "ParentId": 1}, {"Id": 1, "ParentId": None}]
        await self.transport(lambda request: httpx.Response(200, json={"value": rows}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_recalled_messages", {"top": 1})
        self.assertFalse(result.structured_content["parent_relationships"][0]["parent_in_page"])
        self.assertTrue(result.structured_content["has_more"])

    def test_tracking_template_validation(self):
        valid = replace(self.server.SETTINGS,
                        tracking_url_template="https://portal.example/monitoring/message/{id}")
        valid.validate()
        for template in ("http://portal.example/{id}", "https://user:pass@portal.example/{id}",
                         "https://portal.example/{id}?key=secret", "https://portal.example/{id}#filter",
                         "https://portal.example/{id}/{id}", "https://{id}.example/message",
                         "https://portal.example/{other}", "https://portal.example/line\n/{id}"):
            with self.subTest(template=template), self.assertRaises(RuntimeError):
                replace(valid, tracking_url_template=template).validate()
        replace(valid, tracking_url_template="").validate()

    async def test_configured_links_in_search_details_and_recall_without_extra_calls(self):
        requests = []
        template = "https://portal.example/_global/monitoring/message-tracking/{id}"

        def handler(request):
            requests.append(request)
            row = {"Id": 7, "ParentId": 3}
            if request.url.path.endswith("(7)"):
                return httpx.Response(200, json=row)
            return httpx.Response(200, json={"value": [row]})

        await self.transport(handler)
        with patch.object(self.server, "SETTINGS", replace(self.server.SETTINGS, tracking_url_template=template)):
            async with Client(self.server.mcp) as client:
                search = await client.call_tool("search_messages", {"query": {}})
                details = await client.call_tool("get_message_details", {"message_id": 7})
                recall = await client.call_tool("get_recalled_messages", {})
                caps = await client.call_tool("server_capabilities", {})
        url = template.replace("{id}", "7")
        self.assertEqual(search.structured_content["value"][0]["message_tracking_url"], url)
        self.assertEqual(details.structured_content["message_tracking_url"], url)
        self.assertEqual(recall.structured_content["value"][0]["message_tracking_url"], url)
        self.assertEqual(recall.structured_content["parent_relationships"][0]["parent_tracking_url"],
                         template.replace("{id}", "3"))
        self.assertTrue(caps.structured_content["tracking_links"]["configured"])
        self.assertEqual(len(requests), 3)
        self.assertNotIn("portal.example", self.path.read_text())

    def test_tracking_links_require_positive_integer_ids(self):
        with patch.object(self.server, "SETTINGS", replace(
                self.server.SETTINGS, tracking_url_template="https://portal.example/{id}")):
            for value in (None, True, -1, 0, "7", "7?key=secret"):
                self.assertIsNone(self.server.message_tracking_url(value))
            self.assertEqual(self.server.message_tracking_url(7), "https://portal.example/7")

    async def test_recall_invalid_list_item_is_explicit_error(self):
        await self.transport(lambda request: httpx.Response(200, json={"value": [None]}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_recalled_messages", {})
        self.assertEqual(result.structured_content["status"], "error")

    async def test_recalled_messages_invalid_response_remains_error(self):
        await self.transport(lambda request: httpx.Response(200, json={"unexpected": []}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_recalled_messages", {})
        self.assertEqual(result.structured_content["status"], "error")
        self.assertEqual(result.structured_content["error_type"], "nsp_http_error")

    async def test_url_period_preserves_risky_filter_and_labels_all_time_totals(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"value": [], "@odata.count": 0})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_url_threat_overview", {"hours_back": 2880})
        data = result.structured_content
        request = next(r for r in requests if "$select" in r.url.params)
        self.assertIn("(IsMalicious eq true or Risk gt 0 or BlockedVisits gt 0) and LastSeenOn ge",
                      request.url.params["$filter"])
        self.assertEqual(data["period_basis"], "url_last_seen")
        self.assertIn("all-time", data["limitations"][0])
        self.assertIn("not a complete list", data["limitations"][1])
        self.assertIsNone(data["unique_urls_total"])
        self.assertFalse(data["global_total_requested"])
        self.assertEqual(len(requests), 2)

    async def test_url_overview_explicit_global_total_and_error(self):
        requests = []

        def handler(request):
            requests.append(request)
            if request.url.params.get("$top") == "0":
                return httpx.Response(200, json={"value": [], "@odata.count": 123})
            return httpx.Response(200, json={"value": [], "@odata.count": 0})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_url_threat_overview", {"include_global_total": True})
        self.assertTrue(result.structured_content["global_total_requested"])
        self.assertEqual(result.structured_content["unique_urls_total"], 123)
        self.assertEqual(len(requests), 3)

        await self.transport(lambda request: httpx.Response(
            403 if request.url.params.get("$top") == "0" else 200,
            json={"value": [], "@odata.count": 0}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_url_threat_overview", {"include_global_total": True})
        self.assertIsNone(result.structured_content["unique_urls_total"])
        self.assertIn("total", result.structured_content["errors"])

    async def test_url_expand_timeout_is_not_retried_and_has_targeted_hint(self):
        requests = []

        def handler(request):
            requests.append(request)
            raise httpx.ReadTimeout("timeout", request=request)

        await self.transport(handler)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                for entity in ("Urls", "UniqueUrls"):
                    result = await client.call_tool("query_message_tracking", {
                        "entity_set": entity, "expand": "Visits"})
                    data = result.structured_content
                    self.assertEqual(data["status"], "error")
                    self.assertEqual(data["error_code"], "transport_error")
                    self.assertIn("UrlVisits", data["hint"])
                    self.assertIn("not evidence", data["hint"])
        self.assertEqual(len(requests), 2)

    async def test_message_operations_aggregation_timeout_is_not_retried(self):
        requests = []
        def handler(request):
            requests.append(request)
            raise httpx.ReadTimeout("timeout", request=request)

        await self.transport(handler)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                for paged in (False, True):
                    arguments = {
                        "entity_set": "MessageOperations",
                        "apply": "groupby((Id),aggregate($count as n))",
                    }
                    if paged:
                        arguments.update(apply_page=True, order_by="Id")
                    data = (await client.call_tool("query_message_tracking", arguments)).structured_content
                    self.assertEqual(data["error_code"], "transport_error")
                    self.assertIn("get_sandbox_analyses", data["hint"])
        self.assertEqual(len(requests), 2)

    async def test_recall_aggregation_http_500_is_not_retried(self):
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(500, json={"error": "Unsupported aggregation"})
        await self.transport(handler)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("query_message_tracking", {
                    "entity_set": "Recalls",
                    "apply": "groupby((Id),aggregate($count as n))",
                })).structured_content
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["http_status"], 500)
        self.assertEqual(len(requests), 1)

    async def test_recall_count_500_fails_once_with_safe_alternative(self):
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(500, json={"error": "Unsupported count"})
        await self.transport(handler)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("query_message_tracking", {
                    "entity_set": "Recalls", "count_only": True,
                })).structured_content
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["http_status"], 500)
        self.assertIn("not zero", data["hint"])
        self.assertIn("get_message_statistics", data["hint"])
        self.assertEqual(len(requests), 1)

    async def test_recall_unknown_fields_explain_summary_and_tracking_counts(self):
        problems = {"unknown_fields": ["Sent"], "valid_properties": ["Id", "Summary"],
                    "navigation_properties": ["MessageTrackSummary"]}
        with patch.object(self.server, "field_problems", AsyncMock(return_value=problems)):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("query_message_tracking", {
                    "entity_set": "Recalls", "select": "Sent",
                })).structured_content
        self.assertEqual(data["status"], "invalid_query")
        self.assertIn("complex property", data["hint"])
        self.assertIn("not recall-event", data["hint"])

    async def test_recall_count_retries_rate_limit_but_never_returns_capped_scan(self):
        requests = []
        def handler(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(429, json={"error": "Rate limited"})
            return httpx.Response(200, json={"@odata.count": 42, "value": []})
        await self.transport(handler)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)), \
             patch.object(self.server.asyncio, "sleep", AsyncMock()):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("query_message_tracking", {
                    "entity_set": "Recalls", "count_only": True,
                })
        self.assertEqual(result.structured_content["count"], 42)
        self.assertEqual(len(requests), 2)

        requests.clear()
        def no_count(request):
            requests.append(request)
            return httpx.Response(200, json={"value": []})
        await self.transport(no_count)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("query_message_tracking", {
                    "entity_set": "Recalls", "count_only": True,
                })).structured_content
        self.assertEqual(data["status"], "error")
        self.assertEqual(len(requests), 2)

    async def test_url_visits_aggregation_timeout_defaults_to_no_retry_with_opt_in(self):
        requests = []
        def timeout(request):
            requests.append(request)
            raise httpx.ReadTimeout("timeout", request=request)
        await self.transport(timeout)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                for paged in (False, True):
                    arguments = {
                        "entity_set": "UrlVisits",
                        "apply": "groupby((IsMalicious),aggregate($count as n))",
                    }
                    if paged:
                        arguments.update(apply_page=True, order_by="IsMalicious")
                    data = (await client.call_tool("query_message_tracking", arguments)).structured_content
                    self.assertEqual(data["status"], "error")
                    self.assertIn("VisitedOn", data["hint"])
        self.assertEqual(len(requests), 2)

        def retry_once(request):
            requests.append(request)
            if len(requests) == 1:
                raise httpx.ReadTimeout("timeout", request=request)
            return httpx.Response(200, json={"value": [{"IsMalicious": True, "n": 7}]})
        for paged in (False, True):
            requests.clear()
            await self.transport(retry_once)
            with patch.object(self.server, "field_problems", AsyncMock(return_value=None)), \
                 patch.object(self.server.asyncio, "sleep", AsyncMock()):
                async with Client(self.server.mcp) as client:
                    arguments = {
                        "entity_set": "UrlVisits", "retry_url_visits_timeout": True,
                        "apply": "groupby((IsMalicious),aggregate($count as n))",
                    }
                    if paged:
                        arguments.update(apply_page=True, order_by="IsMalicious")
                    result = await client.call_tool("query_message_tracking", arguments)
            self.assertEqual(result.structured_content["value"][0]["n"], 7)
            self.assertEqual(len(requests), 2)

    async def test_adjacent_reporting_windows_use_exclusive_end(self):
        grouped_top = AsyncMock(return_value=([], False))
        with patch.object(self.server, "grouped_top", grouped_top):
            async with Client(self.server.mcp) as client:
                current = (await client.call_tool("get_message_statistics", {
                    "group_by": ["Status"], "hours_back": 336,
                    "end_utc": "2026-12-14T12:00:00+01:00",
                })).structured_content
                previous = (await client.call_tool("get_message_statistics", {
                    "group_by": ["Status"], "hours_back": 336,
                    "end_utc": current["period_start_utc"],
                })).structured_content
                invalid = (await client.call_tool("get_message_statistics", {
                    "group_by": ["Status"], "end_utc": "2026-12-14T12:00:00",
                })).structured_content
        self.assertEqual(current["period_start_utc"], "2026-11-30T11:00:00.000Z")
        self.assertEqual(current["period_end_utc"], "2026-12-14T11:00:00.000Z")
        self.assertEqual(previous["period_end_utc"], current["period_start_utc"])
        self.assertEqual(previous["period_start_utc"], "2026-11-16T11:00:00.000Z")
        self.assertIn("Sent lt 2026-12-14T11:00:00.000Z", grouped_top.call_args_list[0].args[2])
        self.assertEqual(invalid["status"], "error")

    async def test_mime_status_breakdown_counts_attachments_per_parent_status(self):
        group = AsyncMock(return_value=[
            {"MimeType": "application/pdf", "MessageTrackSummary": {"Status": "Success"},
             "n": 2, "message_count": 1, "total_size_bytes": 100},
            {"MimeType": "application/pdf", "MessageTrackSummary": {"Status": "PermanentlyBlocked"},
             "n": 1, "message_count": 1, "total_size_bytes": 50},
        ])
        with patch.object(self.server, "grouped", group), \
             patch.object(self.server.CLIENT, "count", AsyncMock(return_value=2)), \
             patch.object(self.server.CLIENT, "apply", AsyncMock(return_value=[{"m": 2}])):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("get_mime_type_statistics", {
                    "hours_back": 336, "end_utc": "2026-12-14T11:00:00Z", "include_status": True,
                })).structured_content
        self.assertEqual(data["status"], "complete")
        self.assertEqual(data["results"][0]["attachment_count"], 3)
        self.assertEqual(data["results"][0]["message_count"], 2)
        self.assertEqual(data["results"][0]["total_size_bytes"], 150)
        self.assertEqual(group.await_count, 1)
        self.assertEqual(group.call_args.args[1], ["MimeType", "MessageTrackSummary/Status"])
        self.assertEqual(data["results"][0]["message_status_counts"], [
            {"message_status": "Success", "attachment_count": 2},
            {"message_status": "PermanentlyBlocked", "attachment_count": 1},
        ])
        self.assertIn("not an individual attachment verdict", data["status_basis"])

    async def test_mime_status_unavailable_uses_totals_and_is_incomplete(self):
        async def group(path, fields, *args):
            if len(fields) > 1:
                raise self.server.NspError("Status grouping unavailable")
            return [{"MimeType": "application/pdf", "n": 2}]
        with patch.object(self.server, "grouped", side_effect=group), \
             patch.object(self.server.CLIENT, "count", AsyncMock(return_value=2)), \
             patch.object(self.server.CLIENT, "apply", AsyncMock(return_value=[{"m": 2}])):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("get_mime_type_statistics", {
                    "include_status": True,
                })).structured_content
        self.assertEqual(data["status"], "incomplete")
        self.assertEqual(data["results"][0]["attachment_count"], 2)
        self.assertNotIn("message_status_counts", data["results"][0])
        self.assertIn("mime_message_status", [item["check"] for item in data["limitations"]])

    async def test_mime_status_group_missing_metric_stays_unknown(self):
        group = AsyncMock(return_value=[
            {"MimeType": "application/pdf", "MessageTrackSummary": {"Status": "Success"},
             "n": 2, "message_count": 1, "total_size_bytes": 100},
            {"MimeType": "application/pdf", "MessageTrackSummary": {"Status": "PermanentlyBlocked"},
             "n": 1},
        ])
        with patch.object(self.server, "grouped", group), \
             patch.object(self.server.CLIENT, "count", AsyncMock(return_value=2)), \
             patch.object(self.server.CLIENT, "apply", AsyncMock(return_value=[{"m": 2}])):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("get_mime_type_statistics", {"include_status": True})).structured_content
        self.assertEqual(data["results"][0]["attachment_count"], 3)
        self.assertIsNone(data["results"][0]["message_count"])
        self.assertIsNone(data["results"][0]["total_size_bytes"])

    async def test_mime_status_group_invalid_count_is_error(self):
        group = AsyncMock(return_value=[
            {"MimeType": "application/pdf", "MessageTrackSummary": {"Status": "Success"}, "n": None},
        ])
        with patch.object(self.server, "grouped", group), \
             patch.object(self.server.CLIENT, "count", AsyncMock(return_value=2)), \
             patch.object(self.server.CLIENT, "apply", AsyncMock(return_value=[{"m": 2}])):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("get_mime_type_statistics", {"include_status": True})).structured_content
        self.assertEqual(data["status"], "error")

    async def test_mime_missing_distinct_total_is_incomplete_not_zero(self):
        group = AsyncMock(return_value=[
            {"MimeType": "application/pdf", "MessageTrackSummary": {"Status": "Success"}, "n": 2},
        ])
        for invalid in ([], [{"m": -1}], [{"m": True}], [{"m": "2"}]):
            with self.subTest(invalid=invalid), \
                 patch.object(self.server, "grouped", group), \
                 patch.object(self.server.CLIENT, "count", AsyncMock(return_value=2)), \
                 patch.object(self.server.CLIENT, "apply", AsyncMock(return_value=invalid)):
                async with Client(self.server.mcp) as client:
                    data = (await client.call_tool("get_mime_type_statistics", {
                        "include_status": True,
                    })).structured_content
            self.assertEqual(data["status"], "incomplete")
            self.assertIsNone(data["messages_with_attachments"])
            self.assertIn("messages_with_attachments", [item["check"] for item in data["limitations"]])

    async def test_aggregation_next_link_is_not_silently_discarded(self):
        await self.transport(lambda request: httpx.Response(200, json={
            "value": [{"MimeType": "application/pdf", "n": 2}],
            "@odata.nextLink": "https://private-host.example/next",
        }))
        with self.assertRaisesRegex(self.server.NspError, "server-driven paging"):
            await self.server.CLIENT.apply(f"{self.server.TRACKING}/Attachments", "groupby((MimeType))")

    async def test_statistics_uses_ranked_top_groups_and_independent_total(self):
        requests = []

        def handler(request):
            requests.append(request)
            if "$count" in request.url.params:
                return httpx.Response(200, json={"@odata.count": 10})
            self.assertEqual(request.url.params["$orderby"], "n desc,Sender")
            self.assertEqual(request.url.params["$top"], "3")
            return httpx.Response(200, json={"value": [
                {"Sender": "largest", "n": 3},
                {"Sender": "second", "n": 2},
                {"Sender": "third", "n": 1},
            ]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            data = (await client.call_tool("get_message_statistics", {
                "group_by": ["Sender"], "top": 2})).structured_content
        self.assertEqual(len(requests), 2)
        self.assertEqual(data["total_messages"], 10)
        self.assertIsNone(data["group_count"])
        self.assertEqual(data["group_count_lower_bound"], 3)
        self.assertTrue(data["truncated"])
        self.assertEqual([item["count"] for item in data["groups"]], [3, 2])
        self.assertEqual([item["percentage"] for item in data["groups"]], [30.0, 20.0])

    async def test_statistics_does_not_count_when_all_groups_fit(self):
        calls = []

        def handler(request):
            calls.append(request)
            return httpx.Response(200, json={"value": [{"Status": "Success", "n": 4}]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            data = (await client.call_tool("get_message_statistics", {"group_by": ["Status"]})).structured_content
        self.assertEqual(len(calls), 1)
        self.assertEqual(data["total_messages"], 4)
        self.assertEqual(data["group_count"], 1)
        self.assertFalse(data["truncated"])

    async def test_statistics_rejects_invalid_ranked_group_rows(self):
        for row in ({"Status": "Success", "n": True}, {"n": 1}):
            with self.subTest(row=row):
                await self.transport(lambda request: httpx.Response(200, json={"value": [row]}))
                async with Client(self.server.mcp) as client:
                    data = (await client.call_tool("get_message_statistics", {
                        "group_by": ["Status"]})).structured_content
                self.assertEqual(data["status"], "error")
                self.assertNotIn("total_messages", data)
                await self.server.CLIENT.close()

    async def test_statistics_uses_next_link_and_500_group_boundary_for_truncation(self):
        for top, rows, has_next, expected_lower_bound in (
            (2, [{"Status": str(i), "n": 1} for i in range(2)], True, 3),
            (500, [{"Status": str(i), "n": 1} for i in range(500)], False, 500),
        ):
            with self.subTest(top=top):
                requests = []

                def handler(request):
                    requests.append(request)
                    if "$count" in request.url.params:
                        return httpx.Response(200, json={
                            "@odata.count": sum(row["n"] for row in rows) + int(has_next)})
                    body = {"value": rows}
                    if has_next:
                        body["@odata.nextLink"] = "https://private-host.example/next"
                    return httpx.Response(200, json=body)

                await self.transport(handler)
                async with Client(self.server.mcp) as client:
                    data = (await client.call_tool("get_message_statistics", {
                        "group_by": ["Status"], "top": top})).structured_content
                self.assertEqual(data["group_count"], None)
                self.assertEqual(data["group_count_lower_bound"], expected_lower_bound)
                self.assertTrue(data["truncated"])
                self.assertEqual(len(requests), 2)

    async def test_statistics_does_not_return_top_groups_when_independent_count_fails(self):
        requests = []

        def handler(request):
            requests.append(request)
            if "$count" in request.url.params:
                return httpx.Response(500, json={"error": "count failed"})
            return httpx.Response(200, json={"value": [
                {"Sender": "first", "n": 5}, {"Sender": "second", "n": 4},
                {"Sender": "third", "n": 3},
            ]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            data = (await client.call_tool("get_message_statistics", {
                "group_by": ["Sender"], "top": 2})).structured_content
        self.assertEqual(data["status"], "error")
        self.assertNotIn("groups", data)
        self.assertEqual(len(requests), 2)

    async def test_statistics_rejects_top_groups_larger_than_independent_count(self):
        def handler(request):
            if "$count" in request.url.params:
                return httpx.Response(200, json={"@odata.count": 5})
            return httpx.Response(200, json={"value": [
                {"Sender": "first", "n": 4}, {"Sender": "second", "n": 3},
                {"Sender": "third", "n": 2},
            ]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            data = (await client.call_tool("get_message_statistics", {
                "group_by": ["Sender"], "top": 2})).structured_content
        self.assertEqual(data["error_code"], "aggregation_count_mismatch")
        self.assertNotIn("groups", data)

    async def test_ordered_aggregation_rejects_group_limit(self):
        await self.transport(lambda request: httpx.Response(200, json={
            "value": [{"Sender": str(i), "n": 1} for i in range(10001)]}))
        with self.assertRaisesRegex(self.server.NspError, "10000 groups"):
            await self.server.CLIENT.apply(
                self.server.SUMMARIES, "groupby((Sender))", ordered_fields=["Sender"])

    async def test_ordered_aggregation_rejects_bad_continuations_and_duplicate_groups(self):
        expression = "groupby((Sender),aggregate($count as n))"
        path = self.server.SUMMARIES

        for scenario in ("host", "path", "query", "skip", "duplicate", "empty", "bad_count"):
            with self.subTest(scenario=scenario):
                def handler(request):
                    if "$skip" in request.url.params:
                        page = [] if scenario == "empty" else [
                            {"Sender": "a", "n": 1} if scenario == "duplicate"
                            else {"Sender": "b", "n": True}]
                        link = str(request.url.copy_merge_params({"$skip": "2"}))
                        return httpx.Response(200, json={"value": page, "@odata.nextLink": link})
                    url = request.url.copy_merge_params({"$skip": "1"})
                    if scenario == "host":
                        url = url.copy_with(host="other.example")
                    elif scenario == "path":
                        url = url.copy_with(path="/other")
                    elif scenario == "query":
                        url = url.copy_merge_params({"$orderby": "Status"})
                    elif scenario == "skip":
                        url = url.copy_merge_params({"$skip": "2"})
                    return httpx.Response(200, json={"value": [{"Sender": "a", "n": 1}],
                                                     "@odata.nextLink": str(url)})

                await self.transport(handler)
                with self.assertRaises(self.server.NspError):
                    await self.server.CLIENT.apply(path, expression, ordered_fields=["Sender"])
                await self.server.CLIENT.close()

    async def test_mime_scan_fallback_uses_qualified_exclusive_bounds(self):
        scan = AsyncMock(return_value=self.server.ScanResult(items=[]))
        with patch.object(self.server, "grouped", AsyncMock(side_effect=self.server.NspError("unsupported"))), \
             patch.object(self.server.CLIENT, "count", AsyncMock(return_value=0)), \
             patch.object(self.server.CLIENT, "apply", AsyncMock(return_value=[])), \
             patch.object(self.server.CLIENT, "scan", scan):
            async with Client(self.server.mcp) as client:
                data = (await client.call_tool("get_mime_type_statistics", {
                    "hours_back": 24, "end_utc": "2026-12-14T11:00:00Z", "include_status": True,
                })).structured_content
        self.assertEqual(data["status"], "incomplete")
        self.assertIn("mime_message_status", [item["check"] for item in data["limitations"]])
        self.assertEqual(scan.call_args.kwargs["base_filter"],
                         "MessageTrackSummary/Sent ge 2026-12-13T11:00:00.000Z and "
                         "MessageTrackSummary/Sent lt 2026-12-14T11:00:00.000Z")

    async def test_url_query_hints_and_414_guidance(self):
        await self.transport(lambda request: httpx.Response(200, json={"value": []}))
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                for entity in ("Urls", "UniqueUrls", "UrlVisits"):
                    result = await client.call_tool("query_message_tracking", {"entity_set": entity})
                    hints = " ".join(result.structured_content["interpretation_hints"])
                    self.assertIn("exact Urls.Id", hints)
                    self.assertIn("not proof", hints)
                    self.assertIn("message Sent", hints)
        await self.transport(lambda request: httpx.Response(414, json={"message": "Too complex"}))
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("query_message_tracking", {"entity_set": "MessageTrackSummaries"})
        self.assertEqual(result.structured_content["http_status"], 414)
        self.assertIn("smaller batches", result.structured_content["hint"])

    async def test_url_query_without_expand_retains_retry_behavior(self):
        requests = []

        def handler(request):
            requests.append(request)
            if len(requests) == 1:
                raise httpx.ReadTimeout("timeout", request=request)
            return httpx.Response(200, json={"value": [{"Id": 1}]})

        await self.transport(handler)
        with patch.object(self.server, "field_problems", AsyncMock(return_value=None)), \
                patch.object(self.server.asyncio, "sleep", AsyncMock()):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("query_message_tracking", {"entity_set": "Urls"})
        self.assertEqual(result.structured_content["value"], [{"Id": 1}])
        self.assertEqual(len(requests), 2)

    async def test_url_default_stays_all_time_and_optional_unrestricted_period_works(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"value": [], "@odata.count": 0})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_url_threat_overview", {})
            self.assertEqual(result.structured_content["period_basis"], "all_time")
            self.assertIsNone(result.structured_content["period_start_utc"])
            await client.call_tool("get_url_threat_overview", {"only_risky": False, "hours_back": 48})
        filters = [r.url.params["$filter"] for r in requests if "$select" in r.url.params]
        self.assertNotIn("LastSeenOn", filters[0])
        self.assertTrue(filters[1].startswith("LastSeenOn ge "))

    def records(self):
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    async def transport(self, handler):
        await self.server.CLIENT.close()
        self.server.CLIENT.http = httpx.AsyncClient(
            base_url="https://private-host.example", transport=httpx.MockTransport(handler))

    async def test_blocking_reason_percentages_are_event_shares_not_message_attribution(self):
        def handler(request):
            if request.url.path.endswith("/Filters"):
                return httpx.Response(200, json={"value": [
                    {"Name": "Filter A", "n": 3, "scl_sum": 6},
                    {"Name": "Filter B", "n": 1, "scl_sum": 2},
                ]})
            return httpx.Response(200, json={"value": [
                {"Name": "Reject", "Decision": "Reject", "n": 3},
                {"Name": "Quarantine", "Decision": "Quarantine", "n": 1},
                {"Name": "None", "Decision": "None", "n": 10},
            ]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            data = (await client.call_tool("get_blocking_reasons", {"top": 1})).structured_content

        self.assertEqual(data["scoring_filter_hit_total"], 4)
        self.assertEqual(len(data["scoring_filters"]), 1)
        self.assertEqual(data["scoring_filters"][0]["share_of_scoring_filter_hits_percent"], 75.0)
        self.assertEqual(data["non_pass_action_event_total"], 4)
        self.assertEqual(len(data["non_pass_actions"]), 1)
        self.assertEqual(data["non_pass_actions"][0]["share_of_non_pass_action_events_percent"], 75.0)
        self.assertTrue(any("not shares of unique blocked messages" in hint
                            for hint in data["interpretation_hints"]))
        self.assertTrue(any("causal attribution" in hint for hint in data["interpretation_hints"]))

    async def test_message_direction_search_count_and_recipient_fallback(self):
        requests = []

        def handler(request):
            requests.append(request)
            flt = request.url.params["$filter"]
            if "Addresses/any" in flt:
                return httpx.Response(400, json={"error": {"message": "Unsupported recipient filter"}})
            if "$count" in request.url.params:
                return httpx.Response(200, json={"@odata.count": 3})
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            for direction, value in (("incoming", "false"), ("outgoing", "true")):
                for tool in ("search_messages", "count_messages"):
                    start = len(requests)
                    result = await client.call_tool(tool, {"query": {
                        "direction": direction, "recipient": "recipient@example.test",
                        "status": "Success"}})
                    self.assertEqual(len(requests) - start, 2)
                    for request in requests[start:]:
                        flt = request.url.params["$filter"]
                        self.assertIn(f"WasReceivedFromRelayServer eq {value}", flt)
                        self.assertIn("Status eq 'Success'", flt)
                    self.assertIn("FirstRecipient eq", requests[-1].url.params["$filter"])
                    if tool == "count_messages":
                        self.assertEqual(result.structured_content["count"], 3)
            await client.call_tool("search_messages", {"query": {}})
            self.assertNotIn("WasReceivedFromRelayServer", requests[-1].url.params["$filter"])
            with self.assertRaises(ToolError):
                await client.call_tool("search_messages", {"query": {"direction": "invalid"}})

    async def test_message_statistics_direction_filter_and_default(self):
        requests = []

        def handler(request):
            requests.append(request)
            if "groupby((WasReceivedFromRelayServer,TlsProtocol)" in request.url.params.get("$apply", ""):
                self.assertEqual(request.url.params["$orderby"], "n desc,WasReceivedFromRelayServer,TlsProtocol")
                return httpx.Response(200, json={"value": [
                    {"WasReceivedFromRelayServer": False, "TlsProtocol": "Tls12", "n": 3}]})
            return httpx.Response(200, json={"value": [{"Status": "Success", "n": 3}]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            for direction, value in (("incoming", "false"), ("outgoing", "true")):
                result = await client.call_tool("get_message_statistics", {
                    "group_by": ["Status"], "direction": direction, "status": "Success"})
                expression = requests[-1].url.params["$apply"]
                self.assertIn(f"WasReceivedFromRelayServer eq {value}", expression)
                self.assertIn("Status eq 'Success'", expression)
                self.assertEqual(result.structured_content["filters"]["direction"], direction)
                self.assertIn(self.server.MESSAGE_DIRECTION_HINT, result.structured_content["interpretation_hints"])
            result = await client.call_tool("get_message_statistics", {"group_by": ["Status"]})
            self.assertNotIn("WasReceivedFromRelayServer", requests[-1].url.params["$apply"])
            self.assertNotIn("direction", result.structured_content["filters"])
            result = await client.call_tool("get_message_statistics", {
                "group_by": ["WasReceivedFromRelayServer", "TlsProtocol"]})
            hints = result.structured_content["interpretation_hints"]
            self.assertIn(self.server.MESSAGE_DIRECTION_HINT, hints)
            self.assertTrue(any("outgoing delivery hop" in hint for hint in hints))
            with self.assertRaises(ToolError):
                await client.call_tool("get_message_statistics", {
                    "group_by": ["Status"], "direction": "invalid"})

    async def test_tracking_metadata_preserves_description_and_corrects_direction(self):
        def describe(name):
            return {
                "name": name,
                "type": "MessageTrackSummary" if name != "OtherType" else "OtherType",
                "properties": [
                    {"name": "WasReceivedFromRelayServer", "type": "Boolean",
                     "description": "Original metadata description"},
                    {"name": "Status", "type": "String"},
                ],
                "navigation_properties": [],
            }

        with patch.object(self.server, "metadata_index", AsyncMock(return_value=SimpleNamespace(describe=describe))):
            async with Client(self.server.mcp) as client:
                for field in (None, "WasReceivedFromRelayServer"):
                    params = {"entity_set": "MessageTrackSummaries"}
                    if field:
                        params["field"] = field
                    result = (await client.call_tool("get_message_tracking_metadata", params)).structured_content
                    prop = next(p for p in result["properties"] if p["name"] == "WasReceivedFromRelayServer")
                    self.assertEqual(prop["description"], "Original metadata description")
                    self.assertEqual(prop["interpretation_hint"], self.server.MESSAGE_DIRECTION_HINT)
                result = (await client.call_tool("get_message_tracking_metadata", {
                    "entity_set": "MessageTrackSummary", "field": "WasReceivedFromRelayServer"})).structured_content
                self.assertEqual(result["properties"][0]["interpretation_hint"], self.server.MESSAGE_DIRECTION_HINT)
                result = (await client.call_tool("get_message_tracking_metadata", {
                    "entity_set": "MessageTrackSummaries", "field": "Status"})).structured_content
                self.assertNotIn("interpretation_hint", result["properties"][0])
                result = (await client.call_tool("get_message_tracking_metadata", {
                    "entity_set": "OtherType", "field": "WasReceivedFromRelayServer"})).structured_content
                self.assertNotIn("interpretation_hint", result["properties"][0])

    async def test_success_concurrency_and_privacy(self):
        async def handler(request):
            await asyncio.sleep(0.01)
            return httpx.Response(200, json={"value": [
                {"Subject": "PRIVATE_SUBJECT", "Sender": "person@private.example"}]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            await asyncio.gather(*[
                client.call_tool("search_messages", {"query": {
                    "subject_contains": "PRIVATE_FILTER", "sender": "person@private.example"}})
                for _ in range(3)])
            await client.call_tool("server_capabilities", {})
        events = self.records()[self.start:]
        ends = [e for e in events if e["event"] == "tool_end"]
        self.assertEqual(len(ends), 4)
        self.assertEqual(len({e["call_id"] for e in ends}), 4)
        for end in ends:
            requests = [e for e in events if e["event"] == "api_request"
                        and e["call_id"] == end["call_id"]]
            self.assertEqual(end["api_calls"], len(requests))
            self.assertEqual(end["outcome"], "ok")
            self.assertGreaterEqual(end["duration_ms"], 0)
        text = self.path.read_text()
        for private in ("PRIVATE_TOKEN", "PRIVATE_SUBJECT", "PRIVATE_FILTER",
                        "person@private.example", "private-host.example"):
            self.assertNotIn(private, text)
        api = next(e for e in events if e["event"] == "api_request")
        self.assertEqual(api["resource"], "tracking/MessageTrackSummaries")
        self.assertEqual(api["rows"], 1)
        self.assertIn("$filter", api["query_options"])

    async def test_retry_and_permission_cache(self):
        attempts = 0

        def handler(request):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(403, json={"error": {"message": "PRIVATE_ERROR person@private.example"}})

        await self.transport(handler)
        with patch.object(self.server, "declared_read_permission", AsyncMock(return_value=None)):
            async with Client(self.server.mcp) as client:
                await client.call_tool("search_messages", {"query": {}})
                await client.call_tool("search_messages", {"query": {}})
        events = self.records()[self.start:]
        ends = [e for e in events if e["event"] == "tool_end"]
        self.assertEqual(ends[0]["http_statuses"], {"429": 1, "403": 1})
        self.assertEqual(ends[0]["retries"], 1)
        self.assertEqual(ends[0]["api_calls"], 2)
        self.assertEqual(ends[1]["cache_hits"], 1)
        self.assertEqual(ends[1]["api_calls"], 0)
        self.assertTrue(all(e["outcome"] == "error" for e in ends))
        self.assertNotIn("PRIVATE_ERROR", self.path.read_text())

    async def test_http_500_retries_with_fixed_delays(self):
        attempts = 0

        def handler(request):
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                return httpx.Response(500, json={"error": {"message": "temporary"}})
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        with patch.object(self.server.asyncio, "sleep", AsyncMock()) as sleep:
            data = await self.server.CLIENT.request("GET", "/api/test")
        self.assertEqual(attempts, 3)
        self.assertEqual([call.args[0] for call in sleep.await_args_list], [2.0, 4.0])
        self.assertEqual(data, {"value": []})

    async def test_scan_follows_next_link_and_validates_descending_ids(self):
        calls = []

        def handler(request):
            calls.append(request)
            if "$skiptoken" in request.url.params:
                return httpx.Response(200, json={"value": [{"Id": 1}, {"Id": 0}]})
            return httpx.Response(200, json={
                "value": [{"Id": 3}, {"Id": 2}],
                "@odata.nextLink": "https://private-host.example/api/test?$skiptoken=next",
            })

        await self.transport(handler)
        result = await self.server.CLIENT.scan(
            "/api/test",
            base_filter="Sent ge 2026-01-01T00:00:00Z",
            select="Id",
            max_items=10,
        )
        self.assertIsNone(result.error)
        self.assertEqual([item["Id"] for item in result.items], [3, 2, 1, 0])
        self.assertGreaterEqual(len(calls), 2)

    async def test_scan_rejects_repeated_descending_page(self):
        def handler(request):
            return httpx.Response(200, json={
                "value": [{"Id": 3}, {"Id": 2}],
                "@odata.nextLink": "https://private-host.example/api/test?$skiptoken=same",
            })

        await self.transport(handler)
        result = await self.server.CLIENT.scan(
            "/api/test",
            base_filter="Sent ge 2026-01-01T00:00:00Z",
            select="Id",
            max_items=10,
        )
        self.assertIn("strictly descending", result.error)

    async def test_fallback_method_and_error_body_not_logged(self):
        def handler(request):
            if "$apply" in request.url.params:
                return httpx.Response(400, json={"error": {"message": "PRIVATE_ERROR"}})
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_traffic_statistics", {})
            self.assertFalse(result.is_error)
        events = self.records()[self.start:]
        end = next(e for e in events if e["event"] == "tool_end")
        self.assertIn("client_side", end["methods"])
        self.assertEqual(end["outcome"], "ok")
        self.assertIn("400", end["http_statuses"])
        self.assertNotIn("PRIVATE_ERROR", self.path.read_text())

    async def test_transport_error_and_context_reset(self):
        def handler(request):
            raise httpx.ConnectError("PRIVATE_ERROR PRIVATE_TOKEN", request=request)

        await self.transport(handler)
        # Disable retry delays for this case.
        with patch.object(self.server.CLIENT, "s", self.server.Settings(retries=0)):
            async with Client(self.server.mcp) as client:
                await client.call_tool("search_messages", {"query": {}})
        events = self.records()[self.start:]
        api = next(e for e in events if e["event"] == "api_request")
        self.assertIsNone(api["http_status"])
        self.assertEqual(api["outcome"], "transport_error")
        self.assertEqual(api["transport_error_type"], "ConnectError")
        self.assertIsNone(self.server.CALL_DIAGNOSTICS.get())
        self.assertNotIn("PRIVATE_ERROR", self.path.read_text())

    async def test_rule_analysis_simplifies_after_transport_failure(self):
        apply_calls = []

        def handler(request):
            expression = request.url.params.get("$apply")
            if expression:
                apply_calls.append(expression)
                if "Sent with min" in expression:
                    raise httpx.ReadError("PRIVATE_ERROR PRIVATE_TOKEN", request=request)
                return httpx.Response(200, json={"value": [
                    {"RuleName": "Inbound", "Status": "Success", "ProcessingGatewayRole": "gateway",
                     "n": 1924}]})
            if request.url.path.endswith("/Rules"):
                return httpx.Response(200, json={"value": [
                    {"Id": 1, "Name": "Inbound", "Index": 0}]})
            self.fail("Unexpected scan or evidence query")

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            args = {"include_managed_rules": False, "evidence_limit": 0}
            first = await client.call_tool("analyze_rule_usage", args)
            self.assertEqual(first.structured_content["method"], "apply_groupby")
            rule = first.structured_content["rules"][0]
            self.assertEqual(rule["exact_application_count"], 1924)
            self.assertIsNone(rule["first_applied"])
            self.assertEqual(len(apply_calls), 2)  # optional variant once, then simple variant
            await client.call_tool("analyze_rule_usage", args)
            self.assertEqual(len(apply_calls), 3)  # remembers successful simple variant
        events = self.records()[self.start:]
        self.assertTrue(any(e.get("transport_error_type") == "ReadError" for e in events))
        self.assertTrue(any(e["event"] == "aggregation_attempt" and e["variant"] == 2
                            and e["cached_preference"] for e in events))
        self.assertNotIn("PRIVATE_ERROR", self.path.read_text())

    async def test_aggregation_cache_expires_and_permission_errors_do_not_fallback(self):
        calls = []

        def handler(request):
            if request.url.path.endswith("/$metadata"):
                return httpx.Response(403)
            calls.append(request.url.params["$apply"])
            return httpx.Response(403, json={"error": {"message": "PRIVATE_ERROR"}})

        await self.transport(handler)
        variants = ["$count as n,Sent with min as first", "$count as n"]
        key = (self.server.SUMMARIES, ("RuleName",), tuple(variants))
        self.server.AGGREGATE_VARIANT_CACHE[key] = (time.time() - 1, 1)
        with self.assertRaises(self.server.NspError) as context:
            await self.server.grouped(self.server.SUMMARIES, ["RuleName"], aggregates=variants)
        self.assertEqual(context.exception.status_code, 403)
        self.assertEqual(len(calls), 1)
        self.assertIn("Sent with min", calls[0])

    async def test_unsupported_aggregate_simplifies_but_401_does_not(self):
        variants = ["$count as n,Sent with min as first", "$count as n"]
        responses = iter([501, 200])
        calls = []

        def handler(request):
            calls.append(request.url.params["$apply"])
            return httpx.Response(next(responses), json={"value": [{"n": 42}]})

        await self.transport(handler)
        rows = await self.server.grouped(
            self.server.SUMMARIES, ["RuleName"], aggregates=variants)
        self.assertEqual(rows, [{"n": 42}])
        self.assertEqual(len(calls), 2)
        self.server.AGGREGATE_VARIANT_CACHE.clear()
        responses = iter([401])
        with self.assertRaises(self.server.NspError) as context:
            await self.server.grouped(self.server.SUMMARIES, ["RuleName"], aggregates=variants)
        self.assertEqual(context.exception.status_code, 401)
        self.assertEqual(len(calls), 3)

    async def test_statistics_simplify_on_500_without_fabricating_sizes(self):
        calls = []

        def handler(request):
            expression = request.url.params["$apply"]
            calls.append(expression)
            if "Size with sum" in expression:
                return httpx.Response(500, json={"error": {"message": "PRIVATE_ERROR"}})
            return httpx.Response(200, json={"value": [{"Status": "Success", "n": 12}]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_message_statistics", {"group_by": ["Status"]})
        data = result.structured_content
        self.assertEqual(data["total_messages"], 12)
        self.assertEqual(data["groups"][0]["count"], 12)
        self.assertNotIn("total_size_bytes", data["groups"][0])
        self.assertEqual(len(calls), 2)

    async def test_failed_simple_aggregation_reports_500_not_zero(self):
        await self.transport(lambda request: httpx.Response(
            500, json={"error": {"message": "PRIVATE_ERROR"}}))
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_message_statistics", {"group_by": ["Status"]})
        self.assertEqual(result.structured_content["http_status"], 500)
        self.assertNotIn("total_messages", result.structured_content)
        self.assertEqual(self.records()[-1]["http_status"], 500)

    async def test_invalid_aggregation_response_is_not_empty_success(self):
        await self.transport(lambda request: httpx.Response(200, json={"unexpected": []}))
        with self.assertRaises(self.server.NspError):
            await self.server.CLIENT.apply(
                self.server.SUMMARIES, "aggregate($count as n)")

    async def test_all_aggregation_variants_failing_preserves_scan_fallback(self):
        def handler(request):
            if "$apply" in request.url.params:
                raise httpx.ReadError("PRIVATE_ERROR", request=request)
            if request.url.path.endswith("/Rules"):
                return httpx.Response(200, json={"value": [
                    {"Id": 1, "Name": "Inbound", "Index": 0}]})
            if "$count" in request.url.params:
                return httpx.Response(200, json={"value": [], "@odata.count": 1})
            return httpx.Response(200, json={"value": [
                {"Id": 1, "RuleName": "Inbound", "Sent": "2026-11-01T10:00:00Z",
                 "Status": "Success", "ProcessingGatewayRole": "gateway"}]})

        await self.transport(handler)
        with patch.object(self.server.CLIENT, "s", self.server.Settings(retries=0)):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("analyze_rule_usage", {
                    "include_managed_rules": False, "evidence_limit": 0})
                self.assertEqual(result.structured_content["method"], "scan")
                self.assertEqual(result.structured_content["rules"][0]["application_count"], 1)

    async def test_rule_default_avoids_examples_and_marks_truncated_candidates(self):
        requests = []
        prefix = "x" * 50

        def handler(request):
            requests.append(request)
            if request.url.path.endswith("/Rules"):
                return httpx.Response(200, json={"value": [
                    {"Name": "Inbound", "Index": 0}, {"Name": prefix + "one", "Index": 1},
                    {"Name": prefix + "two", "Index": 2}]})
            return httpx.Response(200, json={"value": [
                {"RuleName": name, "n": 4, "first_applied": "2026-11-01T10:00:00Z",
                 "last_applied": "2026-11-05T10:00:00Z"} for name in ("Inbound", prefix)]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("analyze_rule_usage", {"include_managed_rules": False})
        data = result.structured_content
        self.assertEqual(len(requests), 2)
        self.assertIn("Sent le", next(r for r in requests if "$apply" in r.url.params).url.params["$apply"])
        self.assertEqual(data["rules"][0]["last_applied"], "2026-11-05T10:00:00Z")
        self.assertEqual(data["rules"][0]["evidence"], [])
        for rule in data["rules"][1:]:
            self.assertEqual(rule["assessment"], "usage_identity_unconfirmed")
            self.assertEqual(rule["candidate_tracking_names"], [prefix])
            self.assertEqual(rule["application_count"], 0)

    async def test_rule_last_application_without_aggregation_times(self):
        requests = []

        def handler(request):
            requests.append(request)
            if request.url.path.endswith("/Rules"):
                return httpx.Response(200, json={"value": [{"Name": "Inbound"}]})
            if "$apply" in request.url.params:
                return httpx.Response(200, json={"value": [{"RuleName": "Inbound", "n": 3}]})
            self.assertEqual(request.url.params["$top"], "1")
            self.assertEqual(request.url.params["$select"], "Id,Sent")
            return httpx.Response(200, json={"value": [{"Id": 1, "Sent": "2026-11-05T10:00:00Z"}]})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("analyze_rule_usage", {"include_managed_rules": False})
        self.assertEqual(len(requests), 3)
        self.assertEqual(result.structured_content["rules"][0]["last_applied"], "2026-11-05T10:00:00Z")
        self.assertEqual(result.structured_content["rules"][0]["evidence"], [])

    async def test_url_overview_timeout_is_incomplete_without_retries(self):
        requests = []

        def handler(request):
            requests.append(request)
            if request.url.path.endswith("/UniqueUrls"):
                raise httpx.ReadTimeout("timeout", request=request)
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("get_url_threat_overview")
        self.assertEqual(len(requests), 2)
        self.assertEqual(result.structured_content["status"], "incomplete")
        self.assertIn("urls", result.structured_content["errors"])

    async def test_access_refresh_bypasses_cached_denials(self):
        def handler(request):
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        self.server.CLIENT.forbidden[self.server.CONFIG + "/Rules"] = time.time() + 900
        self.server.ODATA_COLLECTION_GUARD["Rules"] = {"blocked_until": time.time() + 900}
        self.server.ACCESS_CACHE.update(expires=time.time() + 3600, result={"old": True})
        config = SimpleNamespace(entity_sets={"Rules": "Rule"}, singletons={})
        tracking = SimpleNamespace(entity_sets={"MessageTrackSummaries": "Summary"}, singletons={})

        async def index(service):
            return config if service == self.server.CONFIG else tracking

        with patch.object(self.server, "metadata_index", side_effect=index):
            async with Client(self.server.mcp) as client:
                old = await client.call_tool("get_api_access_overview", {})
                self.assertEqual(old.structured_content, {"old": True})
                result = await client.call_tool("get_api_access_overview", {"refresh": True})
                self.assertEqual(result.structured_content["configuration"]["readable"], ["Rules"])
                listed = await client.call_tool("list_configuration_entities", {"entity_set": "Rules"})
                self.assertIn("value", listed.structured_content)
        self.assertFalse(self.server.ODATA_COLLECTION_GUARD)
        self.assertFalse(self.server.CLIENT.forbidden)

    async def test_health_diagnostics_explain_critical_without_private_evidence(self):
        def handler(request):
            path = request.url.path
            if path.endswith("/TenantInformation"):
                return httpx.Response(200, json={"Name": "PRIVATE_TENANT", "IsEnabled": True})
            if path.endswith("/License"):
                return httpx.Response(200, json={
                    "LicenseServiceStatus": "Success", "Licence": "PRIVATE_LICENCE"})
            if path.endswith("/LicenseUsage"):
                return httpx.Response(200, json={})
            if path.endswith("/Issues"):
                return httpx.Response(200, json={"value": [
                    {"Severity": "Error", "Message": "PRIVATE_ERROR person@private.example"}]})
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("run_nospamproxy_health_check", {})
            self.assertEqual(result.structured_content["overall_status"], "critical")
        events = self.records()[self.start:]
        self.assertTrue(any(e["event"] == "health_finding" and e["check"] == "system_issues"
                            and e["severity"] == "critical" for e in events))
        for secret in ("PRIVATE_ERROR", "PRIVATE_TENANT", "PRIVATE_LICENCE", "person@private.example"):
            self.assertNotIn(secret, self.path.read_text())

    async def test_health_samples_use_targeted_details_without_expand(self):
        requests = []

        def handler(request):
            requests.append(request)
            path = request.url.path
            if path.endswith("/MessageTrackSummaries") and "$filter" in request.url.params:
                return httpx.Response(200, json={"value": [
                    {"Id": 42, "Status": "PermanentlyBlocked"}]})
            if path.endswith("/Filters") and "$filter" in request.url.params:
                return httpx.Response(200, json={"value": [{"Name": "Spam", "Scl": 5}]})
            if path.endswith("/Actions") and "$filter" in request.url.params:
                return httpx.Response(200, json={"value": [{"Name": "Rule", "Decision": "RejectPermanent"}]})
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("run_nospamproxy_health_check", {"blocking_samples": 1})
        samples = result.structured_content["blocking_samples"]
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]["message_id"], 42)
        sample_request = next(r for r in requests if r.url.path.endswith("/MessageTrackSummaries")
                              and "$filter" in r.url.params)
        self.assertNotIn("$expand", sample_request.url.params)
        self.assertTrue(any(r.url.path.endswith("/Filters") and "$filter" in r.url.params for r in requests))
        self.assertTrue(any(r.url.path.endswith("/Actions") and "$filter" in r.url.params for r in requests))

    async def test_health_skips_samples_when_disabled(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"value": []})

        await self.transport(handler)
        async with Client(self.server.mcp) as client:
            result = await client.call_tool("run_nospamproxy_health_check", {"blocking_samples": 0})
        self.assertEqual(result.structured_content["blocking_samples"], [])
        self.assertFalse(any(r.url.path.endswith("/MessageTrackSummaries")
                             and "$filter" in r.url.params for r in requests))

    async def test_health_marks_partial_sample_evidence_incomplete(self):
        for failing in ("filters", "delivery"):
            with self.subTest(failing=failing):
                def handler(request):
                    if request.url.path.endswith("/MessageTrackSummaries") and "$filter" in request.url.params:
                        return httpx.Response(200, json={"value": [{"Id": 42, "Status": "PermanentlyBlocked"}]})
                    if (failing == "filters" and request.url.path.endswith("/Filters")
                            and "$filter" in request.url.params):
                        return httpx.Response(500)
                    if failing == "delivery" and request.url.path.endswith("/LatestDeliveryAttempts()"):
                        return httpx.Response(500)
                    return httpx.Response(200, json={"value": []})

                await self.transport(handler)
                with patch.object(self.server.CLIENT, "s", replace(self.server.SETTINGS, retries=0)):
                    async with Client(self.server.mcp) as client:
                        result = await client.call_tool("run_nospamproxy_health_check", {"blocking_samples": 1})
                data = result.structured_content
                self.assertEqual(data["overall_status"], "incomplete")
                self.assertTrue(data["blocking_samples"][0]["partial_errors"])
                self.assertTrue(any(item["check"] == "blocking_samples" for item in data["limitations"]))

    async def test_disallowed_action_stays_blocked_and_has_safe_reason(self):
        request = AsyncMock()
        with patch.object(self.server.CLIENT, "request", request):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("request_configuration_action_approval", {
                    "action_name": "PRIVATE_ACTION"})
        self.assertEqual(result.structured_content["error_code"], "action_not_allowlisted")
        request.assert_not_called()
        events = self.records()[self.start:]
        self.assertEqual(events[-1]["error_code"], "action_not_allowlisted")
        self.assertNotIn("PRIVATE_ACTION", self.path.read_text())

    async def test_authentication_refresh_is_counted_and_private(self):
        logins = 0
        requests = 0

        def handler(request):
            nonlocal logins, requests
            if request.url.path.endswith("/login/pat"):
                logins += 1
                return httpx.Response(200, json={"token": "PRIVATE_REFRESH_TOKEN"})
            requests += 1
            return httpx.Response(401 if requests == 1 else 200, json={"value": []})

        await self.transport(handler)
        self.server.CLIENT._jwt = None
        settings = self.server.Settings(bearer_token=None, api_key="PRIVATE_PAT")
        with patch.object(self.server.CLIENT, "s", settings):
            async with Client(self.server.mcp) as client:
                result = await client.call_tool("search_messages", {"query": {}})
                self.assertFalse(result.is_error)
        events = self.records()[self.start:]
        end = next(e for e in events if e["event"] == "tool_end")
        self.assertEqual(logins, 2)
        self.assertEqual(end["api_calls"], 4)
        self.assertEqual(end["retries"], 1)
        self.assertEqual(end["http_statuses"], {"200": 3, "401": 1})
        text = self.path.read_text()
        self.assertNotIn("PRIVATE_REFRESH_TOKEN", text)
        self.assertNotIn("PRIVATE_PAT", text)

    async def test_disabled_logging_creates_no_file(self):
        path = Path(self.directory.name) / "disabled.jsonl"
        code = (
            "import importlib.util;"
            f"s=importlib.util.spec_from_file_location('server',{str(Path(self.server.__file__))!r});"
            "import sys;m=importlib.util.module_from_spec(s);sys.modules[s.name]=m;"
            "s.loader.exec_module(m);m.diagnostic('test')"
        )
        env = {**os.environ, "NSP_BASE_URL": "https://example.invalid",
               "NSP_BEARER_TOKEN": "PRIVATE_TOKEN", "NSP_DIAGNOSTICS": "false",
               "NSP_DIAGNOSTIC_LOG": str(path)}
        result = await asyncio.to_thread(
            subprocess.run, [sys.executable, "-c", code], env=env,
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(path.exists())

    async def test_rotation_and_write_failure(self):
        path = Path(self.directory.name) / "rotation.jsonl"
        handler = self.server.DiagnosticFileHandler(
            path, maxBytes=1024, backupCount=4, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger = logging.getLogger("diagnostic-rotation-test")
        logger.handlers = [handler]
        logger.propagate = False
        logger.setLevel(logging.INFO)
        try:
            for i in range(100):
                logger.info(json.dumps({"event": "test", "sequence": i, "padding": "x" * 200}))
            paths = list(path.parent.glob("rotation.jsonl*"))
            self.assertEqual(len(paths), 5)
            for file in paths:
                self.assertLessEqual(file.stat().st_size, 1024)
                for line in file.read_text().splitlines():
                    json.loads(line)
            with patch.object(handler, "shouldRollover", side_effect=OSError("PRIVATE_ERROR")):
                with self.assertRaisesRegex(RuntimeError, "Cannot write the diagnostic log"):
                    logger.info("test")
        finally:
            handler.close()
            logger.handlers.clear()


if __name__ == "__main__":
    unittest.main()
