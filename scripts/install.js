#!/usr/bin/env node

const fs = require("fs");
const os = require("os");
const path = require("path");

const SKILL_NAME = "complexity-optimizer";
const args = new Set(process.argv.slice(2));
const silent = args.has("--silent");

function log(message) {
  if (!silent) {
    console.log(message);
  }
}

function fail(message) {
  console.error(message);
  process.exit(1);
}

function defaultClaudeHome() {
  if (process.env.CLAUDE_HOME) {
    return process.env.CLAUDE_HOME;
  }
  try {
    return path.join(os.homedir(), ".claude");
  } catch {
    fail("Could not determine home directory. Please set the CLAUDE_HOME environment variable.");
  }
}

const COPY_EXCLUDES = new Set([".DS_Store", "__pycache__"]);

function copyDir(src, dest) {
  try {
    fs.rmSync(dest, { recursive: true, force: true });
    fs.mkdirSync(path.dirname(dest), { recursive: true });
    fs.cpSync(src, dest, {
      recursive: true,
      filter: (source) => {
        const base = path.basename(source);
        return !COPY_EXCLUDES.has(base) && !base.endsWith(".pyc");
      },
    });
  } catch (err) {
    fail(`Failed to copy skill files: ${err.message}`);
  }
}

function main() {
  const packageRoot = path.resolve(__dirname, "..");
  const source = path.join(packageRoot, "claude-complexity-optimizer");
  const claudeHome = defaultClaudeHome();
  const destination = path.join(claudeHome, "skills", SKILL_NAME);

  if (!fs.existsSync(path.join(source, "SKILL.md"))) {
    fail(`Cannot find bundled skill at ${source}`);
  }

  copyDir(source, destination);

  if (!fs.existsSync(path.join(destination, "SKILL.md"))) {
    fail(`Installation failed: SKILL.md was not copied to ${destination}`);
  }

  log(`Installed ${SKILL_NAME} to ${destination}`);
  log("");
  log("Use it in Claude Code with:");
  // The `$` prefix is intentional — it's how Claude Code invokes skills by name.
  log(`  Use $${SKILL_NAME} to analyze this codebase and give me a report.`);
}

main();
