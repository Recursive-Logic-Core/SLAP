<div align="center">

![SLAP Banner](SLAP.jpg)

# S.L.A.P.

### Installation
Install via PyPI:

```bash
pip install slap-protocol
```

### Quickstart
```python
import slap_gateway
from SLAP import loads, parse_nodes

# Encode JSON to SLAP
slap_stream = slap_gateway.json_to_slap('{"cluster": {"node": 1}}')

# Parse SLAP back to JSON
json_data = slap_gateway.slap_to_json(slap_stream)

# Or deserialize directly into a Python dict
tree = loads(slap_stream)
```

### Structural Line Algorithm Path

**Deterministic, low-token context serialization and tree-state protocol.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Format: SLAP](https://img.shields.io/badge/Protocol-SLAP--1.0-brightgreen.svg)]()
[![Architecture: Zero--Overhead](https://img.shields.io/badge/Architecture-Deterministic-purple.svg)]()

</div>

> **Deterministic Protocol Specification (Revised & Simplified)**  
> Designed and specified by Architect M.M.M. The protocol has been refined and simplified to a uniform **one-shot pre-node binding and strict ancestor-tree inheritance** model, eliminating special-case register resets and sibling state bleed across all depth levels. Python code provided as a standalone reference implementation artifact.
>
> **Operational Scope: Where SLAP Operates**  
> **SLAP is not a persistent storage engine or a replacement for binary transport protocols (such as Protocol Buffers or CBOR).**  
> It operates as an ephemeral, text-based micro-serialization gateway directly at the **compute and ingestion boundary of Large Language Models**. It transforms heavyweight, bracket-laden payloads into deterministic, token-efficient streams prior to inference without requiring any alterations to existing backend infrastructure (JSON/SQL).

---

## Abstract

Modern data serialization formats (JSON, YAML, XML) carry massive historical ballast: redundant quotation marks, nested closing brackets, fragile indentation rules, and zero native support for state inheritance. When injected into LLM context windows, this syntax overhead directly consumes valuable token budget and working memory.

**SLAP (Structural Line Algorithm Path)** is an ultra-minimalist, line-deterministic protocol designed for pure context efficiency. It maps hierarchical tree topologies and cascading context inheritance using single-character prefix vectors. No brackets, no commas, no syntax noise.

---

## Core Principles

1. **Zero Syntax Overhead:** Only semantic data and explicit prefix markers exist. Structural depth is declared strictly at index `0` of each line.
2. **Deterministic Single-Pass Parsing (O(N)):** Evaluated strictly line-by-line using a lightweight finite-state machine. No lookaheads, no backtrack buffers, and no recursion overhead.
3. **One-Shot Pre-Node Binding & Tree Inheritance:** Attributes declared at depth $N$ bind exclusively to the single next node declared at depth $N$ and are consumed immediately upon attachment. Descendant nodes ($N+1, N+2, \dots$) inherit strictly along the active ancestor tree path, removing sibling bleed and register-reset edge cases.
4. **Visual Depth Indexing & Strict Identifiers:** Eliminates ambiguous whitespace within identifiers (using `_`), making structural misalignment immediately visible.
5. **Drop-in In-Memory Gateway:** Persistence layers remain standard (JSON/SQL). SLAP operates strictly in-memory prior to model ingestion to eliminate token bloat.

---

## Structural Determinism vs. JSON Fallibility

Comparing prefix-based hierarchies to bracketed formats often introduces false equivalencies regarding syntax errors. In practice, SLAP enforces significantly higher structural visibility and a narrow error surface area than JSON:

- **Elimination of Invisible Structural Drift:**  
  In JSON, a misplaced closing bracket `}` silently shifts an entire branch into an incorrect parent scope while remaining 100% syntactically valid. The parser accepts it, introducing silent logical corruption that is difficult to locate across large files. In SLAP, depth is declared explicitly at index `0` of each line (`-`, `--`, `---`). Hierarchy is visually auditable at a glance.
- **Strict Whitespace Boundaries:**  
  By disallowing ambiguous whitespace within identifiers, malformed tokens and indentation slips stand out immediately. There are no trailing-comma syntax aborts, no unescaped quote errors, and no dangling delimiter states.
- **Symmetrical Structural Responsibility:**  
  No serialization format can correct an author who misunderstands their own data hierarchy. If an element is declared under the wrong parent node, both JSON and SLAP will faithfully parse that relationship. However, SLAP guarantees that this hierarchy is transmitted with **zero bracket-closure failure vectors** and **minimal token overhead** during automated state transitions.

---

## Syntax Specification

### 1. Entities & Objects (`-`, `--`, `---`)
- `-` declares a root entity (depth 1).
- Each additional `-` increases the hierarchical depth level ($N+1$).
- Node identifiers use underscores for separation (`cluster_alpha`, `node_01`).

### 2. Attributes & States (`.`, `..`, `...`)
- **One-Shot Pre-Node Binding:** The dot count strictly targets that specific hierarchical depth (`.` = Depth 1, `..` = Depth 2, etc.). Consecutive attributes declared at depth $N$ accumulate into a pending block and attach **exclusively to the single next node** declared at depth $N$.
- **Immediate Consumption (Zero Sibling Bleed):** Once the target node at depth $N$ is parsed, its pending attribute buffer is immediately cleared. Subsequent sibling nodes at depth $N$ start clean with zero inherited sibling state unless preceded by their own explicit attribute block.
- **Strict Ancestor Tree Inheritance & Sibling Preservation:** Child nodes ($N+1, N+2, \dots$) automatically inherit the effective attributes of their active parent and ancestor nodes. To share attributes across multiple sibling nodes without turning siblings into parent-child chains, group those siblings under a synthetic parent node prefixed with `_` followed by the shared attribute keys (`--_role_status`).
- **Pending Buffer Clear (Empty Dot Line):** A bare dot line matching depth $N$ (e.g. `..`) clears any unconsumed pending attributes staged for depth $N$.

### 3. Delimiters, Scoping & Parser Contracts
- **Key-Value Splitting:** Parsers evaluate key-value pairs strictly on the first occurrence of `:`. Subsequent colons are preserved as literal string content, natively supporting timestamps, URLs, and encoded values without escape characters.
- **Uniform Depth Invariant (No Special Cases):** Every depth level ($1 \dots N$) obeys the exact same one-shot consumption and ancestor-stack inheritance rule. Unwinding the node stack to depth $N$ automatically discards all deeper ancestor states and any unconsumed deeper pending attributes.
- **Execution-Order Invariant:** SLAP is an execution-ordered stream, not an unordered associative map. Line order carries semantic causality and is an intentional architectural invariant.

---

## Orthogonal Simplicity & Edge-Case Topologies

SLAP deliberately rejects syntax bloat for exotic edge cases, adhering strictly to single-character prefixes and downstream causality:

- **No Specialized Syntax for Corner Cases:**  
  Complex, disjoint, or shared state requirements do not require new syntax operators. Shared attributes across siblings are mapped using standard tree hierarchy (placing siblings under a shared parent node).
  
- **Graceful Structural Redundancy:**  
  Because attributes are consumed one-shot per node and never bleed across siblings, state isolation requires zero reset markers. Even when repeating localized attributes on independent siblings, SLAP's character payload and token density remain substantially lower than equivalent multi-level JSON/YAML envelopes.

- **Invariant Parser Contract:**  
  The reference engine (`SLAP.py`) evaluates strictly line-by-line in a single pass (O(N)). It requires zero lookahead buffers and does not negotiate data validity. Whether a tree is hyper-compressed or structurally explicit, the parsing behavior remains entirely deterministic.

### Sharing Attributes Across Siblings (`_` Grouping)
When multiple siblings share identical attributes, they stay at the same hierarchical depth under a synthetic `_`-prefixed carrier node derived from the attribute keys:

```text
.zone:eu_central
-cluster_alpha
..role:worker
..status:active
--_role_status
---node_01
---node_02
..role:backup
--node_03
```

- `node_01` and `node_02` remain siblings at depth 3 and both inherit `zone: eu_central`, `role: worker`, and `status: active`.
- During JSON reconstruction (`loads()` or `slap_to_json()`), synthetic `_`-prefixed carrier nodes automatically dissolve back into flat sibling objects under `cluster_alpha`.

---

## Protocol Comparison

### SLAP Representation (In-Memory Prompt Stream)
```text
.zone:eu_central
.security:strict
-cluster_alpha
..role:backup
--node_01
..maintenance:true
--node_02
..role:worker
--node_03
--node_04
```

### Compact JSON Representation (Equivalent Logical Tree)
```json
{"cluster_alpha":{"zone":"eu_central","security":"strict","node_01":{"role":"backup"},"node_02":{"maintenance":true},"node_03":{"role":"worker"},"node_04":{}}}
```

*Architectural Result: Compared against compact JSON, YAML, and TOON on identical hierarchical payloads, SLAP strips away structural delimiters (`{}`, `[]`, `""`, `,`), removes bracket-closure failure vectors, and remains deterministically parseable in a single O(N) pass—with optional sibling hoisting (`hoist=True`) and grouping (`group=True`) when identical attribute blocks repeat across nodes.*

---

## Reference Implementation & Gateway

For standalone / zero-install usage directly from the repository files (without installing via PyPI), the ecosystem provides two zero-dependency modules:

### 1. Standalone Core Parser (`SLAP.py`)
A minimal, lightweight reference engine for direct node extraction and AST building:

```python
from SLAP import parse_nodes, loads

raw_slap_data = """
.status:active
-alpha
..role:worker
--beta
..maintenance:true
--gamma
..role:standby
--delta
--epsilon
"""

# Extract flat node records
nodes = parse_nodes(raw_slap_data)
for node in nodes:
    print(f"Path: {node['path']} | Attributes: {node['attributes']}")

# Or deserialize directly into a Python dictionary
tree = loads(raw_slap_data)
```

### 2. Bidirectional JSON Gateway (`slap_gateway.py`)
For systems engineering, CI/CD pipelines, and runtime serialization between standard JSON payloads and SLAP streams:

```python
from slap_gateway import json_to_slap, slap_to_json

# Convert JSON payload to token-optimized SLAP stream
slap_stream = json_to_slap(json_string)

# Convert SLAP stream back to standardized JSON
restored_json = slap_to_json(slap_stream, indent=2, coerce=True)
```

Admins and DevOps can also run `slap_gateway.py` directly from the command line:

```bash
python slap_gateway.py config.json -o config.slap
python slap_gateway.py config.json --hoist --group -o config.slap
python slap_gateway.py --to-json telemetry.slap -o telemetry.json
```

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Contact & Architecture Core
Developed and maintained by **Architect M.M.M.**  
Direct contact: `arch_mmm@proton.me`
