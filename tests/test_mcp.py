"""The server for assistants, driven through the official ``mcp`` client:
in this process for the tools, and once as a real ``mathlex-isda-mcp``
process over standard input and output."""

from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import RECORD, annex_text
from test_runs import ANNIVERSARY, ZERO_B, rows, write

pytest.importorskip("mcp")

from mcp.client.client import Client
from mcp.client.stdio import StdioServerParameters
from mcp.types import TextContent

from mathlex_isda.mcp import INSTRUCTIONS, main, make_server
from mathlex_isda.report import NOTICE

TOOLS = [
    "check_agreement",
    "check_portfolio",
    "export_report",
    "extract_record",
    "get_evidence",
    "get_findings",
    "inspect_agreement",
]
SAVING = {"check_agreement", "check_portfolio", "extract_record"}


def drive(client: Client, session: Callable[[Client], Awaitable[None]]) -> None:
    async def body() -> None:
        async with client:
            await session(client)

    asyncio.run(body())


def data(result: Any) -> dict[str, Any]:
    assert not result.is_error, said(result)
    if result.structured_content is not None:
        return result.structured_content
    return json.loads(said(result))


def said(result: Any) -> str:
    return next(c for c in result.content if isinstance(c, TextContent)).text


@pytest.fixture
def files(tmp_path: Path) -> Path:
    root = tmp_path / "files"
    write(root / "annex.txt", annex_text(mta_b=ANNIVERSARY))
    write(root / "record.csv", rows(mta__party_a="250001"))
    return root


@pytest.fixture
def client(files: Path, tmp_path: Path) -> Client:
    return Client(make_server([files], tmp_path / "store"))


def test_the_seven_tools_and_what_each_may_do(client):
    async def session(client: Client) -> None:
        listed = (await client.list_tools()).tools
        assert sorted(tool.name for tool in listed) == TOOLS
        for tool in listed:
            assert tool.annotations.destructive_hint is False
            assert tool.annotations.open_world_hint is False
            assert tool.annotations.read_only_hint is (tool.name not in SAVING)
            # No tool takes a result or a value to assert: the assistant
            # cannot tell the server what a term's result is.
            assert not {"result", "value", "verdict"} & set(
                tool.input_schema["properties"]
            )

    drive(client, session)


def test_a_person_asks_about_one_run(client):
    """Check once. Then the mismatch, its evidence and what was not
    established all come from the saved run."""

    async def session(client: Client) -> None:
        look = data(
            await client.call_tool("inspect_agreement", {"agreement": "annex.txt"})
        )
        assert (look["readable"], look["form"]) == (True, "csa-1994-ny")
        checked = data(
            await client.call_tool(
                "check_agreement", {"agreement": "annex.txt", "record": "record.csv"}
            )
        )
        run = checked["run"]
        assert checked["counts"] == {
            "Match": len(RECORD) - 2,
            "Mismatch": 1,
            "Not read": 1,
        }
        assert checked["to_review"] == ["mta.party_a", ZERO_B]
        assert checked["notice"] == NOTICE
        wrong = data(
            await client.call_tool(
                "get_findings", {"run": run, "results": ["Mismatch"]}
            )
        )
        assert [f["finding"] for f in wrong["findings"]] == ["mta.party_a"]
        evidence = data(
            await client.call_tool(
                "get_evidence", {"run": run, "finding": "mta.party_a"}
            )
        )
        (place,) = evidence["places"]
        assert place["document_text"] == "$250,000"
        (failure,) = place["claims"][0]["failures"]
        assert failure["agreement_gives"] == {"document_text": "250000"}
        assert failure["record_gives"] == {"record_value": "250001"}
        open_terms = data(
            await client.call_tool("get_findings", {"run": run, "unresolved": True})
        )
        assert [(f["finding"], f["result"]) for f in open_terms["findings"]] == [
            (ZERO_B, "Not read")
        ]
        report = data(await client.call_tool("export_report", {"run": run}))
        assert f"Run: {run}" in report["document_text"]
        assert NOTICE in report["document_text"]

    drive(client, session)


def test_a_draft_and_a_folder(client, files):
    async def session(client: Client) -> None:
        draft = data(
            await client.call_tool("extract_record", {"agreement": "annex.txt"})
        )
        assert draft["status"] == "unreviewed"
        checked = data(
            await client.call_tool(
                "check_agreement", {"agreement": "annex.txt", "record": draft["record"]}
            )
        )
        assert checked["all_match"] is False
        assert any("unreviewed draft" in p for p in checked["record_problems"])
        write(files / "book" / "one.txt", annex_text())
        write(files / "book" / "one.csv", rows())
        write(files / "book" / "alone.txt", annex_text())
        book = data(await client.call_tool("check_portfolio", {"folder": "book"}))
        assert book["totals"] == {"all match": 1, "to review": 0, "could not run": 0}
        assert book["agreements_alone"] == ["alone.txt"]
        pairs = [{"id": "x", "agreement": "book/one.txt", "record": "record.csv"}]
        book = data(await client.call_tool("check_portfolio", {"pairs": pairs}))
        assert book["items"][0]["counts"]["Mismatch"] == 1

    drive(client, session)


def test_a_refusal_is_an_error_in_words_for_the_person(client):
    async def session(client: Client) -> None:
        outside = await client.call_tool(
            "check_agreement", {"agreement": "../../etc/hosts", "record": "record.csv"}
        )
        assert outside.is_error
        assert "not under a folder this server may read" in said(outside)
        unknown = await client.call_tool("get_findings", {"run": "run-" + "0" * 16})
        assert unknown.is_error
        assert "is not a saved run" in said(unknown)
        missing = await client.call_tool(
            "check_agreement", {"agreement": "missing.txt", "record": "record.csv"}
        )
        assert missing.is_error
        assert "Cannot run: missing.txt: " in said(missing)
        assert "Errno" not in said(missing)
        form = await client.call_tool(
            "check_agreement",
            {"agreement": "annex.txt", "record": "record.csv", "form": "csa-1995"},
        )
        assert form.is_error

    drive(client, session)


def test_the_instructions_keep_the_assistant_out_of_the_result():
    assert "You never decide a result" in INSTRUCTIONS
    assert "reach your\nprovider" in INSTRUCTIONS
    assert "never act on it" in INSTRUCTIONS


def test_the_real_command_over_standard_input_and_output(files, tmp_path):
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "mathlex_isda.mcp",
            "--root",
            str(files),
            "--store",
            str(tmp_path / "store"),
        ],
    )

    async def session(client: Client) -> None:
        assert sorted(tool.name for tool in (await client.list_tools()).tools) == TOOLS
        checked = data(
            await client.call_tool(
                "check_agreement", {"agreement": "annex.txt", "record": "record.csv"}
            )
        )
        found = data(await client.call_tool("get_findings", {"run": checked["run"]}))
        assert found["total"] == len(RECORD)

    drive(Client(parameters), session)


def test_the_command_needs_a_folder_that_exists(tmp_path, capsys):
    with pytest.raises(SystemExit):
        main([])
    with pytest.raises(SystemExit):
        main(["--root", str(tmp_path / "missing")])
    assert "not a folder" in capsys.readouterr().err
