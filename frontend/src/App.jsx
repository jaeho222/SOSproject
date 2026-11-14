import { useEffect, useRef, useState } from "react";
import { API_BASE } from "./api.js";
import { demoState } from "./demo.js";
import HelpSheet from "./HelpSheet.jsx";
import RadarBackground from "./RadarBackground.jsx";
import Tagline from "./Tagline.jsx";

// 업로드 아이콘: 애플 공유 아이콘(열린 상자 + 위 화살표) 느낌으로 직접 그린 것
function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="none">
      <path
        d="M12 14.5V3.5M8.25 7.25 12 3.5l3.75 3.75M8.5 10H7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7a2 2 0 0 0-2-2h-1.5"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const CHECK_HOLD_MS = 800;   // 분석이 끝나고 마지막 체크를 보여 주는 시간
const LEAVE_MS = 650;        // 화면이 사라지는 시간 (styles.css 의 .is-leaving 과 같게)
// 결재 화면에서 넘어온 수정안 이미지 주소 모양 (다른 주소는 받지 않는다)
const REANALYZE_PATH = /^\/api\/approvals\/[0-9a-f-]{36}\/regenerations\/\d{2,3}\.jpg$/;
let reanalyzeStarted = false;   // 개발 모드 StrictMode 에서 두 번 돌지 않게

const fmtSeconds = (sec) => (sec < 60 ? `${Math.floor(sec)}초` : `${Math.floor(sec / 60)}분 ${Math.floor(sec % 60)}초`);

// 단계별 진행 목록: 기다림(빈 원) · 진행 중(도는 고리) · 완료(체크) · 경고(!) · 실패(×) · 건너뜀(–)
function StageList({ job, starts }) {
  const now = Date.now();
  return (
    <div className="stage-panel" role="status" aria-live="polite">
      <ol className="stage-list">
        {job.stages.map((st) => {
          const live = st.status === "running" && starts[st.key] ? (now - starts[st.key]) / 1000 : null;
          const sec = st.seconds ?? live;
          return (
            <li key={st.key} className={`stage is-${st.status}`}>
              <span className="stage-mark" aria-hidden="true" />
              <span className="stage-label">{st.label}</span>
              <span className="stage-detail">
                {st.detail ?? (st.status === "running" ? "진행 중" : "")}
              </span>
              <span className="stage-time">{sec != null ? fmtSeconds(sec) : ""}</span>
            </li>
          );
        })}
      </ol>
      <p className="stage-total">
        {job.status === "running" ? "분석 중" : job.status === "done" ? "분석 완료" : "분석 실패"} · {fmtSeconds(
          job.status === "running" ? job.elapsed + (now - (job.__seen ?? now)) / 1000 : job.elapsed)}
      </p>
    </div>
  );
}

// 로고 아래 큰 문구에 띄울 진행 상황 (단계별 문장은 여기서 고친다)
const STAGE_STATUS = {
  preprocess: "이미지를 준비하는 중입니다",
  detect: "위험 요소를 찾는 중입니다",
  retrieve: "역사·문화 맥락을 찾는 중입니다",
  judge: "논란 가능성을 판단하는 중입니다",
  approval: "결재 대기 목록에 올리는 중입니다",
};

function statusText(job, uploading) {
  if (job?.status === "error") return { text: "분석에 실패했습니다", tone: "error" };
  if (job?.status === "done") return { text: "분석이 끝났습니다", tone: "done" };
  if (job) {
    const running = job.stages.find((st) => st.status === "running");
    return { text: running ? (STAGE_STATUS[running.key] ?? `${running.label} 중입니다`) : "분석 중입니다", tone: "running" };
  }
  return uploading ? { text: "이미지를 올리는 중입니다", tone: "running" } : null;
}

// 서버가 작업을 받기 전(업로드·전처리 중)에 먼저 보여 줄 단계 목록 (backend/s1_input/analyze.py 의 STAGES 와 같게)
const STAGES = [
  ["preprocess", "업로드 · 전처리"],
  ["detect", "위험 요소 탐지"],
  ["retrieve", "역사·문화 맥락 검색"],
  ["judge", "판결"],
  ["approval", "결재 등록"],
];
const pendingJob = () => ({
  id: null, status: "running", elapsed: 0, error: null, result: null, __seen: Date.now(),
  stages: STAGES.map(([key, label], i) => ({ key, label, status: i === 0 ? "running" : "pending", seconds: null, detail: null })),
});
// 실패하면 진행 중이던 단계를 실패로 바꿔 둔다
const failJob = (job) => job && ({
  ...job, status: "error",
  stages: job.stages.map((st) => (st.status === "running" ? { ...st, status: "error" } : st)),
});

const DEMO = demoState();   // 개발용 ?demo 미리보기 (demo.js)

function App() {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [notice, setNotice] = useState(DEMO?.notice ?? "");
  const [uploading, setUploading] = useState(DEMO?.uploading ?? false);
  const [job, setJob] = useState(DEMO?.job ?? null);
  const [leaving, setLeaving] = useState(false);   // 결재 화면으로 넘어가며 사라지는 중
  const [, setTick] = useState(0);
  const uploadRequestRef = useRef(0);
  const stageStartRef = useRef({});

  // 분석 중에는 1초마다 다시 그려 경과 시간을 갱신한다
  useEffect(() => {
    if (!uploading) return undefined;
    const id = setInterval(() => setTick((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, [uploading]);

  const acceptFile = (nextFile) => {
    if (uploading) return;                   // 분석 중에는 새 파일을 받지 않는다
    setNotice("");
    if (!nextFile) return;
    const fileExtension = nextFile.name
      .slice(nextFile.name.lastIndexOf("."))
      .toLowerCase();
    const supportedTypes = [
      "image/jpeg",
      "image/png",
      "image/webp",
      "image/heic",
      "image/heif",
      "application/pdf",
    ];
    const supportedExtensions = [
      ".jpg",
      ".jpeg",
      ".png",
      ".webp",
      ".heic",
      ".heif",
      ".pdf",
    ];
    if (
      !supportedTypes.includes(nextFile.type) &&
      !supportedExtensions.includes(fileExtension)
    ) {
      setNotice("PNG, JPG, WEBP, HEIC, HEIF 이미지 또는 PDF 파일을 선택해 주세요.");
      return;
    }
    if (nextFile.size > 25 * 1024 * 1024) {
      setNotice("파일은 25MB 이하로 업로드해 주세요.");
      return;
    }
    uploadRequestRef.current += 1;
    setUploading(false);
    inspectImage(nextFile);
  };

  // 결재 화면의 '이 이미지로 다시 검사' (/?reanalyze=/api/approvals/…/regenerations/NN.jpg)
  // 우리 서버의 수정안 이미지 주소만 받아서, 내려받은 뒤 평소 업로드와 똑같이 검사한다.
  useEffect(() => {
    const path = new URLSearchParams(window.location.search).get("reanalyze");
    if (!path || reanalyzeStarted) return;
    window.history.replaceState(null, "", "/");
    if (!REANALYZE_PATH.test(path)) return;
    reanalyzeStarted = true;
    fetch(`${API_BASE}${path}`)
      .then((r) => { if (!r.ok) throw new Error(); return r.blob(); })
      .then((blob) => acceptFile(new File([blob], "sos-수정안.jpg", { type: blob.type || "image/jpeg" })))
      .catch(() => setNotice("수정안 이미지를 불러오지 못했습니다. 내려받아서 직접 올려 주세요."));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const inspectImage = async (file) => {
    const requestId = ++uploadRequestRef.current;
    const current = () => uploadRequestRef.current === requestId;
    setUploading(true);
    setNotice("");
    setJob(pendingJob());                      // 서버 응답 전에도 단계 목록을 바로 띄운다
    stageStartRef.current = { preprocess: Date.now() };
    const formData = new FormData();
    formData.append("file", file);

    try {
      // 작업을 맡기고(파일 저장·전처리까지), 1초마다 단계별 진행 상황을 물어본다
      const response = await fetch(`${API_BASE}/analyze/jobs`, { method: "POST", body: formData });
      let state = await response.json();
      if (!response.ok) {
        throw new Error(typeof state.detail === "string" ? state.detail : "분석 요청에 실패했습니다.");
      }
      let misses = 0;
      while (current()) {
        trackStages(state);
        setJob({ ...state, __seen: Date.now() });   // 받은 시각 (사이 시간은 화면에서 센다)
        if (state.status !== "running") break;
        await sleep(1000);
        try {
          const r = await fetch(`${API_BASE}/analyze/jobs/${encodeURIComponent(state.id)}`);
          const next = await r.json();
          if (!r.ok) throw new Error(typeof next.detail === "string" ? next.detail : "진행 상황을 불러오지 못했습니다.");
          state = next;
          misses = 0;
        } catch (error) {
          misses += 1;                       // 잠깐 끊긴 건 다시 물어본다
          if (misses >= 5) throw error;
        }
      }
      if (!current()) return;
      if (state.status === "error") throw new Error(state.error || "분석 중 오류가 발생했습니다.");
      const result = state.result;
      if (!result?.verdict?.overall || typeof result.verdict.approver_summary !== "string") {
        throw new Error("분석 결과를 받지 못했습니다. 다시 시도해 주세요.");
      }
      if (result.approval_id) {
        // 마지막 체크가 찍히는 걸 보여 준 뒤, 화면 전체를 부드럽게 지우고 결재 화면으로
        await sleep(CHECK_HOLD_MS);
        if (!current()) return;
        setLeaving(true);
        await sleep(LEAVE_MS);
        if (current()) window.location.href = `/approval?id=${encodeURIComponent(result.approval_id)}`;
        return;
      }
      // 결재 등록이 안 됐어도 판결은 보여 준다
      setNotice(`${result.verdict.overall} — ${result.verdict.approver_summary} (결재 등록은 완료되지 않았습니다)`);
    } catch (error) {
      if (current()) {
        setJob(failJob);
        setNotice(error instanceof TypeError || error instanceof SyntaxError
          ? "분석에 실패했습니다. 서버 연결을 확인한 뒤 다시 시도해 주세요."
          : error.message);
      }
    } finally {
      if (current()) setUploading(false);
    }
  };

  // 단계가 처음 '진행 중'이 된 시각을 기억해 두고, 화면에서 그 단계의 경과 시간을 센다
  const trackStages = (state) => {
    for (const st of state.stages) {
      if (st.status === "running" && !stageStartRef.current[st.key]) stageStartRef.current[st.key] = Date.now();
    }
  };

  return (
    <div
      id="top"
      className={`single-page${leaving ? " is-leaving" : ""}`}
      // 화면 어디에 끌어다 놓아도 업로드된다 (가운데 원은 끌어오는 동안 강조만)
      onDragOver={(event) => {
        event.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false);
      }}
      onDrop={(event) => {
        event.preventDefault();
        setDragging(false);
        acceptFile(event.dataTransfer.files?.[0]);
      }}
    >
      <RadarBackground slow={uploading} />
      <header className="top-logo">
        <h1><img src="/logo.png" alt="SOS" /></h1>
      </header>
      <HelpSheet />
      <Tagline status={statusText(job, uploading)} />
      <main className="single-main">
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/heic,image/heif,application/pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.pdf"
          onChange={(event) => { acceptFile(event.target.files?.[0]); event.target.value = ""; }}
          hidden
        />
        {job ? (
          // 파일을 올리면 가운데 원 자리에 단계별 진행 목록이 뜬다
          <div className="center-stage">
            <StageList job={job} starts={stageStartRef.current} />
          </div>
        ) : (
          <div
            className={`drop-zone${dragging ? " is-dragging" : ""}`}
            onClick={() => inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") inputRef.current?.click(); }}
            aria-label="검사할 이미지 선택 또는 끌어다 놓기"
          >
            <span className="upload-icon">
              <UploadIcon />
            </span>
            <h2>이미지 업로드</h2>
          </div>
        )}
        {(notice || (job && !uploading)) && (
          <div className="below-circle">
            {notice && (
              <p className={`upload-notice${job?.status === "error" ? " is-error" : ""}`} role="status">
                {notice}
              </p>
            )}
            {job && !uploading && (
              <button type="button" className="retry-button" onClick={() => inputRef.current?.click()}>
                다른 이미지 올리기
              </button>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

export default App;
