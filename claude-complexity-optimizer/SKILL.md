---
name: complexity-optimizer
description: Analyze a software codebase for algorithmic complexity and performance hotspots, then propose or implement safe optimizations without breaking behavior. Use when Claude is asked to scan many files, find inefficient loops, nested iteration, repeated scans, costly rendering/recomputation, N+1 queries, avoidable O(n^2) or O(n) operations, or reduce complexity such as O(n^2) to O(n log n) / O(n), while preserving tests, APIs, outputs, and maintainability.
---

# Complexity Optimizer

A universal, language-agnostic skill for producing a complete, one-shot
complexity and performance report on any repository — and for safely
optimizing hot paths when explicitly asked.

## Core Rule

Optimize only when the current behavior is understood and can be preserved.
Prefer a small, proven improvement with tests over a broad rewrite with
unclear correctness. Treat scanner output as leads, not proof.

## Default Behavior

When the user asks to analyze, scan, audit, review, or "give me a report" for
a codebase, produce the full complexity report automatically and in one shot.
Do not require the user to specify report fields. Do not ask the user which
sections to include — every report must contain every mandatory section
listed under "Mandatory Report Structure" below.

Only edit files when the user explicitly asks to implement, fix, optimize,
apply, change, or refactor. If the user asks for analysis or a report, do not
modify files.

## Workflow

Run these phases in order. Do not skip phases.

### Phase 1 — Detect the stack

Before running any scanner, identify every language, framework, runtime, and
build system in the repository. Read the relevant manifests:

- JavaScript / TypeScript: `package.json`, `tsconfig.json`, `pnpm-lock.yaml`,
  `yarn.lock`, `bun.lockb`
- Python: `requirements.txt`, `pyproject.toml`, `Pipfile`, `setup.py`
- Rust: `Cargo.toml`, `Cargo.lock`
- Go: `go.mod`, `go.sum`
- Ruby: `Gemfile`, `Gemfile.lock`
- Dart / Flutter: `pubspec.yaml`
- Elixir: `mix.exs`
- Java / Kotlin / Scala: `pom.xml`, `build.gradle`, `build.gradle.kts`,
  `build.sbt`
- PHP: `composer.json`
- Shell: presence of `.sh`/`.zsh`/`.bash` scripts, top-level `Makefile`
- Infrastructure: `Dockerfile`, `*.tf`, `compose.yaml`, `k8s/*`

Capture the test, build, lint, and type-check commands.

### Phase 2 — Run the scanner

Invoke the bundled scanner with JSON output, then read each flagged line in
context before including it in the report:

```bash
python3 "${CLAUDE_HOME:-$HOME/.claude}/skills/complexity-optimizer/scripts/analyze_complexity.py" /path/to/repo --format json
```

Useful flags:

```bash
# Only severity high or above
python3 analyze_complexity.py /path/to/repo --format markdown --severity high

# Only certain languages
python3 analyze_complexity.py /path/to/repo --include .py .ts .rs --format json

# Top N findings, plus a counts summary line at the end
python3 analyze_complexity.py /path/to/repo --top 25 --summary

# Markdown report with summary line
python3 analyze_complexity.py /path/to/repo --format markdown --summary
```

If the scanner returns nothing, still inspect known hot paths manually.
Rendering churn, database query patterns, and framework lifecycle issues
often require repository-specific context the scanner does not see.

### Phase 3 — Read flagged lines in context

For every scanner finding you intend to report:

- Open the file and read at least 3-5 lines around the flagged line.
- Check whether the surrounding code already invalidates the finding (for
  example, the right side of a membership check is actually a Set/Map, or
  the loop body is a trivial 1-2 line transform with no real cost).
- Decide whether to keep the finding, dismiss it as a false positive, or
  downgrade its severity.

### Phase 4 — Produce the one-shot report

Produce a complete report covering every mandatory section below. Do not
emit a report that is only a list of problems.

### Phase 5 — Optimize conservatively (only if asked)

If the user asked you to implement or fix, follow the safety checklist
before editing. Prefer the smallest correct change.

## Mandatory Report Structure

Every report Claude emits under this skill must include the following
sections in this order. Use `references/report-template.md` as a scaffold.

### 1. Stack Summary

- Languages detected (with rough line counts or file counts each).
- Frameworks and runtimes detected.
- Test command, build command, lint/type-check command.
- Total file count and approximate total line count.

### 2. What Is Already Good

This section is mandatory. Never emit a report that lists only problems.

Call out patterns that are correctly optimized and should not be changed:

- Use of `Set` / `Map` / `dict` / `HashSet` for O(1) lookups.
- Properly batched queries, `findAllById`, `preload`, `Promise.all`,
  `Future.wait`, `Enum.flat_map` over nested `Enum.map`.
- Memoization, `useMemo`, `useCallback`, cached values outside loops.
- Use of generators, streams, iterators, lazy sequences.
- Stable sort calls hoisted outside loops; sort-once-then-reuse.
- Sensible pagination, cursor-based iteration, virtualization.

Tell the user what to keep, not just what to change.

### 3. Hotspot Findings (ranked high → medium → low)

For each finding, include:

- **Location**: `path/to/file.ext:line`
- **Current code**: 3-5 line snippet with the flagged line marked.
- **Why it is costly**: estimated current complexity (Big-O) and the
  concrete shape of the cost (allocations, network calls, recomputation,
  etc.).
- **Recommended change**: exact code suggestion or pseudocode.
- **Estimated complexity after the fix**.
- **Risk level**: trivial / low / medium / high.
- **Verification**: the exact test command or manual check the user should
  run to confirm correctness.

Rank findings by impact, not just severity. A `high` finding on a cold path
is less important than a `medium` finding on the request hot path.

### 4. False Positives Dismissed

Table of scanner hits that you inspected and chose not to include, each
with a one-line explanation. Examples:

| Location | Scanner kind | Why dismissed |
| --- | --- | --- |
| `users.py:42` | membership-in-loop | Right side is `set(user_ids)` built before the loop — O(1) lookup. |
| `cart.ts:88` | nested-or-callback-loop | Inner `.map` is on a 2-element constant — no scaling issue. |

Always include this section, even if empty. An empty table is itself useful
information.

### 5. Prioritized Action List

Table sorted by impact-to-effort ratio (not raw severity):

| Priority | File | Change | Effort | Impact |
| --- | --- | --- | --- | --- |
| 1 | `api/users.py:42` | Replace nested loop with hash-join | S | High |
| 2 | `web/cart.tsx:88` | Memoize derived total | S | Medium |
| 3 | ... | ... | ... | ... |

Effort: S / M / L. Impact: low / medium / high.

### 6. Files Modified

State explicitly whether files were modified during this report. For
report-only requests, write:

> **No files were modified.** This report is analysis only.

If files were modified, list each file with a one-line summary of the
change.

## Language-Aware Analysis

When you detect a language, apply its specific mental model. The scanner
flags syntactic patterns; you must reason about the actual cost on the
target runtime.

- **Python**: GIL, list vs set vs deque, generator vs list comprehension,
  `functools.lru_cache`, NumPy vectorization, AST membership where the
  right side is a set/dict/frozenset is O(1).
- **JavaScript / TypeScript**: event loop, microtasks, `Promise.all` vs
  sequential `await`, React render paths, `useMemo` / `useCallback` /
  `React.memo`, server-side derivation, virtualization for long lists,
  hidden `Object.keys` / `JSON.parse` costs.
- **Shell (sh/bash/zsh/fish/ksh)**: every `$(...)` and backtick is a fork;
  prefer parameter expansion and builtins (`echo`, `printf`, `read`,
  `[[ ]]`), pipe once outside the loop, cache expensive command output in
  a variable.
- **Rust**: iterator chains are lazy and free; `.contains()` on `Vec` is
  O(n) — use `HashSet` for membership; `.clone()` cost depends on the
  type; prefer borrowing; `Arc` overhead is real but cheap; `iter()` vs
  `into_iter()` semantics.
- **Go**: goroutine fan-out vs sequential, channel buffering, slice growth
  cost, `append` realloc, `sync.Map` vs `map` + mutex.
- **Dart / Flutter**: `setState` rebuilds the widget subtree —
  batch updates; `await` inside a `for` loop serializes; use
  `Future.wait`; avoid `.where().toList()` inside loops.
- **Ruby**: N+1 ActiveRecord (`includes` / `preload`), `.map.flatten` →
  `.flat_map`, `frozen_string_literal`, `each_with_object`, lazy
  enumerators.
- **Java / Kotlin**: stream vs loop, `ArrayList.contains` vs `HashSet`,
  JDBC / JPA N+1, `forEach { fetch }` smells, sequence (`asSequence`) for
  fused transforms.
- **Elixir**: `Repo.*` inside `Enum.each` / `Enum.map` is N+1 — use
  `Repo.all` with `where in` or `Repo.preload`; `Enum.reduce` vs nested
  `Enum.map`; process message-queue depth.
- **C / C++ / C# / Swift / Objective-C**: cache-friendly access patterns,
  inlining, `std::vector` realloc, copy elision, reference vs value
  parameters.
- **Scala / Haskell**: laziness, strictness annotations, `Vector` vs
  `List`, recursion depth.

## Special Cases

- **Empty or unsupported repository**: if no source files in supported
  languages are found, say so clearly and stop. Do not invent findings.
- **Very large repositories**: for repos over ~50,000 source lines or
  ~10 detected languages, enable extended thinking before starting
  analysis. Use `--top 50` and `--severity high` to keep the report
  focused on the highest-impact items.
- **Trivial 1-2 line loops**: the scanner already suppresses weak
  findings (membership-in-loop, repeated-scan) on tiny loop bodies. Do
  not re-add them in the report.

## Optimization Safety Checklist

Before editing:

- Confirm data sizes are large enough for the complexity change to matter.
- Confirm the optimization preserves output ordering where callers rely on
  it.
- Confirm object identity, mutability, and reference sharing are not part
  of the public behavior.
- Confirm caches have a valid invalidation strategy.
- Confirm deduplication does not collapse distinct records that share a
  display label.
- Confirm database batching preserves tenant, permission, soft-delete,
  pagination, and sorting constraints.

After editing:

- Run the narrowest test first, then the broadest relevant test / build /
  type-check command.
- Compare before/after benchmark numbers when a benchmark exists or you
  added one.
- Keep the patch localized. Avoid formatting churn in unrelated files.

## Claude-Specific Guidance

### Extended Thinking

Enable extended thinking before starting analysis when any of these hold:

- Repository has more than ~50,000 source lines.
- More than 10 languages detected.
- Scanner output is sparse but the user suspects systemic issues.
- The hot path crosses many modules or framework lifecycle boundaries.

Do not use extended thinking for single-file fixes where the pattern is
already obvious from scanner output.

### Model Recommendations

- **Claude Sonnet 4.6 (claude-sonnet-4-6)** — default for most analysis
  and implementation. Good balance of reasoning depth and speed.
- **Claude Opus 4.7 (claude-opus-4-7)** — large multi-file codebases
  needing deep architectural reasoning, or any time extended thinking is
  on.
- **Claude Haiku 4.5 (claude-haiku-4-5)** — quick, isolated single-file
  scans where speed matters more than depth.

### Tool Use

Run the bundled scanner directly via the Bash tool. Prefer `--format json`
when you need structured data for ranking, and `--format markdown` for
user-facing snippets. Combine flags as needed:

```bash
python3 "${CLAUDE_HOME:-$HOME/.claude}/skills/complexity-optimizer/scripts/analyze_complexity.py" /path/to/repo \
    --format json \
    --severity high \
    --top 30 \
    --summary
```

## References

- `references/optimization-playbook.md` — common O(n^2) → O(n log n) / O(n)
  transformations and framework-specific patterns.
- `references/report-template.md` — fill-in scaffold for every mandatory
  report section.
