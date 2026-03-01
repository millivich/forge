"""Tests for the patch system."""
from __future__ import annotations

import copy
import pytest

from brs.models import PatchOp
from brs.patch import apply_patch, validate_patch, preview_patch, apply_patches, PatchError


@pytest.fixture
def sample_dict():
    return {
        "meta": {"title": "Test", "status": "draft"},
        "problem": {"statement": "Old statement", "impact": "", "success_metrics": []},
        "functional_requirements": [
            {"id": "FR-001", "title": "Login", "priority": "high", "inputs": ["email"]},
            {"id": "FR-002", "title": "Logout", "priority": "medium", "inputs": []},
        ],
        "tags": ["alpha", "beta"],
    }


class TestApplyPatchSet:
    def test_set_scalar(self, sample_dict):
        patch = PatchOp(op="set", path="meta.status", value="ready")
        result = apply_patch(sample_dict, patch)
        assert result["meta"]["status"] == "ready"

    def test_set_nested(self, sample_dict):
        patch = PatchOp(op="set", path="problem.statement", value="New statement")
        result = apply_patch(sample_dict, patch)
        assert result["problem"]["statement"] == "New statement"

    def test_set_does_not_mutate_input(self, sample_dict):
        original = copy.deepcopy(sample_dict)
        patch = PatchOp(op="set", path="meta.status", value="ready")
        apply_patch(sample_dict, patch)
        assert sample_dict == original

    def test_set_invalid_path_raises(self, sample_dict):
        patch = PatchOp(op="set", path="nonexistent.field.deep", value="x")
        with pytest.raises((PatchError, KeyError)):
            apply_patch(sample_dict, patch)


class TestApplyPatchAppend:
    def test_append_to_list(self, sample_dict):
        patch = PatchOp(op="append", path="tags", value="gamma")
        result = apply_patch(sample_dict, patch)
        assert "gamma" in result["tags"]
        assert len(result["tags"]) == 3

    def test_append_object_to_list(self, sample_dict):
        patch = PatchOp(op="append", path="problem.success_metrics", value="Metric A")
        result = apply_patch(sample_dict, patch)
        assert "Metric A" in result["problem"]["success_metrics"]

    def test_append_to_non_list_raises(self, sample_dict):
        patch = PatchOp(op="append", path="meta.title", value="extra")
        with pytest.raises(PatchError):
            apply_patch(sample_dict, patch)


class TestApplyPatchRemove:
    def test_remove_dict_key(self, sample_dict):
        patch = PatchOp(op="remove", path="meta.status")
        result = apply_patch(sample_dict, patch)
        assert "status" not in result["meta"]

    def test_remove_list_item_by_selector(self, sample_dict):
        patch = PatchOp(op="remove", path="functional_requirements", selector={"id": "FR-001"})
        result = apply_patch(sample_dict, patch)
        ids = [fr["id"] for fr in result["functional_requirements"]]
        assert "FR-001" not in ids
        assert "FR-002" in ids

    def test_remove_with_no_match_raises(self, sample_dict):
        patch = PatchOp(op="remove", path="functional_requirements", selector={"id": "FR-999"})
        with pytest.raises(PatchError):
            apply_patch(sample_dict, patch)


class TestApplyPatchUpsert:
    def test_upsert_existing_item(self, sample_dict):
        patch = PatchOp(
            op="upsert_list_item",
            path="functional_requirements",
            value={"id": "FR-001", "title": "Updated Login", "priority": "medium"},
            key="id",
        )
        result = apply_patch(sample_dict, patch)
        fr = next(x for x in result["functional_requirements"] if x["id"] == "FR-001")
        assert fr["title"] == "Updated Login"

    def test_upsert_new_item(self, sample_dict):
        patch = PatchOp(
            op="upsert_list_item",
            path="functional_requirements",
            value={"id": "FR-003", "title": "Register"},
            key="id",
        )
        result = apply_patch(sample_dict, patch)
        ids = [fr["id"] for fr in result["functional_requirements"]]
        assert "FR-003" in ids
        assert len(result["functional_requirements"]) == 3

    def test_upsert_without_key_raises(self, sample_dict):
        patch = PatchOp(op="upsert_list_item", path="functional_requirements", value={"id": "FR-003"})
        with pytest.raises(PatchError):
            apply_patch(sample_dict, patch)


class TestValidatePatch:
    def test_valid_patch_returns_true(self, sample_dict):
        patch = PatchOp(op="set", path="meta.status", value="ready")
        ok, err = validate_patch(sample_dict, patch)
        assert ok is True
        assert err == ""

    def test_invalid_patch_returns_false(self, sample_dict):
        patch = PatchOp(op="append", path="meta.title", value="x")
        ok, err = validate_patch(sample_dict, patch)
        assert ok is False
        assert err != ""


class TestPreviewPatch:
    def test_preview_shows_before_and_after(self, sample_dict):
        patch = PatchOp(op="set", path="meta.status", value="ready")
        preview = preview_patch(sample_dict, patch)
        assert preview["before"] == "draft"
        assert preview["after"] == "ready"
        assert preview["valid"] is True

    def test_preview_invalid_patch(self, sample_dict):
        patch = PatchOp(op="append", path="meta.title", value="x")
        preview = preview_patch(sample_dict, patch)
        assert preview["valid"] is False
        assert preview["error"] != ""

    def test_preview_does_not_mutate(self, sample_dict):
        original = copy.deepcopy(sample_dict)
        patch = PatchOp(op="set", path="meta.status", value="ready")
        preview_patch(sample_dict, patch)
        assert sample_dict == original


class TestApplyPatches:
    def test_apply_multiple_valid(self, sample_dict):
        patches = [
            PatchOp(op="set", path="meta.status", value="in_review"),
            PatchOp(op="append", path="tags", value="new_tag"),
        ]
        result, errors = apply_patches(sample_dict, patches)
        assert result["meta"]["status"] == "in_review"
        assert "new_tag" in result["tags"]
        assert errors == []

    def test_partial_failure_collects_errors(self, sample_dict):
        patches = [
            PatchOp(op="set", path="meta.status", value="ready"),     # valid
            PatchOp(op="append", path="meta.title", value="oops"),    # invalid
            PatchOp(op="append", path="tags", value="ok"),             # valid
        ]
        result, errors = apply_patches(sample_dict, patches)
        assert result["meta"]["status"] == "ready"
        assert "ok" in result["tags"]
        assert len(errors) == 1
