#!/usr/bin/env bun
// Measures this Mac's AI coding-agent token usage with ccusage and renders the README token card.
import { $ } from "bun";
import { readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";

type MonthRow = {
  period: string;
  inputTokens: number;
  outputTokens: number;
  cacheCreationTokens: number;
  cacheReadTokens: number;
};

const PROFILES = join(process.env.HOME ?? "", "Library/Application Support/orca/claude-profiles");
const ROOT = join(import.meta.dir, "..");

const configDirs = (): string =>
  [
    ...readdirSync(PROFILES, { withFileTypes: true })
      .filter((d) => d.isDirectory())
      .map((d) => join(PROFILES, d.name, "home")),
    join(process.env.HOME ?? "", ".claude"),
  ].join(",");

const isMonthRow = (r: unknown): r is MonthRow =>
  typeof r === "object" &&
  r !== null &&
  ["inputTokens", "outputTokens", "cacheCreationTokens", "cacheReadTokens"].every(
    (k) => typeof (r as Record<string, unknown>)[k] === "number",
  ) &&
  typeof (r as Record<string, unknown>).period === "string";

const readMonths = async (): Promise<MonthRow[]> => {
  const raw = await $`bunx --bun ccusage@latest monthly --json`
    .env({ ...process.env, CLAUDE_CONFIG_DIR: configDirs() })
    .quiet()
    .text();
  const rows: unknown = JSON.parse(raw).monthly;
  if (!Array.isArray(rows) || !rows.every(isMonthRow)) throw new Error("ccusage returned an unexpected shape");
  return rows;
};

const total = (r: MonthRow) => r.inputTokens + r.outputTokens + r.cacheCreationTokens + r.cacheReadTokens;

const compact = (n: number): string =>
  n >= 1e9 ? `${(n / 1e9).toFixed(1)}B` : n >= 1e6 ? `${(n / 1e6).toFixed(0)}M` : n.toLocaleString("en-US");

const card = (theme: "light" | "dark", month: string, monthTotal: number, quarter: number): string => {
  const dark = theme === "dark";
  const ink = dark ? "#FDFAF7" : "#1D1C1B";
  const paper = dark ? "#1D1C1B" : "#FDFAF7";
  const accent = dark ? "#F9D863" : "#80382E";
  return `<svg xmlns="http://www.w3.org/2000/svg" width="610" height="120" viewBox="0 0 610 120" role="img" aria-label="AI tokens processed: ${compact(monthTotal)} in ${month}, ${compact(quarter)} over the last three months">
  <rect width="610" height="120" rx="10" fill="${paper}"/>
  <g font-family="Arial, Helvetica, sans-serif" fill="${ink}">
    <text x="24" y="34" font-size="14" letter-spacing="1" opacity=".7">AI TOKENS PROCESSED · UPDATED DAILY</text>
    <text x="24" y="86" font-family="Georgia, serif" font-size="40" fill="${accent}">${compact(monthTotal)}</text>
    <text x="24" y="108" font-size="15">so far in ${month}</text>
    <path d="M300 50V108" stroke="${ink}" opacity=".25"/>
    <text x="324" y="86" font-family="Georgia, serif" font-size="40" fill="${accent}">${compact(quarter)}</text>
    <text x="324" y="108" font-size="15">last three months</text>
  </g>
</svg>
`;
};

const months = await readMonths();
const latest = months.at(-1);
if (!latest) throw new Error("ccusage returned no months");
const monthName = new Date(`${latest.period}-01T00:00:00Z`).toLocaleString("en-US", { month: "long", timeZone: "UTC" });
const quarter = months.slice(-3).reduce((sum, r) => sum + total(r), 0);
for (const theme of ["light", "dark"] as const) {
  writeFileSync(join(ROOT, `assets/tokens-${theme}.svg`), card(theme, monthName, total(latest), quarter));
}
console.log(`${latest.period}: ${total(latest).toLocaleString("en-US")} tokens; last 3 months ${quarter.toLocaleString("en-US")}`);
