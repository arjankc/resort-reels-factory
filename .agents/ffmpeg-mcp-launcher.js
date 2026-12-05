#!/usr/bin/env node
/**
 * Launch ffmpeg-skill MCP with absolute FFMPEG_SKILL_ROOTS for Windows.
 * Restricts listed tools to inspection-only; not a full security boundary.
 */
const path = require("path");
const { spawn } = require("child_process");

const repoRoot = path.resolve(__dirname, "..");
const allowed = ["outputs", "tool_sandbox", "uploads", "cache", "library"].map((d) =>
  path.join(repoRoot, "data", d)
);

const env = {
  ...process.env,
  FFMPEG_SKILL_MCP_TOOLS: process.env.FFMPEG_SKILL_MCP_TOOLS || "probe,check,cropdetect",
  FFMPEG_SKILL_ROOTS: allowed.join(process.platform === "win32" ? ";" : ":"),
};

const child = spawn("npx", ["-y", "ffmpeg-skill@4.40.8", "mcp", ...process.argv.slice(2)], {
  env,
  stdio: "inherit",
  shell: true,
  cwd: repoRoot,
});

child.on("exit", (code) => process.exit(code ?? 1));
