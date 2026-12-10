import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastmcp.exceptions import ToolError


spec = importlib.util.spec_from_file_location(
    "sandbox_wait_time", Path(__file__).resolve().parents[1] / "openwebui-werkzeuge" / "sandbox_wait_time.py"
)
sandbox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sandbox)


def summary(row_id, message_id, sent, status="TemporarilyBlocked", recipient_count=1):
    return {
        "Id": row_id,
        "MessageId": message_id,
        "Sent": sent.isoformat(),
        "Status": status,
        "Sender": "sender@example.invalid",
        "FirstRecipient": "recipient@example.invalid",
        "RecipientCount": recipient_count,
        "WasReceivedFromRelayServer": False,
    }


def operation(row_id, message, created):
    return {
        "Id": row_id,
        "MessageTrackId": message["Id"],
        "Created": (created - timedelta(hours=1)).isoformat(),
        "MessageTrackSummary": message,
        "Operation": {
            "Type": "SandboxAnalysis",
            "Data": json.dumps({"sandboxAnalysisStatus": "TemporarilyRejectedUnknownAttachments"}),
        },
    }


class FakeClient:
    def __init__(self, operations, summaries, cap=2):
        self.operations = operations
        self.summaries = summaries
        self.cap = cap
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def call_tool(self, name, args, **kwargs):
        if name == "server_capabilities":
            return SimpleNamespace(structured_content={"max_results": self.cap})
        self.requests.append(args)
        rows = self.operations if args["entity_set"] == "MessageOperations" else self.summaries
        match = re.search(r"Id lt (\d+)$", args["filter_expression"])
        if match:
            rows = [row for row in rows if row["Id"] < int(match.group(1))]
        rows = sorted(rows, key=lambda row: row["Id"], reverse=True)[: min(args["top"], self.cap)]
        return SimpleNamespace(structured_content={"value": rows})


class SandboxWaitTimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        created = now - timedelta(hours=2)
        self.start = created
        one = summary(101, "one", created - timedelta(seconds=1))
        two = summary(102, "two", created - timedelta(seconds=1))
        three = summary(103, "three", created - timedelta(seconds=1))
        multi = summary(104, "multi", created - timedelta(seconds=1), recipient_count=2)
        self.operations = [
            operation(40, one, created),
            operation(39, one, created + timedelta(seconds=20)),
            operation(38, two, created),
            operation(37, three, created),
            operation(36, multi, created),
        ]
        self.summaries = [
            one, two, three,
            summary(201, "one", created + timedelta(seconds=900), "Success"),
            summary(202, "three", created + timedelta(seconds=500), "Success"),
            summary(203, "three", created + timedelta(seconds=600), "Success"),
        ]
        self.client = FakeClient(self.operations, self.summaries)
        self.tool = sandbox.Tools()

    async def run_tool(self):
        with patch.object(sandbox, "Client", return_value=self.client):
            return json.loads(await self.tool.sandbox_wartezeit())

    async def test_paginates_server_cap_and_excludes_ambiguous_cases(self):
        result = await self.run_tool()
        self.assertEqual(result["status"], "complete_with_limitations")
        self.assertEqual(result["sandbox_operations"], 5)
        self.assertEqual(result["excluded_operations_missing_or_unsuitable_details"], 1)
        self.assertEqual(result["message_ids_with_usable_sandbox_evidence"], 3)
        self.assertEqual(result["candidate_matches"], 1)
        self.assertEqual(result["candidate_average_seconds"], 901)
        self.assertEqual(result["no_success_in_period"], 1)
        self.assertEqual(result["ambiguous_message_ids"], 1)
        self.assertTrue(any("Id lt" in request["filter_expression"] for request in self.client.requests))
        self.assertTrue(all(request["top"] == 2 for request in self.client.requests))
        self.assertNotIn("sender@example.invalid", json.dumps(result))

    async def test_page_limit_is_reported_as_incomplete(self):
        self.tool.valves.MAX_OPERATION_PAGES = 1
        self.client.summaries = [self.summaries[0], self.summaries[3]]
        result = await self.run_tool()
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["sandbox_operations"], 2)

    async def test_rejects_non_sandbox_evidence(self):
        self.operations[0]["Operation"]["Type"] = "ContentFiltering"
        result = await self.run_tool()
        self.assertEqual(result["status"], "error")
        self.assertIn("Sandbox-Beleg", result["error"])
        self.assertNotIn("candidate_average_seconds", result)

    async def test_rejects_duplicate_or_unsorted_pages(self):
        self.operations[1]["Id"] = self.operations[0]["Id"]
        result = await self.run_tool()
        self.assertEqual(result["status"], "error")
        self.assertIn("sortiert", result["error"])

    async def test_rejection_after_success_is_ambiguous(self):
        later = summary(105, "one", self.start + timedelta(seconds=1000))
        self.operations[1]["MessageTrackSummary"] = later
        self.operations[1]["MessageTrackId"] = later["Id"]
        result = await self.run_tool()
        self.assertEqual(result["candidate_matches"], 0)
        self.assertEqual(result["ambiguous_message_ids"], 2)

    async def test_requires_valid_days_and_url(self):
        result = json.loads(await self.tool.sandbox_wartezeit(days=0))
        self.assertEqual(result["status"], "error")
        self.tool.valves.MCP_URL = "file:///local"
        result = json.loads(await self.tool.sandbox_wartezeit())
        self.assertEqual(result["status"], "error")

    async def test_lookup_rejects_rows_for_unrequested_message_ids(self):
        self.client.summaries.append(
            summary(300, "unrequested", self.start + timedelta(seconds=1), "Success")
        )
        result = await self.run_tool()
        self.assertEqual(result["status"], "error")
        self.assertIn("ausserhalb des Filters", result["error"])

    async def test_mcp_failure_is_an_error_without_sensitive_details(self):
        async def fail(name, args, **kwargs):
            raise ToolError("private message")

        self.client.call_tool = fail
        result = await self.run_tool()
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error_type"], "ToolError")
        self.assertNotIn("private message", json.dumps(result))

    def test_import_json_contains_current_tool_source(self):
        directory = Path(__file__).resolve().parents[1] / "openwebui-werkzeuge"
        payload = json.loads((directory / "sandbox_wait_time.json").read_text(encoding="utf-8"))
        self.assertEqual(len(payload), 1)
        self.assertTrue(payload[0]["id"].isidentifier())
        self.assertEqual(payload[0]["content"], (directory / "sandbox_wait_time.py").read_text(encoding="utf-8"))
        self.assertTrue(payload[0]["name"])
        self.assertIsInstance(payload[0]["meta"], dict)


if __name__ == "__main__":
    unittest.main()
