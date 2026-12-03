import { readFileSync } from "node:fs";
import { computeComposition } from "korea100studio/scripts/lib/composition.mjs";
import { renderBoardSvg } from "korea100studio/scripts/lib/render-svg.mjs";
import { checkReferentialIntegrity, validateBoard } from "korea100studio/scripts/lib/validate.mjs";
import { toBoard } from "./board_adapter.mjs";

// One Node process handles a complete build, including country bundles.
const rendered = {};
for (const model of JSON.parse(readFileSync(0, "utf8"))) {
  if (!model.publication || Object.hasOwn(rendered, model.slug)) {
    throw new Error(`Expected a unique reviewed model: ${model.slug}`);
  }
  const board = toBoard(model);
  const schema = validateBoard(board);
  if (!schema.valid) throw new Error(`${model.slug}: ${JSON.stringify(schema.errors)}`);
  const problems = checkReferentialIntegrity(board);
  if (problems.length) throw new Error(`${model.slug}: ${problems.join(", ")}`);
  const { metrics } = computeComposition(board, "gov");
  if (metrics.nodePiercings) throw new Error(`${model.slug}: ${metrics.piercingOffenders.join(", ")}`);
  rendered[model.slug] = renderBoardSvg(board, { profile: "gov" });
}
process.stdout.write(JSON.stringify(rendered));
