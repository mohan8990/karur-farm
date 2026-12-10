"""Comment-preserving, line-level edits of the hand-written YAML config files.

``config/crops.yaml`` is a long hand-curated file with comments on most lines and YAML
anchors for the source URLs. A YAML round trip (load -> dump) would drop all of that, so the
web UI edits only the numeric leaves it exposes, in place:

* a scalar line            ``    farmgate_discount: 0.80   # comment``
* a flow mapping on a line ``    cost_per_acre: {seed: 35000, labour: 20000}  # comment``
* a flow mapping one level down, under a block key::

      cost_per_acre:
        establishment: {tubers: 390000}
        recurring: {operational: 200000}     # comment

Everything else in the file (comments, anchors, ordering, spacing) is left byte-for-byte as
it was. Every edit is validated by re-loading the result with the real loader before the
file is replaced (atomically), and recorded in a JSON-lines change log.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import yaml

_KEY_RE = re.compile(r"^(?P<indent>\s*)(?P<key>[A-Za-z0-9_]+):(?P<rest>.*)$")


class EditError(ValueError):
    """The requested edit cannot be applied (unknown path, non-numeric value, ...)."""


def _split_comment(rest: str) -> tuple[str, str]:
    """('value part', '  # comment') for the text after ``key:`` (quotes respected)."""
    in_s = in_d = False
    for i, ch in enumerate(rest):
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == "#" and not in_s and not in_d and (i == 0 or rest[i - 1] in " \t"):
            j = i
            while j > 0 and rest[j - 1] in " \t":
                j -= 1
            return rest[:j], rest[j:]
    return rest.rstrip(), ""


def _fmt_num(v: float) -> str:
    f = float(v)
    return str(int(f)) if f.is_integer() and abs(f) < 1e15 else repr(round(f, 6))


def _flow(d: dict) -> str:
    return "{" + ", ".join(f"{k}: {_fmt_num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v}"
                           for k, v in d.items()) + "}"


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def find_block(lines: list[str], path: list[str]) -> tuple[int, int]:
    """(start, end) line range of the mapping at ``path`` (e.g. ["crops", "tomato"]);
    ``start`` is the key line, ``end`` is exclusive."""
    lo, hi, depth_indent = 0, len(lines), -1
    start = -1
    for key in path:
        found = -1
        child_indent = None
        for i in range(lo, hi):
            ln = lines[i]
            if not ln.strip() or ln.lstrip().startswith("#"):
                continue
            ind = _indent(ln)
            if ind <= depth_indent:
                break
            if child_indent is None:
                child_indent = ind
            if ind != child_indent:
                continue
            m = _KEY_RE.match(ln)
            if m and m.group("key") == key:
                found = i
                break
        if found < 0:
            raise EditError(f"key {'.'.join(path)!r} not found (stopped at {key!r})")
        start = found
        depth_indent = _indent(lines[found])
        lo = found + 1
        end = lo
        for j in range(lo, len(lines)):
            ln = lines[j]
            if not ln.strip() or ln.lstrip().startswith("#"):
                continue
            if _indent(ln) <= depth_indent:
                break
            end = j + 1
        hi = end
    return start, hi


def set_number(lines: list[str], block: tuple[int, int], path: list[str], value: float) -> str:
    """Set the numeric leaf ``path`` (relative to the mapping whose lines are ``block``).
    Returns the old value as text. Supports scalar lines, flow mappings on the key line
    and flow mappings one block level down."""
    if not path:
        raise EditError("empty path")
    start, end = block
    base = _indent(lines[start])
    # the direct children of the block
    for i in range(start + 1, end):
        m = _KEY_RE.match(lines[i])
        if not m or _indent(lines[i]) <= base or m.group("key") != path[0]:
            continue
        indent, key, rest = m.group("indent"), m.group("key"), m.group("rest")
        val, comment = _split_comment(rest)
        sval = val.strip()
        if len(path) == 1:
            if sval.startswith(("{", "[")) or sval == "":
                raise EditError(f"{key} is not a scalar")
            old = sval
            lines[i] = f"{indent}{key}: {_fmt_num(value)}{comment}"
            return old
        if sval.startswith("{"):
            d = yaml.safe_load(sval)
            if not isinstance(d, dict):
                raise EditError(f"{key} is not a mapping")
            if len(path) != 2:
                raise EditError(f"path {'.'.join(path)} is too deep for a flow mapping")
            if path[1] not in d:
                raise EditError(f"{key} has no field {path[1]!r} (fields: {list(d)})")
            old = d[path[1]]
            if isinstance(old, (dict, list)) or isinstance(old, bool):
                raise EditError(f"{key}.{path[1]} is not a number")
            d[path[1]] = float(value)
            # keep the original column of the comment when the new text fits
            new = f"{indent}{key}: {_flow(d)}"
            if comment:
                stripped = comment.lstrip()
                orig_col = len(lines[i].rstrip()) - len(stripped)
                new = new + " " * max(1, orig_col - len(new)) + stripped
            lines[i] = new
            return str(old)
        if sval == "":       # block mapping: recurse one level
            sub_end = i + 1
            for j in range(i + 1, end):
                if not lines[j].strip() or lines[j].lstrip().startswith("#"):
                    sub_end = j + 1
                    continue
                if _indent(lines[j]) <= _indent(lines[i]):
                    break
                sub_end = j + 1
            return set_number(lines, (i, sub_end), path[1:], value)
        raise EditError(f"{key} has an unsupported layout")
    raise EditError(f"field {'.'.join(path)!r} not found")


def apply_edits(path: Path, root: list[str], edits: list[dict], validate: Callable[[Path], Any],
                log_path: Path | None = None, note: str = "") -> list[dict]:
    """Apply ``edits`` ([{path: [...], value: number}]) under the mapping ``root`` of the YAML
    file at ``path``. ``validate(tmp_path)`` must load the edited copy (raise to reject).
    Writes atomically, appends one JSON line per change to ``log_path``; returns the changes."""
    text = path.read_text(encoding="utf-8")
    trailing_nl = text.endswith("\n")
    lines = text.splitlines()
    changes = []
    for e in edits:
        p = [str(x) for x in e.get("path") or []]
        try:
            v = float(e["value"])
        except (KeyError, TypeError, ValueError):
            raise EditError(f"{'.'.join(p)}: value must be a number") from None
        if v != v or v in (float("inf"), float("-inf")):
            raise EditError(f"{'.'.join(p)}: value must be finite")
        if v < 0:
            raise EditError(f"{'.'.join(p)}: value must not be negative")
        block = find_block(lines, root)
        old = set_number(lines, block, p, v)
        changes.append({"field": ".".join(root[1:] + p) if len(root) > 1 else ".".join(p),
                        "old": old, "new": _fmt_num(v)})
    new_text = "\n".join(lines) + ("\n" if trailing_nl else "")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(new_text, encoding="utf-8")
    try:
        validate(tmp)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        raise EditError(f"the edited file does not load: {exc}") from exc
    tmp.replace(path)
    if log_path is not None and changes:
        ts = datetime.now().isoformat(timespec="seconds")
        with open(log_path, "a", encoding="utf-8") as fh:
            for c in changes:
                fh.write(json.dumps({"at": ts, "file": path.name, "block": ".".join(root), **c,
                                     "note": note}, ensure_ascii=False) + "\n")
    return changes


def read_log(log_path: Path, block: str | None = None, limit: int = 200) -> list[dict]:
    if not log_path.exists():
        return []
    out = []
    for ln in log_path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if block is None or r.get("block") == block:
            out.append(r)
    return out[-limit:][::-1]
