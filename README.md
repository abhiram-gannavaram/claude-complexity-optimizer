# Claude Complexity Optimizer

Claude skill for analyzing a codebase, finding algorithmic complexity and performance hotspots, and producing safe optimization reports.

## Install

```bash
npm install -g claude-complexity-optimizer
```

The package installs the skill into:

```bash
${CLAUDE_HOME:-~/.claude}/skills/complexity-optimizer
```

You can also run the installer directly:

```bash
npx claude-complexity-optimizer
```

## Use

In Claude Code:

```text
Use $complexity-optimizer to analyze this codebase and give me a report.
```

By default, report-only prompts do not modify files. The skill reports file/line, current complexity, recommended change, expected complexity after the change, risk level, and tests or benchmarks needed.

To apply a change, ask explicitly:

```text
Use $complexity-optimizer to implement the lowest-risk optimization from the report and run the relevant tests.
```

For deeper architectural analysis, enable extended thinking:

```text
Use $complexity-optimizer with extended thinking to analyze this codebase for systemic complexity issues.
```
