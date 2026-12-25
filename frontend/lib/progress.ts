import type { Review, Stage } from "./api.ts";

export type Mark = "pending" | "running" | "done" | "warn" | "error" | "skipped";
export type ProgressRow = { key: string; label: string; status: Mark; detail: string; seconds: number | null };

export const MARK: Record<Stage["status"], Mark> = {
  pending: "pending",
  running: "running",
  waiting: "running",
  done: "done",
  degraded: "warn",
  failed: "warn",   // 실패해도 다음 단계로 간다. 전처리 실패만 아래에서 error로 바꾼다
  skipped: "skipped",
};

const LABELS = [
  ["preprocess", "업로드 · 전처리"],
  ["detect", "위험 요소 탐지"],
  ["retrieve", "역사·문화 맥락 검색"],
  ["judge", "판결"],
  ["approval", "결재 등록"],
] as const;

const FAILED: Record<string, string> = {
  detect: "탐지 실패 — 추가 검토로 진행",
  retrieve: "검색 실패 — 추가 검토로 진행",
  judge: "판결 실패 — 추가 검토로 진행",
};

/** 서버의 다섯 단계를 공모전 화면의 진행 목록 다섯 줄로 바꾼다. 글자 읽기는 탐지와 함께 돌아 한 줄로 보여 준다. */
export function progressRows(review: Review | null): ProgressRow[] {
  const stages = new Map(review?.stages.map((s) => [s.key as string, s]));
  return LABELS.map(([key, label], i) => {
    const s = stages.get(key);
    if (!s) {
      const registered = key === "approval" && review && !["analyzing", "failed"].includes(review.status);
      return { key, label, status: registered ? "done" : !review && i === 0 ? "running" : "pending", detail: registered ? "결재 대기 목록에 등록" : "", seconds: null };
    }
    let status = MARK[s.status];
    let seconds = s.seconds;
    let detail = s.detail ?? "";
    if (key === "preprocess" && s.status === "failed") status = "error";
    if (key === "detect") {
      const ocr = stages.get("ocr");
      if (ocr?.seconds && seconds !== null) seconds = Math.max(seconds, ocr.seconds);
      if (s.status === "done" || s.status === "degraded") {
        if (ocr?.status === "running" || ocr?.status === "waiting") [status, detail] = ["running", "글자 읽기 중"];
        else detail = `${detail} · 글자 ${review!.ocr_texts.length}줄`;
      }
    }
    if (s.status === "failed") detail = FAILED[key] ?? "실패";
    if (s.status === "waiting") detail = "실패 — 곧 다시 시도합니다";
    if (s.status === "skipped") detail = "건너뜀";
    if (status !== "done" && status !== "warn") seconds = null;
    return { key, label, status, detail: detail || (status === "running" ? "진행 중" : ""), seconds };
  });
}

const RUNNING: Record<string, string> = {
  preprocess: "이미지를 준비하는 중입니다",
  detect: "위험 요소를 찾는 중입니다",
  retrieve: "역사·문화 맥락을 찾는 중입니다",
  judge: "논란 가능성을 판단하는 중입니다",
};

/** 로고 아래 큰 문장 */
export function progressText(review: Review | null): string {
  if (!review) return "이미지를 올리는 중입니다";
  if (review.stages.every((s) => s.status === "pending")) return "분석을 기다리는 중입니다";
  const running = progressRows(review).find((r) => r.status === "running");
  return running ? RUNNING[running.key] : "분석 중입니다";
}

export const secondsText = (sec: number) => (sec < 60 ? `${Math.floor(sec)}초` : `${Math.floor(sec / 60)}분 ${Math.floor(sec % 60)}초`);
