import assert from "node:assert/strict";
import { test } from "node:test";
import type { Review } from "../lib/api.ts";
import { progressRows, progressText } from "../lib/progress.ts";

const KEYS = ["preprocess", "ocr", "detect", "retrieve", "judge"];
const review = (statuses: string[], status = "analyzing", detail = "요소 6개") =>
  ({ status, ocr_texts: ["가", "나"], stages: KEYS.map((key, i) => ({ key, status: statuses[i], detail: key === "detect" ? detail : null, seconds: 1 })) }) as unknown as Review;
const marks = (r: Review | null) => progressRows(r).map((x) => x.status);

test("올리는 동안에는 첫 줄만 진행 중이다", () => {
  assert.deepEqual(marks(null), ["running", "pending", "pending", "pending", "pending"]);
});

test("글자 읽기가 끝날 때까지 탐지 줄은 진행 중이다", () => {
  const r = review(["done", "running", "done", "pending", "pending"]);
  assert.deepEqual(marks(r), ["done", "running", "pending", "pending", "pending"]);
  assert.equal(progressText(r), "위험 요소를 찾는 중입니다");
});

test("실패한 단계는 완료로 보이지 않는다", () => {
  const rows = progressRows(review(["done", "failed", "failed", "done", "skipped"], "pending"));
  assert.deepEqual(rows.map((r) => r.status), ["done", "warn", "done", "skipped", "done"]);
  assert.match(rows[1].detail, /탐지 실패/);
});

test("파일을 못 읽으면 결재에 등록되지 않는다", () => {
  assert.deepEqual(marks(review(["failed", "pending", "pending", "pending", "pending"], "failed")), ["error", "pending", "pending", "pending", "pending"]);
});

test("워커가 집기 전에는 기다린다고 말한다", () => {
  assert.equal(progressText(review(["pending", "pending", "pending", "pending", "pending"])), "분석을 기다리는 중입니다");
});
