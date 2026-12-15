"""SLAP Gateway — Bidirectional JSON <-> SLAP Converter

Deterministic, zero-dependency bridge between JSON payloads and SLAP streams.
Implements the One-Shot Pre-Node Binding & Strict Ancestor-Tree Inheritance model.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
import re
from typing import Any, Dict, List, Optional, Tuple

SCALAR_KEY = "_"
_INT = re.compile(r"^-?(0|[1-9]\d*)$")
_FLOAT = re.compile(r"^-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?$")


def _coerce_scalar(text: str) -> Any:
    """Type resolution for scalar values."""
    if text == "true":
        return True
    if text == "false":
        return False
    if text == "null":
        return None
    if _INT.match(text):
        return int(text)
    if _FLOAT.match(text):
        return float(text)
    return text


def _format_scalar(val: Any) -> str:
    """Formats a Python scalar into SLAP string representation."""
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)


def _sanitize_id(raw_id: Any) -> str:
    """Enforces strict underscore identifiers without whitespace."""
    cleaned = re.sub(r"\s+", "_", str(raw_id).strip())
    return cleaned if cleaned else "node"


def _is_scalar(val: Any) -> bool:
    return val is None or isinstance(val, (bool, int, float, str))


# ==============================================================================
# DECODER: SLAP -> JSON (One-Shot Pre-Node + Strict Ancestor Tree Inheritance)
# ==============================================================================


class SLAPGatewayDecoder:
    """Deterministic single-pass SLAP stream decoder."""

    def __init__(self) -> None:
        self.node_stack: List[str] = []
        self.node_attrs_stack: List[Dict[str, str]] = []
        self.pending_attrs: Dict[int, Dict[str, str]] = {}
        self.nodes: List[Dict[str, Any]] = []

    @staticmethod
    def _count_prefix(line: str, char: str) -> int:
        count = 0
        for c in line:
            if c != char:
                break
            count += 1
        return count

    def _parse_line(self, raw_line: str) -> Optional[Tuple[str, int, str]]:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            return None

        if line.startswith("-"):
            depth = self._count_prefix(line, "-")
            return ("node", depth, line[depth:].strip())

        if line.startswith("."):
            depth = self._count_prefix(line, ".")
            return ("attr", depth, line[depth:].strip())

        return None

    def parse_nodes(self, text: str) -> List[Dict[str, Any]]:
        """Parses a SLAP stream into a flat sequence of immutable node records."""
        self.node_stack = []
        self.node_attrs_stack = []
        self.pending_attrs = {}
        self.nodes = []

        for raw_line in text.splitlines():
            token = self._parse_line(raw_line)
            if not token:
                continue

            token_type, depth, payload = token

            if token_type == "attr":
                # Bare dot line clears pending attributes for this depth
                if payload == "":
                    self.pending_attrs.pop(depth, None)
                    continue

                if ":" not in payload:
                    continue

                key, value = payload.split(":", 1)
                key, value = key.strip(), value.strip()

                if depth not in self.pending_attrs:
                    self.pending_attrs[depth] = {}
                self.pending_attrs[depth][key] = value

            elif token_type == "node":
                # 1. Unwind active ancestor stacks strictly down to parent depth (depth - 1)
                while len(self.node_stack) >= depth:
                    self.node_stack.pop()
                    self.node_attrs_stack.pop()

                # 2. Consume one-shot attributes declared directly for this depth
                own_attrs = self.pending_attrs.pop(depth, {})
                for d in [k for k in self.pending_attrs if k > depth]:
                    del self.pending_attrs[d]

                # 3. Inherit strictly from active ancestors + own consumed attributes
                effective_attrs: Dict[str, str] = {}
                for ancestor_attrs in self.node_attrs_stack:
                    effective_attrs.update(ancestor_attrs)
                effective_attrs.update(own_attrs)

                self.node_stack.append(payload)
                self.node_attrs_stack.append(effective_attrs)

                current_path = "/" + "/".join(self.node_stack)
                parent_path = (
                    "/" + "/".join(self.node_stack[:-1])
                    if len(self.node_stack) > 1
                    else None
                )

                self.nodes.append({
                    "id": payload,
                    "depth": depth,
                    "path": current_path,
                    "parent": parent_path,
                    "attributes": dict(effective_attrs),
                })

        return self.nodes


def slap_to_dict(slap_text: str, coerce: bool = True) -> Dict[str, Any]:
    """Deserializes a SLAP stream directly into a nested Python dictionary."""
    conv = _coerce_scalar if coerce else (lambda s: s)
    nodes = SLAPGatewayDecoder().parse_nodes(slap_text)

    roots: List[Dict[str, Any]] = []
    stack: List[Dict[str, Any]] = []

    for n in nodes:
        rec = {"n": n, "kids": []}
        while len(stack) >= n["depth"]:
            stack.pop()
        (stack[-1]["kids"] if stack else roots).append(rec)
        stack.append(rec)

    def build(rec: Dict[str, Any], parent_attrs: Dict[str, str]) -> Any:
        attrs, kids = rec["n"]["attributes"], rec["kids"]
        # Filter out attributes already inherited identically from the parent node
        own_attrs = {
            k: v for k, v in attrs.items() if parent_attrs.get(k) != v
        }

        if not kids and SCALAR_KEY in own_attrs:
            return conv(own_attrs[SCALAR_KEY])
        if kids and [k["n"]["id"] for k in kids] == [str(i) for i in range(len(kids))]:
            return [build(k, attrs) for k in kids]

        out = {k: conv(v) for k, v in own_attrs.items() if k != SCALAR_KEY}
        for k in kids:
            kid_id = k["n"]["id"]
            # Dissolve synthetic '_' parent grouping nodes back into flat siblings
            if kid_id.startswith("_") and kid_id != SCALAR_KEY and k["kids"]:
                for grandkid in k["kids"]:
                    # Pass parent's attrs (not the synthetic group's attrs) so children retain the group's attributes
                    out[grandkid["n"]["id"]] = build(grandkid, attrs)
            else:
                out[kid_id] = build(k, attrs)
        return out

    return {r["n"]["id"]: build(r, {}) for r in roots}


def slap_to_json(
    slap_text: str, indent: Optional[int] = 2, coerce: bool = True
) -> str:
    """Converts a SLAP stream into a JSON string."""
    data = slap_to_dict(slap_text, coerce=coerce)
    return json.dumps(data, indent=indent, ensure_ascii=False)


# ==============================================================================
# ENCODER: JSON -> SLAP (One-Shot Pre-Node Emission + Optional Hoist / Group)
# ==============================================================================


def _extract_common_attrs(
    children: Dict[str, Any], min_count: int = 2
) -> Dict[str, Any]:
    """Finds scalar key-value pairs shared identically across all dict children."""
    dict_kids = [v for v in children.values() if isinstance(v, dict)]
    if len(dict_kids) < min_count:
        return {}

    pair_counts: Counter[Tuple[str, str]] = Counter()
    raw_values: Dict[Tuple[str, str], Any] = {}

    for kid in dict_kids:
        for k, v in kid.items():
            if _is_scalar(v) and k != SCALAR_KEY:
                sig = (k, _format_scalar(v))
                pair_counts[sig] += 1
                raw_values[sig] = v

    shared: Dict[str, Any] = {}
    for sig, count in pair_counts.items():
        if count == len(dict_kids):
            shared[sig[0]] = raw_values[sig]
    return shared


def _emit_node(
    node_id: str,
    value: Any,
    depth: int,
    inherited: Dict[str, str],
    lines: List[str],
    hoist: bool,
    group: bool,
) -> None:
    """Recursively emits one-shot pre-node attributes followed by node header and children."""
    dot_prefix = "." * depth
    dash_prefix = "-" * depth
    safe_id = _sanitize_id(node_id)

    if _is_scalar(value):
        lines.append(f"{dot_prefix}{SCALAR_KEY}:{_format_scalar(value)}")
        lines.append(f"{dash_prefix}{safe_id}")
        return

    if isinstance(value, list):
        lines.append(f"{dash_prefix}{safe_id}")
        for idx, item in enumerate(value):
            _emit_node(str(idx), item, depth + 1, inherited, lines, hoist, group)
        return

    if isinstance(value, dict):
        own_scalars: Dict[str, Any] = {}
        child_branches: Dict[str, Any] = {}

        for k, v in value.items():
            if _is_scalar(v):
                own_scalars[k] = v
            else:
                child_branches[k] = v

        # Hoist common child attributes onto parent node if enabled
        if hoist and child_branches:
            hoisted = _extract_common_attrs(child_branches)
            for hk, hv in hoisted.items():
                if hk not in own_scalars:
                    own_scalars[hk] = hv

        # Emit only attributes that differ from inherited ancestor state
        next_inherited = dict(inherited)
        for k, v in own_scalars.items():
            formatted = _format_scalar(v)
            if inherited.get(k) != formatted:
                lines.append(f"{dot_prefix}{k}:{formatted}")
                next_inherited[k] = formatted

        lines.append(f"{dash_prefix}{safe_id}")

        # Group siblings sharing identical scalar signatures under a synthetic '_' parent
        if group and len(child_branches) >= 2:
            groups: Dict[Tuple[Tuple[str, str], ...], List[Tuple[str, Any]]] = {}
            ungrouped: List[Tuple[str, Any]] = []

            for ck, cv in child_branches.items():
                if isinstance(cv, dict):
                    sig_items = sorted(
                        (sk, _format_scalar(sv))
                        for sk, sv in cv.items()
                        if _is_scalar(sv)
                        and next_inherited.get(sk) != _format_scalar(sv)
                    )
                    if sig_items:
                        groups.setdefault(tuple(sig_items), []).append((ck, cv))
                    else:
                        ungrouped.append((ck, cv))
                else:
                    ungrouped.append((ck, cv))

            for sig, members in groups.items():
                if len(members) >= 2:
                    child_dot = "." * (depth + 1)
                    child_dash = "-" * (depth + 1)
                    group_inherited = dict(next_inherited)
                    for gk, gv in sig:
                        lines.append(f"{child_dot}{gk}:{gv}")
                        group_inherited[gk] = gv
                    synthetic_name = "_" + "_".join(gk for gk, _ in sig)
                    lines.append(f"{child_dash}{synthetic_name}")
                    for mk, mv in members:
                        _emit_node(
                            mk, mv, depth + 2, group_inherited, lines, hoist, group
                        )
                else:
                    for mk, mv in members:
                        _emit_node(
                            mk, mv, depth + 1, next_inherited, lines, hoist, group
                        )

            for uk, uv in ungrouped:
                _emit_node(uk, uv, depth + 1, next_inherited, lines, hoist, group)
        else:
            for ck, cv in child_branches.items():
                _emit_node(ck, cv, depth + 1, next_inherited, lines, hoist, group)


def dict_to_slap(
    data: Dict[str, Any], hoist: bool = False, group: bool = False
) -> str:
    """Serializes a Python dictionary into a deterministic SLAP stream."""
    if not isinstance(data, dict):
        raise ValueError("Top-level SLAP payload must be a JSON object / dict.")

    lines: List[str] = []
    for root_key, root_val in data.items():
        _emit_node(
            root_key,
            root_val,
            depth=1,
            inherited={},
            lines=lines,
            hoist=hoist,
            group=group,
        )
    return "\n".join(lines)


def json_to_slap(
    json_text: str, hoist: bool = False, group: bool = False
) -> str:
    """Converts a JSON string into a SLAP stream."""
    data = json.loads(json_text)
    return dict_to_slap(data, hoist=hoist, group=group)


# ==============================================================================
# CLI & ROUND-TRIP VERIFICATION
# ==============================================================================


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SLAP Gateway — Bidirectional JSON <-> SLAP converter"
    )
    parser.add_argument("input", nargs="?", help="Input file path (.json or .slap)")
    parser.add_argument("-o", "--output", help="Output file path")
    parser.add_argument(
        "--to-json", action="store_true", help="Decode SLAP stream to JSON"
    )
    parser.add_argument(
        "--hoist",
        action="store_true",
        help="Hoist shared child attributes onto parent nodes during JSON -> SLAP encoding",
    )
    parser.add_argument(
        "--group",
        action="store_true",
        help="Group siblings with identical attribute blocks under a synthetic '_' parent",
    )
    parser.add_argument(
        "--no-coerce",
        action="store_true",
        help="Keep scalar values as raw strings when decoding SLAP to JSON",
    )
    parser.add_argument(
        "--indent", type=int, default=2, help="JSON indentation level (default: 2)"
    )
    args = parser.parse_args()

    if not args.input:
        sample = {
            "cluster_alpha": {
                "zone": "eu_central",
                "security": "strict",
                "node_01": {"role": "worker", "status": "active"},
                "node_02": {"role": "worker", "status": "active"},
                "node_03": {"role": "backup"},
                "node_04": {},
            }
        }
        slap_plain = dict_to_slap(sample)
        slap_grouped = dict_to_slap(sample, group=True)
        assert slap_to_dict(slap_plain) == sample, "Plain roundtrip mismatch"
        assert slap_to_dict(slap_grouped) == sample, "Grouped roundtrip mismatch"

        print("=== PLAIN SLAP ===")
        print(slap_plain)
        print("\n=== GROUPED SLAP (--group) ===")
        print(slap_grouped)
        print("\n=== ROUNDTRIP VERIFIED (100% IDENTICAL) ===")
        print(json.dumps(slap_to_dict(slap_grouped), indent=2))
        return

    with open(args.input, "r", encoding="utf-8") as f:
        content = f.read()

    if args.to_json or args.input.endswith(".slap"):
        result = slap_to_json(content, indent=args.indent, coerce=not args.no_coerce)
    else:
        result = json_to_slap(content, hoist=args.hoist, group=args.group)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(result + "\n")
    else:
        print(result)


if __name__ == "__main__":
    main()
