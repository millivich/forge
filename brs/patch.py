"""Patch system: apply, validate, and preview patches against BRS JSON dicts."""
from __future__ import annotations

import copy
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from .models import PatchOp, BRSDocument

logger = logging.getLogger(__name__)


class PatchError(Exception):
    pass


def _get_nested(obj: Any, parts: List[str]) -> Any:
    """Navigate into a nested dict/list using path parts."""
    for part in parts:
        if isinstance(obj, dict):
            obj = obj[part]
        elif isinstance(obj, list):
            obj = obj[int(part)]
        else:
            raise PatchError(f"Cannot navigate into {type(obj)} with key '{part}'")
    return obj


def _set_nested(obj: Any, parts: List[str], value: Any) -> None:
    """Set a value in a nested dict/list using path parts."""
    for part in parts[:-1]:
        if isinstance(obj, dict):
            obj = obj[part]
        elif isinstance(obj, list):
            obj = obj[int(part)]
        else:
            raise PatchError(f"Cannot navigate into {type(obj)} with key '{part}'")
    last = parts[-1]
    if isinstance(obj, dict):
        obj[last] = value
    elif isinstance(obj, list):
        obj[int(last)] = value
    else:
        raise PatchError(f"Cannot set into {type(obj)}")


def _split_path(path: str) -> List[str]:
    """Split dot-notation path into parts, e.g. 'problem.success_metrics' -> ['problem', 'success_metrics']."""
    return [p for p in path.split(".") if p]


def apply_patch(brs_dict: dict, patch: PatchOp) -> dict:
    """
    Apply a single patch operation to a BRS dict copy.
    Returns the modified dict. Does not mutate the input.
    """
    result = copy.deepcopy(brs_dict)
    parts = _split_path(patch.path)

    if not parts:
        raise PatchError("Patch path must not be empty")

    if patch.op == "set":
        _set_nested(result, parts, patch.value)

    elif patch.op == "append":
        parent = _get_nested(result, parts)
        if not isinstance(parent, list):
            raise PatchError(f"append requires a list at '{patch.path}', got {type(parent)}")
        parent.append(patch.value)

    elif patch.op == "remove":
        if patch.selector:
            # selector: navigate TO the list at path, then remove matching item from it
            target = _get_nested(result, parts)
            if not isinstance(target, list):
                raise PatchError(f"remove with selector requires a list at '{patch.path}', got {type(target)}")
            to_remove = None
            for item in target:
                if isinstance(item, dict) and all(item.get(k) == v for k, v in patch.selector.items()):
                    to_remove = item
                    break
            if to_remove is None:
                raise PatchError(f"No item matching selector {patch.selector} at '{patch.path}'")
            target.remove(to_remove)
        else:
            # No selector: navigate to parent and delete the key or pop the index
            if len(parts) == 1:
                parent = result
            else:
                parent = _get_nested(result, parts[:-1])
            last = parts[-1]
            if isinstance(parent, dict):
                if last not in parent:
                    raise PatchError(f"Key '{last}' not found for remove at '{patch.path}'")
                del parent[last]
            elif isinstance(parent, list):
                parent.pop(int(last))
            else:
                raise PatchError(f"Cannot remove from {type(parent)}")

    elif patch.op == "upsert_list_item":
        target = _get_nested(result, parts)
        if not isinstance(target, list):
            raise PatchError(f"upsert_list_item requires a list at '{patch.path}'")
        if patch.key is None:
            raise PatchError("upsert_list_item requires a 'key' field")
        if not isinstance(patch.value, dict):
            raise PatchError("upsert_list_item requires value to be a dict")
        key_val = patch.value.get(patch.key)
        for i, item in enumerate(target):
            if isinstance(item, dict) and item.get(patch.key) == key_val:
                target[i] = patch.value
                break
        else:
            target.append(patch.value)

    else:
        raise PatchError(f"Unknown patch op: {patch.op!r}")

    return result


def validate_patch(brs_dict: dict, patch: PatchOp) -> Tuple[bool, str]:
    """
    Check if a patch is safe to apply.
    Returns (is_valid, error_message). error_message is "" if valid.
    """
    try:
        apply_patch(brs_dict, patch)
        return True, ""
    except (PatchError, KeyError, IndexError, ValueError, TypeError) as exc:
        return False, str(exc)


def preview_patch(brs_dict: dict, patch: PatchOp) -> Dict[str, Any]:
    """
    Compute before/after values without mutating brs_dict.
    Returns {"path": str, "op": str, "before": any, "after": any, "valid": bool, "error": str}
    """
    parts = _split_path(patch.path)
    try:
        before = copy.deepcopy(_get_nested(brs_dict, parts))
    except (KeyError, IndexError, TypeError, PatchError):
        before = None

    try:
        after_dict = apply_patch(brs_dict, patch)
        try:
            after = _get_nested(after_dict, parts)
        except (KeyError, IndexError, TypeError, PatchError):
            after = None
        return {"path": patch.path, "op": patch.op, "before": before, "after": after, "valid": True, "error": ""}
    except (PatchError, KeyError, IndexError, ValueError, TypeError) as exc:
        return {"path": patch.path, "op": patch.op, "before": before, "after": None, "valid": False, "error": str(exc)}


def apply_patches(
    brs_dict: dict,
    patches: List[PatchOp],
) -> Tuple[dict, List[str]]:
    """
    Apply a list of patches sequentially.
    Returns (updated_dict, list_of_errors). Errors from invalid patches are collected but
    valid patches still apply.
    """
    result = copy.deepcopy(brs_dict)
    errors: List[str] = []
    for i, patch in enumerate(patches):
        try:
            result = apply_patch(result, patch)
        except (PatchError, KeyError, IndexError, ValueError, TypeError) as exc:
            errors.append(f"Patch {i} ({patch.op} {patch.path}): {exc}")
            logger.warning("Patch %d failed: %s", i, exc)
    return result, errors
