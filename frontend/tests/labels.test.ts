import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { EASY_TO_FIX, HARD_TO_REVERT } from "../lib/channels.ts";
import { dayText, timeText, today, untilText } from "../lib/date.ts";
import { matchedFrom, verdictCounts } from "../lib/labels.ts";

test("채널 목록이 백엔드와 같다", () => {
  const python = readFileSync(new URL("../../backend/s5_judge/verify.py", import.meta.url), "utf-8");
  const list = (name: string) => [...new RegExp(`${name} = frozenset\\(([\\s\\S]*?)\\)`).exec(python)![1].matchAll(/"(.+?)"/g)].map((m) => m[1]).sort();
  assert.deepEqual([...HARD_TO_REVERT].sort(), list("HARD_TO_REVERT_CHANNELS"));
  assert.deepEqual([...EASY_TO_FIX].sort(), list("SOFT_CHANNELS"));
});

test("근거가 걸린 곳을 사람 말로 한 번씩만 적는다", () => {
  assert.equal(matchedFrom(["copy", "ocr_0", "ocr_all", "p1-c2", "date"]), "입력한 문구, 이미지 속 글자, 2쪽에 보이는 요소, 게시일");
});

test("근거 있는 위험과 확인이 필요한 것을 따로 센다", () => {
  const f = (status: string) => ({ status }) as never;
  assert.deepEqual(verdictCounts([f("위험 후보"), f("추가 검토 필요"), f("위험 후보")]), [["위험 후보", 2], ["추가 검토 필요", 1]]);
  assert.deepEqual(verdictCounts([]), []);
});

test("날짜는 한국 시각으로 센다", () => {
  assert.equal(today(new Date("2026-12-24T16:00:00Z")), "2026-12-25");
  assert.equal(untilText("2027-01-01", "2026-12-25"), "7일 뒤");
  assert.equal(untilText("2026-12-25", "2026-12-25"), "오늘");
  assert.equal(untilText("2026-12-20", "2026-12-25"), "5일 지남");
  assert.equal(dayText("2027-05-18"), "2027년 5월 18일 (화)");
  assert.equal(timeText("2026-12-24T23:05:00Z"), "12월 25일 08:05");
});
