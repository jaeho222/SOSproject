// 개발용 미리보기: 주소에 ?demo 를 붙이면 '파일을 올린 직후' 화면을 멈춘 채로 보여 준다.
// 서버를 부르지 않고, 분석 진행 상태도 바뀌지 않는다 (화면을 보면서 스타일을 고칠 때 쓴다).
//   ?demo            분석 중 (판결 단계 진행 중)
//   ?demo=detect     탐지 중 — 글자 읽기·전체 점검·한국 맥락 점검이 동시에 도는 중
//   ?demo=zoom       탐지 중 — 작은 요소 확대 재확인 중
//   ?demo=warn       일부 단계 실패(노란 표시)로 진행 중
//   ?demo=error      분석 실패
//   ?demo=done       분석 완료 (결재 화면으로 넘어가기 직전)
// 빌드(배포)에서는 import.meta.env.DEV 가 false 라 꺼진다.

const STAGES = [
  ["preprocess", "업로드 · 전처리"],
  ["detect", "위험 요소 탐지"],
  ["retrieve", "역사·문화 맥락 검색"],
  ["judge", "판결"],
  ["approval", "결재 등록"],
];

const SCENARIOS = {
  progress: {
    status: "running", elapsed: 83,
    stages: {
      preprocess: ["done", 0.1, "1쪽"],
      detect: ["done", 65.5, "후보 11개 · 글자 7줄"],
      retrieve: ["done", 3.8, "근거 10건"],
      judge: ["running", 12, null],
    },
  },
  detect: {
    status: "running", elapsed: 24,
    stages: {
      preprocess: ["done", 0.1, "1쪽"],
      detect: ["running", 24, "글자·전체·한국 맥락 점검 중"],
    },
  },
  zoom: {
    status: "running", elapsed: 41,
    stages: {
      preprocess: ["done", 0.1, "1쪽"],
      detect: ["running", 41, "확대 재확인 3개 중"],
    },
  },
  warn: {
    status: "running", elapsed: 71,
    stages: {
      preprocess: ["done", 0.1, "1쪽"],
      detect: ["warn", 58.2, "후보 9개 · 글자 7줄 (일부 경로 실패)"],
      retrieve: ["warn", 0.4, "검색 실패 — 추가 검토로 진행"],
      judge: ["running", 9, null],
    },
  },
  error: {
    status: "error", elapsed: 92, error: "분석 중 오류가 발생했습니다: RuntimeError",
    stages: {
      preprocess: ["done", 0.1, "1쪽"],
      detect: ["done", 65.5, "후보 11개 · 글자 7줄"],
      retrieve: ["done", 3.8, "근거 10건"],
      judge: ["error", null, null],
    },
  },
  done: {
    status: "done", elapsed: 117,
    stages: {
      preprocess: ["done", 0.1, "1쪽"],
      detect: ["done", 65.5, "후보 11개 · 글자 7줄"],
      retrieve: ["done", 20.6, "근거 10건"],
      judge: ["done", 30.8, "위험 후보 · 지적 3건"],
      approval: ["done", 0.6, "결재 대기 목록에 등록"],
    },
  },
};

export function demoState() {
  if (!import.meta.env.DEV) return null;
  const params = new URLSearchParams(window.location.search);
  if (!params.has("demo")) return null;
  const sc = SCENARIOS[params.get("demo")] ?? SCENARIOS.progress;
  const job = {
    id: "demo", status: sc.status, elapsed: sc.elapsed, error: sc.error ?? null, result: null,
    stages: STAGES.map(([key, label]) => {
      const [status, seconds, detail] = sc.stages[key] ?? ["pending", null, null];
      return { key, label, status, seconds, detail };
    }),
  };
  return {
    job,
    uploading: sc.status === "running",
    notice: sc.status === "error" ? sc.error : "",
    file: { name: "poster.jpg" },
    preview: "/radar/poster.jpg",
  };
}
