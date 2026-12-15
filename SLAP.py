"""SLAP (Structural Line Algorithm Path) Reference Parser

Deterministic, single-pass O(N) parser and tree reconstructor.
Zero third-party dependencies.
"""

from __future__ import annotations

from pprint import pprint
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


class SLAPParser:
    """Deterministic, causal tree-state deserializer."""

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

                # 2. Consume one-shot attributes declared directly for this depth (and clear deeper stale pending)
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

                # 4. Commit immutable node record
                self.nodes.append({
                    "id": payload,
                    "depth": depth,
                    "path": current_path,
                    "parent": parent_path,
                    "attributes": dict(effective_attrs),
                })

        return self.nodes


def nodes_to_tree(nodes: List[Dict[str, Any]], coerce: bool = True) -> Dict[str, Any]:
    """Reconstructs nested dictionary and list hierarchies from node records."""
    conv = _coerce_scalar if coerce else (lambda s: s)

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
            if kid_id.startswith("_") and kid_id != SCALAR_KEY and k["kids"]:
                for grandkid in k["kids"]:
                    out[grandkid["n"]["id"]] = build(grandkid, attrs)
            else:
                out[kid_id] = build(k, attrs)
        return out

    return {r["n"]["id"]: build(r, {}) for r in roots}


def loads(slap_text: str, coerce: bool = True) -> Dict[str, Any]:
    """Standard entry point: Deserializes SLAP stream directly into a nested dict."""
    nodes = SLAPParser().parse_nodes(slap_text)
    return nodes_to_tree(nodes, coerce=coerce)


def parse_nodes(slap_text: str) -> List[Dict[str, Any]]:
    """Low-level inspection of immutable node records."""
    return SLAPParser().parse_nodes(slap_text)


if __name__ == "__main__":
    # Case 1: Vertical inheritance chain (--child_node -> ---grandchild_node)
    stream_chain = """
    .zone:eu_central
    -cluster_alpha
    ..role:worker
    ..status:active
    --node_01
    ---subnode_01
    --node_02
    """

    # Case 2: Shared parent group (--node_group -> ---node_01 / ---node_02)
    stream_group = """
    .zone:eu_central
    -cluster_alpha
    ..role:worker
    ..status:active
    --node_group
    ---node_01
    ---node_02
    """

    print("=== CASE 1: VERTICAL CHAIN ===")
    pprint(parse_nodes(stream_chain))

    print("\n=== CASE 2: SHARED PARENT GROUP ===")
    pprint(parse_nodes(stream_group))
    
