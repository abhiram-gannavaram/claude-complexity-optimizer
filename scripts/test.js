#!/usr/bin/env node
/**
 * Integration tests for the complexity scanner.
 * Runs the scanner against fixtures in test_scanner/, test_scanner_iso/, and test_empty/,
 * then asserts expected findings are (or are not) present.
 */

const { execSync } = require("child_process");
const path = require("path");

const root = path.resolve(__dirname, "..");
const scanner = path.join(root, "claude-complexity-optimizer", "scripts", "analyze_complexity.py");

let passed = 0;
let failed = 0;

function run(dir, format = "json", extraArgs = "") {
  const result = execSync(
    `python3 "${scanner}" "${path.join(root, dir)}" --format ${format} ${extraArgs}`.trim(),
    { encoding: "utf8" }
  );
  return format === "json" ? JSON.parse(result) : result;
}

function assert(condition, message) {
  if (condition) {
    console.log(`  PASS: ${message}`);
    passed++;
  } else {
    console.error(`  FAIL: ${message}`);
    failed++;
  }
}

// ── test_scanner: full fixture set ──────────────────────────────────────────

console.log("\ntest_scanner — should find hotspots across all languages");
{
  const findings = run("test_scanner");
  assert(findings.length > 0, `found ${findings.length} total hotspots`);
  assert(findings.some((f) => f.kind === "nested-loop"), "detected nested-loop (Python AST)");
  assert(findings.some((f) => f.kind === "nested-or-callback-loop"), "detected nested-or-callback-loop (JS/TS text)");
  assert(findings.some((f) => f.kind === "membership-in-loop"), "detected membership-in-loop");
  assert(findings.some((f) => f.kind === "sort-in-loop"), "detected sort-in-loop");
  assert(findings.some((f) => f.kind === "io-or-query-in-loop"), "detected io-or-query-in-loop");
  assert(findings.some((f) => f.kind === "render-derived-work"), "detected render-derived-work");
  assert(findings.some((f) => f.kind === "parse-error"), "detected parse-error for unreadable files");
  assert(findings.every((f) => !path.isAbsolute(f.path)), "all paths are relative");
  assert(
    !findings.some((f) => f.path.includes("no_extension")),
    "file with no extension is skipped"
  );
}

// ── false positives: chained methods not inside a loop ──────────────────────

console.log("\ntest_scanner — false-positive guard on chained array methods");
{
  const findings = run("test_scanner");
  const fpPy = findings.filter((f) => f.path === "false_positives.py");
  assert(
    !fpPy.some((f) => f.kind === "nested-loop" || f.kind === "nested-or-callback-loop"),
    "chained .filter/.map/.reduce in Python not flagged as nested-loop"
  );
  const fpJs = findings.filter((f) => f.path === "false_positives.js");
  assert(
    !fpJs.some((f) => f.kind === "nested-or-callback-loop"),
    "chained .filter/.map/.reduce in JS not flagged as nested-loop"
  );
}

// ── test_scanner_iso: isolated TypeScript file ───────────────────────────────

console.log("\ntest_scanner_iso — TypeScript-only fixture");
{
  const findings = run("test_scanner_iso");
  assert(findings.length > 0, `found ${findings.length} hotspots`);
  assert(findings.every((f) => f.path.endsWith(".ts")), "all findings are from .ts files");
  assert(findings.some((f) => f.kind === "nested-or-callback-loop"), "detected nested-or-callback-loop");
  assert(findings.some((f) => f.kind === "sort-in-loop"), "detected sort-in-loop");
  assert(findings.some((f) => f.kind === "render-derived-work"), "detected render-derived-work");
}

// ── test_empty: nothing to flag ──────────────────────────────────────────────

console.log("\ntest_empty — should find no hotspots");
{
  const findings = run("test_empty");
  assert(findings.length === 0, `found 0 hotspots (got ${findings.length})`);
}

// ── markdown output format ───────────────────────────────────────────────────

console.log("\nmarkdown output — format checks");
{
  const md = run("test_scanner", "markdown");
  assert(md.startsWith("# Complexity Hotspots"), "markdown starts with correct heading");
  assert(md.includes("Location:"), "markdown includes Location field");
  assert(md.includes("Suggestion:"), "markdown includes Suggestion field");

  const emptyMd = run("test_empty", "markdown");
  assert(
    emptyMd.includes("No obvious complexity hotspots"),
    "empty directory produces correct no-findings message"
  );
}

// ── severity ordering ────────────────────────────────────────────────────────

console.log("\nJSON output — severity ordering");
{
  const findings = run("test_scanner");
  const order = { high: 0, medium: 1, low: 2, info: 3 };
  const ranks = findings.map((f) => order[f.severity] ?? 3);
  const sorted = [...ranks].sort((a, b) => a - b);
  assert(JSON.stringify(ranks) === JSON.stringify(sorted), "findings are sorted high → medium → low → info");
}

// ── new language fixtures: shell, rust, dart ─────────────────────────────────

console.log("\ntest_scanner — new language fixtures");
{
  const findings = run("test_scanner");

  const shellIssues = findings.filter((f) => f.path === "shell_issues.sh");
  assert(
    shellIssues.some((f) => f.kind === "subprocess-in-loop"),
    "shell_issues.sh produces subprocess-in-loop findings"
  );
  assert(
    shellIssues.some((f) => f.kind === "nested-or-callback-loop"),
    "shell_issues.sh produces nested-or-callback-loop findings"
  );

  const shellClean = findings.filter((f) => f.path === "shell_clean.sh");
  assert(
    !shellClean.some((f) => f.kind === "subprocess-in-loop"),
    "shell_clean.sh produces no subprocess-in-loop findings"
  );

  const rustIssues = findings.filter((f) => f.path === "rust_issues.rs");
  assert(
    rustIssues.some(
      (f) => f.kind === "membership-in-loop" || f.kind === "nested-or-callback-loop"
    ),
    "rust_issues.rs produces membership-in-loop or nested-loop findings"
  );

  const dartIssues = findings.filter((f) => f.path === "dart_issues.dart");
  assert(
    dartIssues.some((f) => f.kind === "io-or-query-in-loop"),
    "dart_issues.dart produces io-or-query-in-loop findings"
  );
}

// ── CLI flag: --severity ─────────────────────────────────────────────────────

console.log("\nCLI — --severity high filters out medium/low");
{
  const findings = run("test_scanner", "json", "--severity high");
  assert(findings.length > 0, `--severity high still returns ${findings.length} findings`);
  assert(
    findings.every((f) => f.severity === "high"),
    "--severity high keeps only high findings"
  );
}

// ── CLI flag: --summary ──────────────────────────────────────────────────────

console.log("\nCLI — --summary produces a summary line in markdown");
{
  const md = run("test_scanner", "markdown", "--summary");
  assert(
    /Summary:\s+\d+\s+high,\s+\d+\s+medium,\s+\d+\s+low\s+findings\s+across\s+\d+\s+files/i.test(md),
    "--summary line is present and well-formed"
  );

  const emptyMd = run("test_empty", "markdown", "--summary");
  assert(
    /Summary:\s+0\s+high,\s+0\s+medium,\s+0\s+low\s+findings/i.test(emptyMd),
    "--summary works for empty scans too"
  );
}

// ── CLI flag: --include ──────────────────────────────────────────────────────

console.log("\nCLI — --include limits scan to listed extensions");
{
  const findings = run("test_scanner", "json", "--include .py");
  assert(findings.length > 0, `--include .py returns ${findings.length} findings`);
  assert(
    findings.every((f) => f.path.endsWith(".py")),
    "--include .py only flags .py files"
  );
}

// ── CLI flag: --top ──────────────────────────────────────────────────────────

console.log("\nCLI — --top caps the number of findings");
{
  const findings = run("test_scanner", "json", "--top 3");
  assert(findings.length <= 3, `--top 3 returns at most 3 findings (got ${findings.length})`);
}

// ── Python: sorted() as iter source is sort-once, not sort-in-loop ───────────

console.log("\ntest_scanner — sorted() as for-iter / comprehension source is not sort-in-loop");
{
  const findings = run("test_scanner");
  const edge = findings.filter((f) => f.path === "edge_cases.py");
  assert(
    !edge.some((f) => f.kind === "sort-in-loop"),
    `edge_cases.py should produce 0 sort-in-loop findings (got: ${edge
      .filter((f) => f.kind === "sort-in-loop")
      .map((f) => "line " + f.line)
      .join(", ")})`
  );
}

// ── Python AST set/dict-aware membership suppression ─────────────────────────

console.log("\ntest_scanner — Python set/dict membership FP suppression");
{
  const findings = run("test_scanner");
  const fp = findings.filter((f) => f.path === "python_set_tracking.py");
  // Every loop body has >= 3 lines, so the trivial-loop fallback is NOT
  // protecting these. Only the AST `known_sets` tracking and the
  // set-like-name detector can keep this clean.
  assert(
    fp.length === 0,
    `python_set_tracking.py should produce 0 findings (got ${fp.length}: ${fp
      .map((f) => f.kind + "@" + f.line)
      .join(", ")})`
  );
}

// ── Parallel gather is not the in-loop anti-pattern ──────────────────────────

console.log("\ntest_scanner — Future.wait / Promise.all skip in-loop emissions");
{
  const findings = run("test_scanner");
  const dart = findings.filter((f) => f.path === "parallel_gather.dart");
  assert(
    dart.length === 0,
    `parallel_gather.dart should produce 0 findings (got ${dart.length}: ${dart
      .map((f) => f.kind + "@" + f.line)
      .join(", ")})`
  );
  const js = findings.filter((f) => f.path === "parallel_gather.js");
  assert(
    js.length === 0,
    `parallel_gather.js should produce 0 findings (got ${js.length}: ${js
      .map((f) => f.kind + "@" + f.line)
      .join(", ")})`
  );
}

// ── JSON --summary keeps stdout valid JSON ───────────────────────────────────

console.log("\nCLI — --summary keeps JSON output parseable");
{
  // run() already calls JSON.parse on stdout; with --summary set, the summary
  // line is routed to stderr (which execSync drops by default), so JSON.parse
  // must still succeed.
  const findings = run("test_scanner", "json", "--summary --top 5");
  assert(Array.isArray(findings), "JSON --summary still emits a parseable array");
  assert(findings.length <= 5, "JSON --summary respects --top alongside it");
}

// ── summary ──────────────────────────────────────────────────────────────────

console.log(`\n${passed + failed} tests: ${passed} passed, ${failed} failed\n`);
if (failed > 0) process.exit(1);
