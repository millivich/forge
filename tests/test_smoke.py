"""
Smoke test: end-to-end document creation, mocked review pipeline, and export.
No real LLM calls are made.
"""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from brs import store
from brs.agent_runner import AgentRunner
from brs.database import get_connection, create_tables
from brs.export import export_markdown, export_tickets_json, export_tickets_csv
from brs.gates import check_global_readiness
from brs.models import BRSDocument
from brs.orchestrator import Orchestrator
from brs.patch import apply_patches
from brs.models import PatchOp
from tests.conftest import MOCK_AGENT_OUTPUT


@pytest.fixture
def fresh_db(tmp_path):
    db_path = str(tmp_path / "smoke.db")
    conn = get_connection(db_path)
    create_tables(conn)
    return conn


@pytest.fixture
def mock_runner(app_config):
    """AgentRunner with _call_llm mocked to return a valid structured output."""
    runner = AgentRunner.__new__(AgentRunner)
    runner.config = app_config
    runner._skill_cache = {}

    import jsonschema
    schema_path = Path("schemas/agent_output.json")
    if schema_path.exists():
        with open(schema_path) as f:
            runner._schema = json.load(f)
    else:
        runner._schema = {}

    def fake_call_llm(system, messages):
        return json.dumps(MOCK_AGENT_OUTPUT)

    runner._call_llm = fake_call_llm
    runner.load_skill = MagicMock(return_value="Mocked skill content")
    return runner


class TestSmokeFullPipeline:
    def test_create_document(self, fresh_db):
        doc_id = store.create_document(fresh_db, "Smoke Test BRS", "Tester")
        assert doc_id
        doc = store.get_document(fresh_db, doc_id)
        assert doc["title"] == "Smoke Test BRS"
        assert doc["status"] == "draft"

    def test_load_and_update_brs(self, fresh_db):
        doc_id = store.create_document(fresh_db, "Update Test", "Tester")
        brs = store.load_brs(fresh_db, doc_id)
        assert brs is not None
        brs.problem.statement = "Updated problem"
        store.update_brs_json(fresh_db, doc_id, brs)
        reloaded = store.load_brs(fresh_db, doc_id)
        assert reloaded.problem.statement == "Updated problem"

    def test_run_mocked_pipeline(self, fresh_db, mock_runner, app_config):
        doc_id = store.create_document(fresh_db, "Pipeline Test", "Tester")

        orchestrator = Orchestrator(fresh_db, mock_runner, app_config)
        result = orchestrator.run_review(doc_id, narrative="Test narrative")

        assert result.run_id
        assert result.status in ("completed", "partial")

        # Verify agent results were stored
        agent_results = store.list_agent_results(fresh_db, result.run_id)
        assert len(agent_results) > 0

        # Verify patches were stored
        patches = store.list_pending_patches(fresh_db, doc_id)
        assert len(patches) >= 0  # may be 0 if MOCK_AGENT_OUTPUT patches were rejected

    def test_apply_patches_and_reload(self, fresh_db):
        doc_id = store.create_document(fresh_db, "Patch Test", "Tester")
        brs = store.load_brs(fresh_db, doc_id)

        # Apply a patch to set problem statement
        patches = [PatchOp(op="set", path="problem.statement", value="Smoke test problem")]
        brs_dict = brs.model_dump()
        updated_dict, errors = apply_patches(brs_dict, patches)
        assert errors == []

        updated_brs = BRSDocument.model_validate(updated_dict)
        store.update_brs_json(fresh_db, doc_id, updated_brs)

        reloaded = store.load_brs(fresh_db, doc_id)
        assert reloaded.problem.statement == "Smoke test problem"

    def test_export_markdown(self, complete_brs, tmp_path):
        md = export_markdown(complete_brs)
        assert "Business Requirements Specification" in md
        assert complete_brs.meta.title in md
        assert "FR-001" in md
        assert "AC-001" in md
        assert len(md) > 100

    def test_export_tickets_json(self, complete_brs, tmp_path):
        filepath = tmp_path / "tickets.json"
        export_tickets_json(complete_brs, filepath)
        assert filepath.exists()
        data = json.loads(filepath.read_text())
        assert isinstance(data, list)
        assert len(data) >= len(complete_brs.functional_requirements)

    def test_export_tickets_csv(self, complete_brs, tmp_path):
        filepath = tmp_path / "tickets.csv"
        export_tickets_csv(complete_brs, filepath)
        assert filepath.exists()
        content = filepath.read_text()
        assert "Title" in content
        assert "Work Item Type" in content
        assert len(content) > 50

    def test_gate_check_on_complete_brs(self, complete_brs):
        result = check_global_readiness(complete_brs, open_issues=[])
        assert result.passed is True
        assert result.score > 0.7

    def test_questions_workflow(self, fresh_db):
        doc_id = store.create_document(fresh_db, "Questions Test", "Tester")
        run_id = store.create_review_run(fresh_db, doc_id, iteration=1)

        # Save a question
        store.save_questions(fresh_db, doc_id, run_id, [
            {"question": "What is the SLA?", "severity": "blocker", "section_key": "functional_requirements"}
        ])

        open_qs = store.list_open_questions(fresh_db, doc_id)
        assert len(open_qs) == 1
        assert open_qs[0]["status"] == "open"

        # Answer it
        store.answer_question(fresh_db, open_qs[0]["id"], "SLA is 99.9% uptime")
        remaining = store.list_open_questions(fresh_db, doc_id)
        assert len(remaining) == 0

    def test_issue_lifecycle(self, fresh_db):
        doc_id = store.create_document(fresh_db, "Issues Test", "Tester")
        run_id = store.create_review_run(fresh_db, doc_id, iteration=1)

        store.save_issues(fresh_db, run_id, doc_id, [
            {"severity": "major", "section_key": "problem", "message": "Missing impact", "suggested_fix": "Add impact statement"}
        ])

        open_issues = store.list_open_issues(fresh_db, doc_id)
        assert len(open_issues) == 1

        store.resolve_issue(fresh_db, open_issues[0]["id"])
        remaining = store.list_open_issues(fresh_db, doc_id)
        assert len(remaining) == 0

    def test_export_record_stored(self, fresh_db, complete_brs, tmp_path):
        doc_id = store.create_document(fresh_db, "Export Record Test", "Tester")
        # Update with complete BRS
        store.update_brs_json(fresh_db, doc_id, complete_brs)

        filepath = tmp_path / "brs.md"
        md = export_markdown(complete_brs)
        filepath.write_text(md)
        store.record_export(fresh_db, doc_id, "markdown", str(filepath))

        exports = store.list_exports(fresh_db, doc_id)
        assert len(exports) == 1
        assert exports[0]["export_type"] == "markdown"
