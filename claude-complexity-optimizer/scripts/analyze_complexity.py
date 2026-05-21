#!/usr/bin/env python3
"""Heuristic complexity hotspot scanner for mixed-language repositories.

Scans many programming languages for likely complexity hotspots: nested loops,
membership scans inside loops, repeated sorts, N+1 IO/queries, render-derived
work in UI components, and language-specific smells (shell subprocess-in-loop,
Rust .contains() on Vec, Dart setState/await in loops, Elixir N+1 Repo calls,
Kotlin forEach + fetch, etc.).

Output is intentionally a list of leads, not proof. Callers should read each
flagged line in context before acting on it.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Optional


DEFAULT_EXCLUDES = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "vendor",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "coverage",
    "__pycache__",
    ".venv",
    "venv",
    "target",
    ".turbo",
    ".gradle",
    ".idea",
    ".mvn",
    "Pods",
    "DerivedData",
    ".dart_tool",
    "_build",
    "deps",
}

# All extensions are stored lowercased; matched against path.suffix.lower().
TEXT_EXTENSIONS = {
    # Original coverage
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".java",
    ".go",
    ".rb",
    ".php",
    ".cs",
    ".cpp",
    ".cc",
    ".c",
    ".h",
    ".hpp",
    ".swift",
    # Shell
    ".sh",
    ".zsh",
    ".bash",
    ".fish",
    ".ksh",
    # Rust
    ".rs",
    # Kotlin
    ".kt",
    ".kts",
    # Scala
    ".scala",
    # Dart / Flutter
    ".dart",
    # Lua
    ".lua",
    # Perl
    ".pl",
    ".pm",
    # Elixir
    ".ex",
    ".exs",
    # Haskell
    ".hs",
    # R
    ".r",
    # MATLAB / Objective-C (.m is ambiguous; treated as MATLAB-ish loop scan)
    ".m",
    # Julia
    ".jl",
    # Terraform
    ".tf",
}

SHELL_EXTS = {".sh", ".zsh", ".bash", ".fish", ".ksh"}
RUST_EXTS = {".rs"}
KOTLIN_EXTS = {".kt", ".kts"}
SCALA_EXTS = {".scala"}
DART_EXTS = {".dart"}
ELIXIR_EXTS = {".ex", ".exs"}
JSX_EXTS = {".jsx", ".tsx", ".js", ".ts"}

LOOP_RE = re.compile(
    r"\b(for|while|forEach|map|filter|reduce|some|every)\b"
)
MEMBERSHIP_RE = re.compile(
    r"(\.includes\s*\(|\.indexOf\s*\(|\.find\s*\(|\.findIndex\s*\(|\bin_array\s*\(|\bcontains\s*\()"
)
# .find("...") is almost always a string substring search, not an array scan.
STRING_FIND_RE = re.compile(r"\.find\s*\(\s*['\"`]")
SORT_RE = re.compile(r"(\.sort\s*\(|\bsorted\s*\(|\bsort\s*\()")
QUERY_IN_LOOP_RE = re.compile(
    r"\b(fetch|axios\.|request\s*\(|query\s*\(|execute\s*\(|findMany\s*\(|findOne\s*\(|findUnique\s*\(|select\s*\(|where\s*\()\b",
    re.IGNORECASE,
)
RENDER_HINT_RE = re.compile(
    r"\b(function\s+[A-Z][A-Za-z0-9_]*|const\s+[A-Z][A-Za-z0-9_]*\s*=|export\s+default\s+function\s+[A-Z])"
)

# Identifier naming hints. Variables that read like sets, maps, dicts, or
# caches are strong signals that membership checks against them are O(1) and
# should be treated as informational rather than medium-severity hotspots.
# Handles both camelCase (`userSet`, `idMap`, `lookupCache`) and snake_case
# (`user_set`, `id_map`, `lookup_cache`) plus bare identifiers (`cache`, `index`).
_SET_LIKE_SUFFIXES = (
    "set",
    "map",
    "dict",
    "cache",
    "lookup",
    "index",
    "byid",
    "bykey",
    "byname",
    "table",
    "registry",
)


def is_set_like_name(name: str) -> bool:
    if not name:
        return False
    lower = name.lower()
    for suf in _SET_LIKE_SUFFIXES:
        if lower == suf:
            return True
        # snake_case: `<...>_set`, `<...>_map`, etc.
        if lower.endswith("_" + suf):
            return True
        # camelCase boundary: `userSet`, `idMap`, `lookupCache`.
        capped = suf[0].upper() + suf[1:]
        if name.endswith(capped) and len(name) > len(suf) and not name[-len(suf) - 1].isalpha():
            # capitalized suffix preceded by non-letter (digit/underscore) — set-like
            return True
        if name.endswith(capped) and len(name) > len(suf) and name[-len(suf) - 1].islower():
            # camelCase: `userSet` — set-like only when the preceding char is a lowercase letter
            return True
    return False


# Parallel-gather idioms: when these appear on a line, the surrounding `.map`
# / for-comprehension is producing futures to be awaited together, not a
# sequential loop. We suppress in-loop IO/await emissions on such lines.
PARALLEL_GATHER_RE = re.compile(
    r"\b(?:Promise\.all(?:Settled)?|Future\.wait|asyncio\.(?:gather|as_completed|wait)|"
    r"join_all|try_join_all|Task\.WhenAll)\s*\("
)

# Shell-specific: command substitution or expensive external command usage.
# `\$\((?!\()` excludes arithmetic expansion `$(( ... ))` which is not a subprocess.
SHELL_SUBPROCESS_RE = re.compile(
    r"(\$\((?!\()|`)"  # command substitution (but not arithmetic `$((`)
    r"|\b(grep|sed|awk|find|git|curl|wget|sort|uniq|cat|head|tail|cut|tr|xargs|ssh|scp|rsync|jq|kubectl|docker)\b"
)
SHELL_LOOP_OPEN_RE = re.compile(r"\b(for|while|until|select)\b[^#]*\bdo\b|\b(for|while|until|select)\b\s*$")
SHELL_LOOP_DONE_RE = re.compile(r"\bdone\b")

# Rust-specific.
RUST_CONTAINS_RE = re.compile(r"\.contains\s*\(")
RUST_CLONE_RE = re.compile(r"\.clone\s*\(\s*\)")

# Kotlin-specific.
KOTLIN_FILTER_MAP_RE = re.compile(r"\.filter\s*\{[^}]*\}\s*\.map\s*\{")
KOTLIN_FOREACH_FETCH_RE = re.compile(r"\.forEach\s*\{[^}]*\b(fetch|find|select|execute|query|get|load)\b")

# Dart-specific.
DART_SETSTATE_RE = re.compile(r"\bsetState\s*\(")
DART_AWAIT_RE = re.compile(r"\bawait\b")
DART_WHERE_TOLIST_RE = re.compile(r"\.where\s*\([^)]*\)\.toList\s*\(\)")

# Elixir-specific.
ELIXIR_REPO_RE = re.compile(r"\bRepo\.(get|get_by|all|one|insert|update|delete|preload)\b")
ELIXIR_ENUM_MAP_RE = re.compile(r"\bEnum\.(map|each|reduce|filter|sort)\b")

# "Weak" finding kinds: these alone are not enough to flag a trivial 1-2 line
# loop body. Language-specific findings (clone-in-loop, await-in-loop,
# setState-in-loop, Repo.* N+1, etc.) deliberately stay OUT of this set so the
# trivial-loop rule does not suppress targeted patterns.
WEAK_KINDS = {
    "membership-in-loop",
    "membership-in-loop-info",
}


@dataclass
class Finding:
    path: str
    line: int
    severity: str
    kind: str
    message: str
    suggestion: str


def iter_files(root: Path, excludes: set[str], include_exts: Optional[set[str]] = None) -> Iterable[Path]:
    allowed = TEXT_EXTENSIONS if not include_exts else (TEXT_EXTENSIONS & include_exts)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in excludes]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix.lower() in allowed:
                yield path


def read_text(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        try:
            text = path.read_text(encoding="latin-1")
        except Exception:
            return None
    except Exception:
        return None
    # Strip UTF-8 BOM if present so `ast.parse` and regex scans work uniformly.
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


def rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


# ─────────────────────────────────────────────────────────────────────────────
# Python AST scanner
# ─────────────────────────────────────────────────────────────────────────────


class PythonVisitor(ast.NodeVisitor):
    def __init__(self, path: Path, root: Path) -> None:
        self.path = path
        self.root = root
        self.loop_depth = 0
        self.findings: list[Finding] = []
        # Variable names known to refer to set/dict/frozenset values, so that
        # `x in known_set` inside a loop is correctly recognized as O(1).
        self.known_sets: set[str] = set()
        # Stack of loop body sizes so we can suppress weak findings from
        # trivial 1-2 line loops.
        self._loop_stack: list[dict] = []

    def add(self, node: ast.AST, severity: str, kind: str, message: str, suggestion: str) -> None:
        finding = Finding(
            rel(self.path, self.root),
            getattr(node, "lineno", 1),
            severity,
            kind,
            message,
            suggestion,
        )
        if self._loop_stack:
            frame = self._loop_stack[-1]
            frame["findings"].append(finding)
            if kind not in WEAK_KINDS:
                frame["has_strong"] = True
        else:
            self.findings.append(finding)

    # ── set/dict tracking ───────────────────────────────────────────────────

    def _is_set_or_dict_expr(self, value: ast.AST) -> bool:
        if isinstance(value, (ast.Set, ast.Dict, ast.SetComp, ast.DictComp)):
            return True
        if isinstance(value, ast.Call):
            name = call_name(value.func)
            if name in {"set", "dict", "frozenset", "defaultdict", "OrderedDict", "Counter"}:
                return True
        return False

    def visit_Assign(self, node: ast.Assign) -> None:
        if self._is_set_or_dict_expr(node.value):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.known_sets.add(target.id)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None and self._is_set_or_dict_expr(node.value):
            if isinstance(node.target, ast.Name):
                self.known_sets.add(node.target.id)
        # Type annotations themselves are also a strong hint.
        if isinstance(node.target, ast.Name) and node.annotation is not None:
            ann_src = ast.unparse(node.annotation) if hasattr(ast, "unparse") else ""
            if re.search(r"\b(set|dict|frozenset|Set|Dict|Mapping|FrozenSet|DefaultDict)\b", ann_src):
                self.known_sets.add(node.target.id)
        self.generic_visit(node)

    # ── loop tracking ───────────────────────────────────────────────────────

    def _loop_body_lines(self, node: ast.AST) -> int:
        # For/While have .body. Comprehensions don't — fall back to the
        # node's own line span as a proxy.
        body = getattr(node, "body", None)
        if body:
            first = getattr(body[0], "lineno", None)
            last = getattr(body[-1], "end_lineno", getattr(body[-1], "lineno", first))
            if first is not None and last is not None:
                return max(1, last - first + 1)
            return len(body)
        first = getattr(node, "lineno", None)
        last = getattr(node, "end_lineno", first)
        if first is None or last is None:
            return 1
        return max(1, last - first + 1)

    def visit_For(self, node: ast.For) -> None:
        # `for X in <iter>:` — the iter expression runs ONCE at the enclosing
        # depth (e.g. `for x in sorted(items):` is sort-once, not sort-in-loop).
        # Visit iter and target at the current depth, then bump depth for body.
        if self.loop_depth >= 1:
            self.add(
                node,
                "high",
                "nested-loop",
                "Nested loop may create O(n^2) or worse behavior.",
                "Check whether a map/set index, sort+two-pointer pass, grouping, or batching can replace the inner scan.",
            )
        self.visit(node.iter)
        self.visit(node.target)
        self._visit_body(node, node.body)
        # `for ... else:` orelse runs after the loop terminates — outside the loop.
        for stmt in node.orelse:
            self.visit(stmt)

    def visit_While(self, node: ast.While) -> None:
        # `while <cond>:` — the condition IS evaluated every iteration, so it
        # is genuinely inside the loop. Keep the legacy behavior of visiting
        # everything at depth+1.
        if self.loop_depth >= 1:
            self.add(
                node,
                "high",
                "nested-loop",
                "Nested loop may create O(n^2) or worse behavior.",
                "Check whether a map/set index, sort+two-pointer pass, grouping, or batching can replace the inner scan.",
            )
        self._visit_body(node, [node.test, *node.body])
        for stmt in node.orelse:
            self.visit(stmt)

    def _visit_body(self, node: ast.AST, body_nodes: list) -> None:
        """Run a list of AST nodes at loop_depth+1, with a frame on the stack."""
        self.loop_depth += 1
        frame = {"findings": [], "has_strong": False, "body_lines": self._loop_body_lines(node)}
        self._loop_stack.append(frame)
        for n in body_nodes:
            self.visit(n)
        self._loop_stack.pop()
        self.loop_depth -= 1
        # Flush this frame's findings, optionally suppressing weak findings for trivial loops.
        if frame["body_lines"] <= 2 and not frame["has_strong"]:
            kept = [f for f in frame["findings"] if f.kind not in WEAK_KINDS]
        else:
            kept = frame["findings"]
        if self._loop_stack:
            parent = self._loop_stack[-1]
            parent["findings"].extend(kept)
            if any(f.kind not in WEAK_KINDS for f in kept):
                parent["has_strong"] = True
        else:
            self.findings.extend(kept)

    def _visit_comp(self, node: ast.AST) -> None:
        """Visit a comprehension. The OUTERMOST generator's iter runs at the
        enclosing depth; everything else (other generators' iters, the if
        clauses, and the elt/key/value body) is at +1.
        """
        generators = getattr(node, "generators", [])
        if not generators:
            return
        # Outer iter at current depth (runs once when the comp is built).
        self.visit(generators[0].iter)
        # Everything else runs N times — bump depth.
        rest: list = [generators[0].target]
        for ifc in generators[0].ifs:
            rest.append(ifc)
        for g in generators[1:]:
            rest.append(g.iter)
            rest.append(g.target)
            rest.extend(g.ifs)
        # Element body
        if isinstance(node, ast.DictComp):
            rest.append(node.key)
            rest.append(node.value)
        else:
            rest.append(getattr(node, "elt"))
        self._visit_body(node, rest)

    def visit_Compare(self, node: ast.Compare) -> None:
        if self.loop_depth and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
            # Right side of the `in` comparison.
            comparator = node.comparators[0] if node.comparators else None
            # Skip when right side is a literal set/dict.
            if isinstance(comparator, (ast.Set, ast.Dict, ast.SetComp, ast.DictComp)):
                pass
            # Skip when right side names a known set/dict variable.
            elif isinstance(comparator, ast.Name) and comparator.id in self.known_sets:
                pass
            # Skip when right side names a *Set / *Map / *Dict / *Cache style
            # variable. These are universally O(1) lookups by convention.
            elif isinstance(comparator, ast.Name) and is_set_like_name(comparator.id):
                pass
            else:
                self.add(
                    node,
                    "medium",
                    "membership-in-loop",
                    "Membership check inside a loop can become O(n*m) when the right side is a list or computed sequence.",
                    "If semantics allow it, build a set or dict once before the loop.",
                )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = call_name(node.func)
        if self.loop_depth and name in {"sorted", "sort"}:
            self.add(
                node,
                "high",
                "sort-in-loop",
                "Sorting inside a loop is often avoidable repeated O(n log n) work.",
                "Sort once outside the loop, maintain a heap, or use binary search/insertion if intermediate ordering is required.",
            )
        if self.loop_depth and name in {"filter", "map"}:
            self.add(
                node,
                "medium",
                "repeated-scan",
                f"{name}() inside a loop may repeatedly scan a collection.",
                "Consider precomputing an index/grouping or combining passes.",
            )
        if self.loop_depth and name.lower() in {
            "fetch",
            "request",
            "query",
            "execute",
            "find_one",
            "find_many",
            "where",
        }:
            self.add(
                node,
                "high",
                "io-or-query-in-loop",
                "Potential database/API/file operation inside a loop.",
                "Look for N+1 behavior; batch or preload while preserving auth, filters, ordering, and error handling.",
            )
        self.generic_visit(node)

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self._visit_comp(node)

    def visit_SetComp(self, node: ast.SetComp) -> None:
        self._visit_comp(node)

    def visit_DictComp(self, node: ast.DictComp) -> None:
        self._visit_comp(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self._visit_comp(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        saved = self.loop_depth
        self.loop_depth = 0
        self.generic_visit(node)
        self.loop_depth = saved

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        saved = self.loop_depth
        self.loop_depth = 0
        self.generic_visit(node)
        self.loop_depth = saved


def call_name(func: ast.AST) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return ""


def scan_python(path: Path, root: Path, text: str) -> list[Finding]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        lineno = getattr(exc, "lineno", None) or 1
        return [
            Finding(
                rel(path, root),
                lineno,
                "info",
                "parse-error",
                "Python file could not be parsed; falling back to textual scanning only.",
                "Inspect manually if this file is on a hot path.",
            )
        ] + scan_text(path, root, text)
    visitor = PythonVisitor(path, root)
    visitor.visit(tree)
    return visitor.findings


# ─────────────────────────────────────────────────────────────────────────────
# Shell scanner (explicit do/done tracking)
# ─────────────────────────────────────────────────────────────────────────────


def scan_shell(path: Path, root: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    lines = text.splitlines()
    # Track loop depth via explicit `do`/`done` (and `for/while/until/select` openings).
    loop_depth = 0
    loop_frames: list[dict] = []

    def push_loop(start_line: int) -> None:
        nonlocal loop_depth
        loop_depth += 1
        loop_frames.append({"start": start_line, "findings": [], "body_lines": 0, "has_strong": False})

    def pop_loop() -> None:
        nonlocal loop_depth
        if not loop_frames:
            return
        frame = loop_frames.pop()
        loop_depth -= 1
        if frame["body_lines"] <= 2 and not frame["has_strong"]:
            kept = [f for f in frame["findings"] if f.kind not in WEAK_KINDS]
        else:
            kept = frame["findings"]
        if loop_frames:
            parent = loop_frames[-1]
            parent["findings"].extend(kept)
            if any(f.kind not in WEAK_KINDS for f in kept):
                parent["has_strong"] = True
        else:
            findings.extend(kept)

    def emit(line_no: int, severity: str, kind: str, message: str, suggestion: str) -> None:
        f = Finding(rel(path, root), line_no, severity, kind, message, suggestion)
        if loop_frames:
            frame = loop_frames[-1]
            frame["findings"].append(f)
            if kind not in WEAK_KINDS:
                frame["has_strong"] = True
        else:
            findings.append(f)

    for idx, raw_line in enumerate(lines, start=1):
        line = raw_line.split("#", 1)[0]  # strip shell comments
        stripped = line.strip()
        if not stripped:
            continue

        if loop_frames:
            loop_frames[-1]["body_lines"] += 1

        # Detect loop openings. Either `for/while/until/select ...; do` on one
        # line, or those keywords with `do` on a following line.
        opened_here = False
        if re.search(r"\b(for|while|until|select)\b", stripped):
            # The opening may share the line with `do`, or `do` may be on the next line.
            if loop_depth >= 1:
                emit(
                    idx,
                    "high",
                    "nested-or-callback-loop",
                    "Nested shell loop may create O(n*m) or worse behavior.",
                    "Cache intermediate results, restructure into a single pass, or move work outside the loop.",
                )
            push_loop(idx)
            opened_here = True

        # Subprocess inside a shell loop is the classic O(n * fork) anti-pattern.
        if loop_depth and not opened_here and SHELL_SUBPROCESS_RE.search(stripped):
            emit(
                idx,
                "high",
                "subprocess-in-loop",
                "External command or command substitution invoked inside a shell loop.",
                "Cache the result in a variable outside the loop, or pipe once into the loop (`while read line; do ...; done < <(...)`).",
            )

        # `done` closes the most recently opened loop.
        if SHELL_LOOP_DONE_RE.search(stripped) and loop_depth > 0:
            pop_loop()

    # Flush any unbalanced frames (script ended mid-loop).
    while loop_frames:
        pop_loop()

    return findings


# ─────────────────────────────────────────────────────────────────────────────
# Generic text scanner with language-aware extensions
# ─────────────────────────────────────────────────────────────────────────────


def scan_text(path: Path, root: Path, text: str) -> list[Finding]:
    suffix = path.suffix.lower()
    findings: list[Finding] = []
    lines = text.splitlines()
    # Each loop frame: {"indent": int, "line": int, "body_lines": int, "findings": [...], "has_strong": bool}
    loop_stack: list[dict] = []
    function_component_ranges = component_ranges(lines) if suffix in JSX_EXTS else set()

    # Track simple variable assignments to set/map-like values so JS/TS / Java /
    # Kotlin code that uses `lookupSet.has(x)` style checks is not over-flagged.
    # Catches several common forms:
    #   const xs = new Set();             (JS/TS local)
    #   let xs: Set<number> = new Set();  (TS annotated local)
    #   private xs = new Map<...>();      (TS / Kotlin class field)
    #   val xs = HashSet<Int>()           (Kotlin)
    #   Set<Integer> xs = new HashSet<>(); (Java)
    set_like_locals: set[str] = set()
    assign_set_re = re.compile(
        r"(?:(?:const|let|var|val|public|private|protected|static|final)\s+)+"
        r"([A-Za-z_][A-Za-z0-9_]*)"
        r"(?:\s*:\s*[^=;]+?)?"  # optional type annotation
        r"\s*=\s*"
        r"(?:new\s+)?"
        r"(?:Set|Map|WeakSet|WeakMap|HashSet|HashMap|TreeSet|TreeMap|LinkedHashSet|LinkedHashMap|ConcurrentHashMap|frozenset|defaultdict|OrderedDict|Counter)\b"
    )

    def emit(line_no: int, severity: str, kind: str, message: str, suggestion: str) -> None:
        f = Finding(rel(path, root), line_no, severity, kind, message, suggestion)
        if loop_stack:
            frame = loop_stack[-1]
            frame["findings"].append(f)
            if kind not in WEAK_KINDS:
                frame["has_strong"] = True
        else:
            findings.append(f)

    def pop_until(min_indent: int) -> None:
        # Close any loop frames whose indent is >= min_indent. Use min_indent
        # equal to the current line's indent so that a sibling statement at
        # the same indent as a previously-opened "for/forEach/map" closes that
        # frame (chained array methods are sibling statements, not nested).
        while loop_stack and loop_stack[-1]["indent"] >= min_indent:
            frame = loop_stack.pop()
            if frame["body_lines"] <= 2 and not frame["has_strong"]:
                kept = [f for f in frame["findings"] if f.kind not in WEAK_KINDS]
            else:
                kept = frame["findings"]
            if loop_stack:
                parent = loop_stack[-1]
                parent["findings"].extend(kept)
                if any(f.kind not in WEAK_KINDS for f in kept):
                    parent["has_strong"] = True
            else:
                findings.extend(kept)

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "#", "*", "--", "%")):
            continue
        expanded = line.expandtabs(4)
        indent = len(expanded) - len(expanded.lstrip())
        # Close frames at or shallower than this line's indent (sibling/dedent).
        pop_until(indent)

        # Detect set/map-like local declarations (JS/TS family).
        m = assign_set_re.search(stripped)
        if m:
            set_like_locals.add(m.group(1))

        in_loop_before = bool(loop_stack)
        # Count this line as body of the enclosing loop (if any). The
        # loop-keyword line itself is body of any outer loop, but not of
        # its own newly-opened frame.
        if in_loop_before:
            loop_stack[-1]["body_lines"] += 1

        # Parallel-gather lines (`Promise.all(items.map(...))`,
        # `Future.wait(items.map(...))`, `asyncio.gather(*[... for x in items])`)
        # are the correct idiom, not the anti-pattern. Don't open a new loop
        # frame for the embedded `.map`/comprehension, and don't emit
        # in-loop IO/await findings for the line itself.
        gather_line = bool(PARALLEL_GATHER_RE.search(stripped))

        if LOOP_RE.search(stripped) and not gather_line:
            if in_loop_before:
                emit(
                    idx,
                    "high",
                    "nested-or-callback-loop",
                    "Loop or array iteration appears inside another loop/callback.",
                    "Check whether indexing, grouping, batching, or a single-pass algorithm can remove repeated scans.",
                )
            loop_stack.append({"indent": indent, "line": idx, "body_lines": 0, "findings": [], "has_strong": False})

        # All subsequent checks ask "are we inside a loop now?" — using the
        # post-push state matches the historical behavior (e.g. `for x in arr.sort()`
        # flags the sort on the same line).
        in_loop = bool(loop_stack)

        # Membership-in-loop: try to suppress obvious false positives.
        # `gather_line` suppresses all in-loop emissions for this single line.
        if in_loop and not gather_line and MEMBERSHIP_RE.search(stripped):
            # .find("literal") is a string substring search, not array.find(callback).
            if STRING_FIND_RE.search(stripped):
                pass
            else:
                # Downgrade to "info" when the receiver looks set-like by name
                # (e.g. `userSet.has(...)`, `idMap.includes(...)`,
                # `valueCache.find(...)`).
                receiver = _membership_receiver(stripped)
                downgrade = False
                if receiver and is_set_like_name(receiver):
                    downgrade = True
                if receiver and receiver in set_like_locals:
                    downgrade = True
                if downgrade:
                    emit(
                        idx,
                        "info",
                        "membership-in-loop-info",
                        "Membership check inside a loop, but the receiver appears to be a set/map-like structure (O(1) lookup).",
                        "Verify the receiver is actually a Set/Map; if so, no change needed.",
                    )
                else:
                    emit(
                        idx,
                        "medium",
                        "membership-in-loop",
                        "Membership/search operation appears inside iterative code.",
                        "Consider a Set/Map or precomputed lookup if equality and ordering semantics allow it.",
                    )

        if in_loop and not gather_line and SORT_RE.search(stripped):
            emit(
                idx,
                "high",
                "sort-in-loop",
                "Sort appears inside iterative code.",
                "Move sorting out of the loop or use a heap/binary-search strategy if intermediate order is needed.",
            )

        if in_loop and not gather_line and QUERY_IN_LOOP_RE.search(stripped):
            emit(
                idx,
                "high",
                "io-or-query-in-loop",
                "Potential database/API/file operation inside a loop.",
                "Look for N+1 behavior; batch or preload while preserving auth, filters, ordering, and error handling.",
            )

        # Language-specific patterns inside a loop.
        if in_loop and not gather_line:
            _emit_language_specific(suffix, idx, stripped, emit)

        # Render-derived work (JSX/TSX) flagged regardless of loop nesting,
        # because the render path itself is the implicit loop.
        if idx in function_component_ranges and any(token in stripped for token in [".filter(", ".map(", ".sort(", ".reduce("]):
            emit(
                idx,
                "medium",
                "render-derived-work",
                "Collection transform appears in a likely UI component render path.",
                "For large collections, consider memoized selectors, server-side derivation, or virtualization.",
            )

    # Flush remaining open frames (sentinel below any possible indent).
    pop_until(-(10**9))

    return findings


def _membership_receiver(stripped: str) -> Optional[str]:
    """Return the identifier on the left of a `.includes(`/`.has(`/`.find(`
    style call so the caller can decide whether it looks set-like by name.
    """
    m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*\.(includes|indexOf|find|findIndex|contains|has)\s*\(", stripped)
    return m.group(1) if m else None


def _emit_language_specific(suffix: str, line_no: int, stripped: str, emit) -> None:
    """Language-specific patterns that are only meaningful inside a loop."""
    if suffix in RUST_EXTS:
        if RUST_CONTAINS_RE.search(stripped):
            emit(
                line_no,
                "high",
                "membership-in-loop",
                "Vec::contains inside a loop is O(n) per call; the whole loop is O(n*m).",
                "Build a HashSet (or BTreeSet for ordered keys) once before the loop and call .contains on it.",
            )
        if RUST_CLONE_RE.search(stripped):
            emit(
                line_no,
                "medium",
                "repeated-scan",
                ".clone() inside a loop can be a hidden allocation/copy cost on large types.",
                "Borrow with & instead, move ownership, or use Arc/Rc when sharing across iterations.",
            )
    elif suffix in KOTLIN_EXTS:
        if KOTLIN_FILTER_MAP_RE.search(stripped):
            emit(
                line_no,
                "medium",
                "repeated-scan",
                ".filter { }.map { } chain inside a loop walks the source collection twice per iteration.",
                "Use asSequence() to fuse the passes, or precompute the transformed collection outside the loop.",
            )
        if KOTLIN_FOREACH_FETCH_RE.search(stripped):
            emit(
                line_no,
                "high",
                "io-or-query-in-loop",
                "forEach { fetch/find/query/... } looks like an N+1 access pattern.",
                "Batch the lookups into a single bulk call (e.g. JPA findAllById, JDBC IN (?, ?, ...)).",
            )
    elif suffix in DART_EXTS:
        if DART_SETSTATE_RE.search(stripped):
            emit(
                line_no,
                "high",
                "render-derived-work",
                "setState() invoked inside a loop triggers redundant widget rebuilds.",
                "Accumulate state changes and call setState once after the loop, or use a single update with batched data.",
            )
        if DART_AWAIT_RE.search(stripped):
            emit(
                line_no,
                "medium",
                "io-or-query-in-loop",
                "await inside a for/while loop serializes each iteration.",
                "If the iterations are independent, gather the Futures and await Future.wait([...]).",
            )
        if DART_WHERE_TOLIST_RE.search(stripped):
            emit(
                line_no,
                "medium",
                "repeated-scan",
                ".where(...).toList() inside a loop walks the source collection on every iteration.",
                "Precompute the filtered list outside the loop, or fuse passes with a single pass over the data.",
            )
    elif suffix in ELIXIR_EXTS:
        if ELIXIR_ENUM_MAP_RE.search(stripped):
            # The outer LOOP_RE already caught the enclosing Enum.* / for.
            emit(
                line_no,
                "high",
                "nested-or-callback-loop",
                "Enum.* inside an enclosing Enum.* / comprehension is an O(n*m) traversal.",
                "Use Enum.flat_map, Enum.reduce with an accumulator, or a single comprehension with multiple generators.",
            )
        if ELIXIR_REPO_RE.search(stripped):
            emit(
                line_no,
                "high",
                "io-or-query-in-loop",
                "Repo.<query> inside Enum.each / Enum.map is a classic N+1 query pattern.",
                "Use Repo.all with a single query and IN clause, or Repo.preload to load associations in one round-trip.",
            )


def component_ranges(lines: list[str]) -> set[int]:
    interesting: set[int] = set()
    brace_balance = 0
    in_component = False
    component_start = 0
    opened = False

    for idx, line in enumerate(lines, start=1):
        if RENDER_HINT_RE.search(line) and not in_component:
            in_component = True
            brace_balance = 0
            component_start = idx
            opened = False
        if in_component:
            interesting.add(idx)
            code_part = re.sub(r"//.*$", "", line)  # strip line comments before counting braces
            brace_balance += code_part.count("{") - code_part.count("}")
            if brace_balance > 0:
                opened = True
            if opened and brace_balance <= 0 and "}" in code_part:
                in_component = False
            elif idx > component_start + 200:  # safety cutoff for very large or brace-less components
                in_component = False
    return interesting


def dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple[str, int, str]] = set()
    result: list[Finding] = []
    for finding in findings:
        key = (finding.path, finding.line, finding.kind)
        if key not in seen:
            seen.add(key)
            result.append(finding)
    return result


SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def severity_rank(finding: Finding) -> tuple[int, str, int]:
    return (SEVERITY_ORDER.get(finding.severity, 3), finding.path, finding.line)


def render_markdown(findings: list[Finding], summary: bool = False, total_files: int = 0) -> str:
    if not findings:
        out = "No obvious complexity hotspots found by heuristic scanning.\n"
        if summary:
            out += f"\n_Summary: 0 high, 0 medium, 0 low findings across {total_files} files._\n"
        return out
    lines = ["# Complexity Hotspots", ""]
    for finding in findings:
        lines.extend(
            [
                f"## {finding.severity.upper()} {finding.kind}",
                f"- Location: `{finding.path}:{finding.line}`",
                f"- Finding: {finding.message}",
                f"- Suggestion: {finding.suggestion}",
                "",
            ]
        )
    if summary:
        counts = {"high": 0, "medium": 0, "low": 0, "info": 0}
        for f in findings:
            counts[f.severity] = counts.get(f.severity, 0) + 1
        lines.append(
            f"_Summary: {counts['high']} high, {counts['medium']} medium, "
            f"{counts['low']} low findings across {total_files} files._"
        )
        lines.append("")
    return "\n".join(lines)


def parse_include_args(values: list[str]) -> set[str]:
    """Normalize --include values into a set of lowercase suffixes like ".py"."""
    result: set[str] = set()
    for v in values:
        for token in v.split():
            token = token.strip().lower()
            if not token:
                continue
            if not token.startswith("."):
                token = "." + token
            result.add(token)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan a repository for likely complexity hotspots.")
    parser.add_argument("root", nargs="?", default=".", help="Repository or directory to scan.")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--exclude", action="append", default=[], help="Additional directory name to exclude.")
    parser.add_argument("--max-findings", type=int, default=80, help="Maximum findings to report (default 80).")
    parser.add_argument(
        "--severity",
        choices=["high", "medium", "low", "info"],
        default=None,
        help="Show only findings at or above this severity level.",
    )
    parser.add_argument(
        "--include",
        action="append",
        default=[],
        help="Only scan files with these extensions (repeatable or space-separated, e.g. --include .py .ts).",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Append a one-line summary of finding counts to the output.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=None,
        help="Show only the top N findings by severity (overrides --max-findings if smaller).",
    )
    args = parser.parse_args()

    root = Path(args.root).resolve()
    if not root.exists():
        print(f"error: path does not exist: {root}", file=sys.stderr)
        return 2
    excludes = DEFAULT_EXCLUDES | set(args.exclude)
    include_exts = parse_include_args(args.include) if args.include else None
    findings: list[Finding] = []
    scanned_files = 0

    # Support scanning a single file in addition to a directory.
    if root.is_file():
        single_root = root.parent
        files_iter: Iterable[Path] = (
            [root] if root.suffix.lower() in TEXT_EXTENSIONS else []
        )
        if include_exts and root.suffix.lower() not in include_exts:
            files_iter = []
    else:
        single_root = root
        files_iter = iter_files(root, excludes, include_exts)

    for path in files_iter:
        text = read_text(path)
        if text is None:
            continue
        scanned_files += 1
        suffix = path.suffix.lower()
        if suffix == ".py":
            findings.extend(scan_python(path, single_root, text))
        elif suffix in SHELL_EXTS:
            findings.extend(scan_shell(path, single_root, text))
        else:
            findings.extend(scan_text(path, single_root, text))

    # Severity filter
    if args.severity:
        threshold = SEVERITY_ORDER[args.severity]
        findings = [f for f in findings if SEVERITY_ORDER.get(f.severity, 3) <= threshold]

    findings = sorted(dedupe(findings), key=severity_rank)
    limit = args.top if args.top is not None else args.max_findings
    findings = findings[:limit]

    if args.format == "json":
        print(json.dumps([asdict(f) for f in findings], indent=2))
        if args.summary:
            counts = {"high": 0, "medium": 0, "low": 0, "info": 0}
            for f in findings:
                counts[f.severity] = counts.get(f.severity, 0) + 1
            # Emit the summary on stderr so stdout remains valid JSON for
            # callers that pipe into `jq` or JSON.parse.
            print(
                f"summary: {counts['high']} high, {counts['medium']} medium, "
                f"{counts['low']} low findings across {scanned_files} files.",
                file=sys.stderr,
            )
    else:
        print(render_markdown(findings, summary=args.summary, total_files=scanned_files))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
