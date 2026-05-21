# Complexity Report — Scaffold

Use this scaffold for every complexity analysis. Fill in every section.
Never omit "What Is Already Good" — it is a first-class section.

The scanner provides leads. You must read each flagged line in context
before deciding whether to include it.

---

## 1. Stack Summary

- **Scope analyzed**: <repo path or subtree>
- **Languages detected**:
  - <language A> — <approx file count / line count>
  - <language B> — <approx file count / line count>
- **Frameworks / runtimes**:
- **Test command**:
- **Build command**:
- **Lint / type-check command**:
- **Total files scanned**:
- **Approximate total lines**:

---

## 2. What Is Already Good

This section is mandatory. Tell the user what to keep.

List concrete, file-anchored examples of correct patterns observed in the
repository. Each bullet should reference a file or directory.

- `<file:line>` — <one-line description of the good pattern>
- `<file:line>` — <good pattern>
- `<file:line>` — <good pattern>

Categories to look for:

- Set / Map / HashSet / dict used for O(1) membership lookups.
- Batched queries: `findAllById`, `preload`, IN clauses, `Promise.all`,
  `Future.wait`, `Enum.flat_map`.
- Memoization in place where it correctly invalidates.
- Generators / streams / iterators / lazy sequences used for large data.
- Sort hoisted outside loops; sort-once-reuse-many.
- Pagination, cursors, virtualization for long lists.
- UI: `useMemo` / `useCallback` / `React.memo` / Flutter `const` widgets /
  Compose `remember` used correctly.

If you cannot find any positive patterns, say so honestly:

> No standout positive patterns identified. The codebase neither
> over-optimizes nor uses the recommended data structures consistently.

---

## 3. Hotspot Findings

Ranked high → medium → low. For each finding, use this block:

### <SEVERITY> <kind> — `<file:line>`

**Current code:**

```<lang>
<3-5 lines of context around the flagged line, with the flagged line marked>
```

**Why it is costly:**

<Explain the actual runtime cost. Include estimated current Big-O.>

- Estimated current complexity: <O(...)>

**Recommended change:**

```<lang>
<exact replacement or pseudocode>
```

- Estimated complexity after the fix: <O(...)>
- Risk level: <trivial | low | medium | high>
- Verification: <exact test command or manual check>

---

(Repeat the block above for every finding you keep.)

---

## 4. False Positives Dismissed

Always include this table, even if empty.

| Location | Scanner kind | Why dismissed |
| --- | --- | --- |
| `<file:line>` | <kind> | <one-line reason> |
| `<file:line>` | <kind> | <one-line reason> |

If empty:

> No false positives were dismissed in this report.

---

## 5. Prioritized Action List

Sort by impact-to-effort ratio, not raw severity. Top of the table is what
the user should do first.

| Priority | File | Change | Effort | Impact |
| --- | --- | --- | --- | --- |
| 1 | `<file:line>` | <one-line change description> | S | High |
| 2 | `<file:line>` | <one-line change description> | S | Medium |
| 3 | `<file:line>` | <one-line change description> | M | Medium |
| 4 | `<file:line>` | <one-line change description> | L | Medium |

Effort key: **S** = under an hour, **M** = a half day, **L** = a day or more.
Impact key: **low** = micro-optimization, **medium** = noticeable on hot
paths, **high** = changes user-perceived latency or scaling behavior.

---

## 6. Files Modified

For report-only requests:

> **No files were modified.** This report is analysis only.

For implementation requests, list each file with a one-line summary:

- `<file>` — <one-line summary of the change>
- `<file>` — <one-line summary of the change>

Then include a "Verification" subsection:

- **Tests run**: <command + result>
- **Build / type / lint**: <command + result>
- **Benchmark or measurement (if any)**: <numbers before vs after>
- **Residual risk**: <known caveats>
