import { readFileSync } from "node:fs";
import {
  managedChangeRecords,
  buildManagedRollbackPlans,
  buildManagedRollbackPlan,
  buildManagedRollbackExecutionPreviews,
  buildManagedRollbackExecutionPreview,
  buildManagedRollbackUndoAllPreview,
  formatManagedRollbackInventory,
  formatManagedRollbackPlan,
  formatManagedRollbackExecutionPreview,
  formatManagedRollbackUndoAllPreview,
  buildManagedConfigDiffPreview,
  formatManagedConfigDiffPreview,
  buildManagedConfigApplyPlan,
  formatManagedConfigApplyPlan,
  applyManagedConfigBlock,
  removeManagedConfigBlock,
} from "./managedChanges.ts";

const raw = readFileSync(0, "utf8");
const cases = JSON.parse(raw);
const results = [];

function record(id: string) {
  const idx = managedChangeRecords.findIndex((r) => r.id === id);
  if (idx < 0) throw new Error("unknown record " + id);
  return { rec: managedChangeRecords[idx], index: idx };
}

for (const c of cases) {
  try {
    switch (c.op) {
      case "inventory_text":
        results.push({ ok: formatManagedRollbackInventory() });
        break;
      case "inventory_json":
        results.push({ ok: buildManagedRollbackPlans() });
        break;
      case "plan_text":
        results.push({ ok: formatManagedRollbackPlan(buildManagedRollbackPlan(record(c.id).rec)) });
        break;
      case "plan_json":
        results.push({ ok: buildManagedRollbackPlan(record(c.id).rec) });
        break;
      case "exec_text": {
        const { rec, index } = record(c.id);
        results.push({ ok: formatManagedRollbackExecutionPreview(buildManagedRollbackExecutionPreview(rec, index)) });
        break;
      }
      case "exec_json": {
        const { rec, index } = record(c.id);
        results.push({ ok: buildManagedRollbackExecutionPreview(rec, index) });
        break;
      }
      case "undo_text":
        results.push({ ok: formatManagedRollbackUndoAllPreview() });
        break;
      case "undo_json":
        results.push({ ok: buildManagedRollbackUndoAllPreview() });
        break;
      case "block_apply":
        results.push({ ok: applyManagedConfigBlock(c.existing, c.marker, c.block) });
        break;
      case "block_remove":
        results.push({ ok: removeManagedConfigBlock(c.existing, c.marker) });
        break;
      case "diff_json": {
        const { rec } = record(c.id);
        const p = buildManagedConfigDiffPreview({ record: rec, targetPath: c.target, currentManagedBlock: c.current, proposedManagedBlock: c.block });
        results.push({ ok: p });
        break;
      }
      case "diff_text": {
        const { rec } = record(c.id);
        const p = buildManagedConfigDiffPreview({ record: rec, targetPath: c.target, currentManagedBlock: c.current, proposedManagedBlock: c.block });
        results.push({ ok: formatManagedConfigDiffPreview(p) });
        break;
      }
      case "apply_json": {
        const { rec } = record(c.id);
        const prev = buildManagedConfigDiffPreview({ record: rec, targetPath: c.target, currentManagedBlock: c.current, proposedManagedBlock: c.block });
        results.push({ ok: buildManagedConfigApplyPlan({ preview: prev, existingText: c.existing, confirmationPhrase: c.confirm }) });
        break;
      }
      case "apply_text": {
        const { rec } = record(c.id);
        const prev = buildManagedConfigDiffPreview({ record: rec, targetPath: c.target, currentManagedBlock: c.current, proposedManagedBlock: c.block });
        const plan = buildManagedConfigApplyPlan({ preview: prev, existingText: c.existing, confirmationPhrase: c.confirm });
        results.push({ ok: formatManagedConfigApplyPlan(plan) });
        break;
      }
      default:
        results.push({ error: "unknown op " + c.op });
    }
  } catch (err) {
    results.push({ error: err instanceof Error ? err.message : String(err) });
  }
}
process.stdout.write(JSON.stringify(results));
