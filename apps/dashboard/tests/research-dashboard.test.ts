import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const source = readFileSync(
  join(
    dirname(fileURLToPath(import.meta.url)),
    "../src/research-dashboard.tsx",
  ),
  "utf8",
);

test("overview cannot import hardcoded November P&L", () => {
  assert.equal(source.includes("novemberReplay"), false);
  assert.equal(source.includes("novemberWeekTwoReplay"), false);
  assert.equal(source.includes("usd.format"), false);
  assert.equal(
    existsSync(
      join(
        dirname(fileURLToPath(import.meta.url)),
        "../src/november-replay.ts",
      ),
    ),
    false,
  );
});
