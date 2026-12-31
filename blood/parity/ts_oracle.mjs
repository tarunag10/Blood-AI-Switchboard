import { readFileSync } from "node:fs";

let FIXED_MS = Date.parse("2026-12-31T10:00:00Z");
const RealDate = Date;
class MockDate extends RealDate {
  constructor(...args) {
    if (args.length === 0) super(FIXED_MS);
    else super(...args);
  }
  static now() { return FIXED_MS; }
}
globalThis.Date = MockDate;

const { buildAddonSavingsEstimate, savingsCalculatorScopeLabel,
  savingsCalculatorScopeDefinition, buildSavingsCalculatorSummary,
  buildSavingsCalculatorBreakdown, buildSavingsLedgerRows,
  buildSavingsAnomalyAlerts, formatSavingsAnomalyAlerts,
  summarizeSavingsLedgerRows, groupSavingsLedgerRowsBySource,
  filterSavingsLedgerRowsByConfidence, buildFilteredSavingsLedger,
  getSavingsLedgerEmptyState, formatSavingsLedgerConfidenceBreakdown,
  formatSavingsLedgerAttributionSummary, formatSavingsLedgerShareText,
  formatSavingsCalculatorShareText } = await import("./savingsCalculator.ts");

const raw = readFileSync(0, "utf8");
const cases = JSON.parse(raw);
const results = [];
for (const c of cases) {
  if (c.today) FIXED_MS = Date.parse(c.today + "T10:00:00Z");
  const op = c.op;
  let out;
  switch (op) {
    case "addon":
      out = buildAddonSavingsEstimate(c.baselineTokens, c.optimizedTokens);
      break;
    case "scope_label":
      out = savingsCalculatorScopeLabel(c.scope);
      break;
    case "scope_definition":
      out = savingsCalculatorScopeDefinition(c.scope);
      break;
    case "summary":
      out = buildSavingsCalculatorSummary(c.dashboard, c.scope);
      break;
    case "breakdown":
      out = buildSavingsCalculatorBreakdown(c.dashboard, c.scope, c.options ?? {});
      break;
    case "ledger":
      out = buildSavingsLedgerRows(c.dashboard, c.scope, c.recordedAt, c.options ?? {});
      break;
    case "anomalies":
      out = buildSavingsAnomalyAlerts(c.options?.attributionEvents ?? [], c.scope, c.recordedAt);
      break;
    case "alerts_text":
      out = formatSavingsAnomalyAlerts(buildSavingsAnomalyAlerts(c.options?.attributionEvents ?? [], c.scope, c.recordedAt));
      break;
    case "filtered": {
      const rows = c.rows ?? buildSavingsLedgerRows(c.dashboard, c.scope, c.recordedAt, c.options ?? {});
      out = buildFilteredSavingsLedger(rows, c.scope, c.recordedAt, c.filter ?? "all");
      break;
    }
    case "empty":
      out = getSavingsLedgerEmptyState(c.allRowCount, c.filter ?? "all");
      break;
    case "format_conf":
      out = formatSavingsLedgerConfidenceBreakdown({
        measuredTokens: c.measuredTokens, estimatedTokens: c.estimatedTokens, inferredTokens: c.inferredTokens,
      });
      break;
    case "format_attribution":
      out = formatSavingsLedgerAttributionSummary({
        totalTokens: c.totalTokens, measuredTokens: c.measuredTokens,
        estimatedTokens: c.estimatedTokens, inferredTokens: c.inferredTokens,
      });
      break;
    case "format_ledger_share": {
      const rows = c.rows ?? buildSavingsLedgerRows(c.dashboard, c.scope, c.recordedAt, c.options ?? {});
      const alerts = buildSavingsAnomalyAlerts(c.options?.attributionEvents ?? [], c.scope, c.recordedAt);
      out = formatSavingsLedgerShareText(rows, c.scope, c.recordedAt, c.filter ?? "all", alerts);
      break;
    }
    case "format_calc_share": {
      const summary = buildSavingsCalculatorSummary(c.dashboard, c.scope);
      const breakdown = buildSavingsCalculatorBreakdown(c.dashboard, c.scope, c.options ?? {});
      out = formatSavingsCalculatorShareText(summary, breakdown);
      break;
    }
    default:
      throw new Error("unknown op " + op);
  }
  results.push(out);
}
console.log(JSON.stringify(results));
