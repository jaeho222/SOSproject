import type { Evidence, Finding, Review, Row, Stage } from "./api.ts";

export const STATUS: Record<Row["status"], string> = {
  analyzing: "검수 중",
  pending: "결재 대기",
  approved: "승인",
  rejected: "반려",
  revision_requested: "수정 요청",
  failed: "검수 실패",
};

export const RISK: Record<Finding["risk_level"], string> = { high: "높음", medium: "보통", low: "낮음" };

export const STAGE: Record<Stage["key"], string> = {
  preprocess: "전처리",
  ocr: "글자 읽기",
  detect: "요소 탐지",
  retrieve: "맥락 검색",
  judge: "판결과 근거 확인",
};

export const STAGE_STATUS: Record<Stage["status"], string> = {
  pending: "기다리는 중",
  running: "하는 중",
  waiting: "실패해서 곧 다시 시도",
  done: "완료",
  degraded: "일부만 완료",
  failed: "실패",
  skipped: "건너뜀",
};

export const EVENT: Record<Review["events"][number]["action"], string> = {
  submitted: "문서를 올렸어요",
  resubmitted: "고친 문서를 올렸어요",
  analyzed: "검수를 마쳤어요",
  analysis_failed: "파일을 읽지 못했어요",
  rerun_requested: "다시 검수를 맡겼어요",
  regenerated: "수정안 이미지를 만들었어요",
  approved: "승인했어요",
  rejected: "반려했어요",
  revision_requested: "수정을 요청했어요",
};

export const KIND: Record<Evidence["kind"], string> = {
  lexicon: "표현 사전",
  case: "과거 사례",
  calendar: "기념일",
  example: "혐오 문장 데이터",
};

/** 단계 결과가 어디에서 왔는지. 데모 문서의 예시를 실제 모델 결과로 오해하지 않게 한다. */
export const SOURCE: Record<Stage["source"], string> = {
  live: "이 서버에서 실행",
  recorded: "저장해 둔 실제 모델 출력",
  example: "손으로 쓴 예시",
};

/** 근거가 문서의 어디에서 걸렸는지 */
export function matchedFrom(refs: string[]): string {
  const names = refs.map((r) => {
    if (r === "copy") return "입력한 문구";
    if (r === "date") return "게시일";
    if (r === "lexicon") return "표현 사전";
    if (r.startsWith("ocr_")) return "이미지 속 글자";
    const page = /^p(\d+)-c/.exec(r);
    return page ? `${Number(page[1]) + 1}쪽에 보이는 요소` : r;
  });
  return [...new Set(names)].join(", ");
}

export const verified = (f: Finding) => f.status === "위험 후보";

/** "위험 2건, 확인 필요 1건" */
export function countText(findings: Finding[]): string {
  const risk = findings.filter(verified).length;
  const check = findings.length - risk;
  return [risk && `위험 ${risk}건`, check && `확인 필요 ${check}건`].filter(Boolean).join(", ");
}
