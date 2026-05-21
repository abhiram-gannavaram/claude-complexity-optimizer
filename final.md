# Complexity Optimizer — Full Improvement Prompt for Opus 4.7

You are doing a major improvement to a Claude skill called complexity-optimizer.

Location: /Users/abhiramgannavaram/claude-complexity-optimizer
Scanner:  claude-complexity-optimizer/scripts/analyze_complexity.py
Installs to: ~/.claude/skills/complexity-optimizer/

The current plugin only covers Python, JS, TS, Java, Go, Ruby, PHP, C/C++, C#, Swift.
The goal is to make it truly universal — point it at ANY project in ANY language
and get a complete, actionable, one-shot report covering:
  - Algorithmic complexity hotspots
  - Performance anti-patterns
  - What is good (not just what is bad)
  - Language-specific idioms and smells
  - Subprocess/IO/query costs
  - False positive explanation
  - Prioritized action list with effort vs impact

After every change run:
  node scripts/test.js         (all must pass)
  node scripts/install.js      (re-sync installed skill)

---

## PART 1 — Expand language coverage to be truly universal

Add the following extensions to TEXT_EXTENSIONS in analyze_complexity.py:

Shell:        .sh, .zsh, .bash, .fish, .ksh
Rust:         .rs
Kotlin:       .kt, .kts
Scala:        .scala
Dart:         .dart
Lua:          .lua
Perl:         .pl, .pm
Elixir:       .ex, .exs
Haskell:      .hs
R:            .r, .R
MATLAB:       .m
Julia:        .jl
Terraform:    .tf
YAML/config:  skip (too noisy, no loops)

For each new language, add language-specific regex patterns that match
the real loop and IO idioms of that language. Examples:

Shell (.sh, .zsh, .bash, .fish):
  - Loop keywords: for, while, until, select
  - Subprocess in loop: $(...), `...`, calls to grep/sed/awk/find/git/curl/wget/sort/uniq
  - Flag subprocess-in-loop as HIGH with suggestion to cache outside the loop

Rust (.rs):
  - Nested iter(): .iter() or .into_iter() or for inside another for
  - .contains() on Vec inside a loop — should use HashSet
  - .clone() inside a loop on large types — flag as medium

Kotlin (.kt):
  - .filter{}.map{} chains inside loops
  - database calls inside loops (similar to Java patterns)
  - .forEach { ... fetch ... } — N+1 pattern

Dart (.dart):
  - setState() inside a loop (triggers unnecessary rebuilds)
  - await inside a for loop — should use Future.wait([...])
  - .where().toList() inside a loop

Elixir (.ex):
  - Enum.map inside Enum.map — nested O(n²)
  - Repo.get / Repo.all inside Enum.each — N+1 query
  - |> Enum.sort inside a loop

---

## PART 2 — Smarter false positive reduction

Currently the scanner flags things like `x in some_set` in Python as
membership-in-loop even though set/dict lookups are O(1).

Fix false positives across all languages:

Python:
  - Track variable names assigned from set(), dict(), frozenset(), {}, in
    PythonVisitor. Add a `known_sets` tracking set in __init__. In visit_Assign,
    if the right side is ast.Set, ast.Dict, or a Call to set/dict/frozenset,
    add the target name to known_sets. In visit_Compare, skip the finding if
    the right-side Name is in known_sets.
  - Skip membership findings when the right side IS a set/dict literal directly.

JavaScript/TypeScript:
  - .find() on a string is not a membership scan — skip it.
  - .filter().map() chained without a wrapping loop is not nested — already
    partially handled, verify it works correctly.
  - Variables named *Set, *Map, *Dict, *Cache — membership checks on these
    should be downgraded to "info" not "medium".

All languages:
  - If a loop body is only 1-2 lines with no IO, no nested loop, no sort —
    do not flag it at all. Trivial loops are not hotspots.

---

## PART 3 — Rewrite SKILL.md for one-shot universal reports

The current SKILL.md tells Claude to produce a complexity report but the
output quality is inconsistent. Rewrite it so any invocation produces a
complete, structured, one-shot report covering everything.

The new SKILL.md must instruct Claude to:

1. DETECT THE STACK first — identify every language, framework, and runtime
   in the repo (package.json, Cargo.toml, go.mod, requirements.txt, Gemfile,
   pubspec.yaml, mix.exs, pom.xml, build.gradle, etc.) before scanning.

2. RUN THE SCANNER — invoke analyze_complexity.py with --format json and
   treat its output as leads, not final findings. Always read the flagged
   lines in context before including them in the report.

3. PRODUCE A COMPLETE REPORT with these mandatory sections:

   ### Stack Summary
   Languages detected, frameworks, test command, build command, rough file count.

   ### What Is Already Good
   Explicitly call out patterns that are correctly optimized — existing use of
   sets/maps for lookups, properly batched queries, memoization already in place,
   good use of generators/streams. This is as important as the findings.
   Users should know what NOT to change.

   ### Hotspot Findings (ranked high → medium → low)
   For each finding:
   - File:line
   - Current code snippet (3-5 lines of context)
   - Why it is costly and estimated current complexity
   - Exact recommended change with code snippet
   - Estimated complexity after fix
   - Risk level (trivial / low / medium / high)
   - How to verify correctness (test command or manual check)

   ### False Positives Dismissed
   Table of scanner hits that were inspected and found safe, with one-line
   explanation of why each is actually fine.

   ### Prioritized Action List
   Table: Priority | File | Change | Effort (S/M/L) | Impact (low/med/high)
   Sorted by impact-to-effort ratio, not just severity.

   ### Files Modified
   Yes or no. If report-only, state clearly: "No files were modified."

4. WHAT IS GOOD section is MANDATORY — never produce a report that only lists
   problems. Always acknowledge correct patterns so the user knows what to keep.

5. LANGUAGE-AWARE ANALYSIS — for each detected language, Claude must apply
   the correct mental model:
   - Python: GIL, list vs set, generator vs list comprehension
   - JavaScript/TypeScript: event loop, Promise.all vs sequential await,
     React render paths, useMemo/useCallback
   - Shell: subprocess cost, builtin vs external command, read vs cat
   - Rust: iterator chaining is lazy and free, clone cost, Arc overhead
   - Go: goroutine fan-out vs sequential, channel buffering, slice growth
   - Dart/Flutter: setState cost, Future.wait vs sequential await, widget rebuilds
   - Ruby: N+1 ActiveRecord, .map.flatten vs .flat_map, frozen_string_literal
   - Java/Kotlin: stream vs loop, ArrayList.contains vs HashSet, JDBC N+1
   - Elixir: Repo N+1, Enum.reduce vs for comprehension, process message queue depth

6. If the repo has NO supported source files or is empty, say so clearly and stop.

7. EXTENDED THINKING guidance: for repos over 50,000 lines or with more than
   10 languages detected, enable extended thinking before starting analysis.

---

## PART 4 — CLI improvements to the scanner

Add these flags to analyze_complexity.py:

1. --severity {high,medium,low,info}
   Show only findings at or above this level. Default: all.
   Usage: --severity high

2. --include .py .ts .rs
   Only scan files with these extensions. Can be specified multiple times or
   as space-separated values. Default: all TEXT_EXTENSIONS.

3. --summary
   Print a one-line summary at the end of markdown output:
   "X high, Y medium, Z low findings across N files."

4. --top N
   Show only the top N findings by severity (default is current --max-findings 80).

Update SKILL.md scanner invocation examples to show all new flags.

---

## PART 5 — Add test fixtures for new languages

Add these files to test_scanner/:

test_scanner/shell_issues.sh:
  A script with:
  - for loop containing $(git log ...) — subprocess in loop
  - while loop containing $(grep pattern file) — subprocess in loop
  - nested for loops

test_scanner/shell_clean.sh:
  A script with:
  - result=$(git log ...) cached before loop
  - loop uses only builtins: echo, read, [[ ]]

test_scanner/rust_issues.rs:
  - for loop containing Vec.contains() — should use HashSet
  - nested for over two vecs

test_scanner/dart_issues.dart:
  - for loop with await fetch inside — should use Future.wait
  - setState() called inside a loop

Add assertions in scripts/test.js:
  - shell_issues.sh produces subprocess-in-loop and nested findings
  - shell_clean.sh produces no subprocess-in-loop findings
  - rust_issues.rs produces membership-in-loop or nested-loop findings
  - dart_issues.dart produces io-or-query-in-loop findings
  - --severity high flag filters out medium/low findings
  - --summary flag produces a summary line in markdown output

---

## PART 6 — Update report-template.md

Rewrite claude-complexity-optimizer/references/report-template.md to match
the new mandatory report structure from SKILL.md Part 3 above.

Make "What Is Already Good" a first-class section with its own heading,
not an afterthought. Include a blank template for each section so Claude
has a clear scaffold to fill in.

---

## FINAL VERIFICATION (run in this exact order)

1. node scripts/test.js
   — all tests must pass

2. python3 claude-complexity-optimizer/scripts/analyze_complexity.py \
     /Users/abhiramgannavaram/test-plug/ohmyzsh \
     --format markdown --severity high
   — must show .zsh findings

3. python3 claude-complexity-optimizer/scripts/analyze_complexity.py \
     /Users/abhiramgannavaram/test-plug/ohmyzsh \
     --summary
   — must show summary line

4. node scripts/install.js
   — re-sync installed skill

5. npm pack --dry-run
   — __pycache__ must not appear

Show the output of steps 2, 3, and 5 in your final response.
