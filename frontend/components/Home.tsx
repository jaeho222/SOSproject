"use client";
import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { fetchReview, send, type Review, type Status } from "@/lib/api";
import { useSavedName } from "@/lib/name";
import { progressRows, progressText, secondsText } from "@/lib/progress";
import { ACCEPT, fileProblem } from "@/lib/upload";
import HelpSheet from "./HelpSheet";
import RadarBackground from "./RadarBackground";
import StageList from "./StageList";
import Tagline, { type TaglineStatus } from "./Tagline";

const CHECK_HOLD_MS = 800;   // 분석이 끝나고 마지막 체크를 보여 주는 시간
const LEAVE_MS = 650;        // 화면이 사라지는 시간 (home.css 의 .is-leaving 과 같게)
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

// 업로드 아이콘: 애플 공유 아이콘(열린 상자 + 위 화살표) 느낌으로 직접 그린 것
function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="none">
      <path d="M12 14.5V3.5M8.25 7.25 12 3.5l3.75 3.75M8.5 10H7a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7a2 2 0 0 0-2-2h-1.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** 올리기 전에 이 서버에서 어디까지 되는지. 다 되면 아무 말도 하지 않는다. */
function limitText(status: Status | null): string {
  if (!status) return "검사 서버에 연결하지 못했습니다. 잠시 뒤 새로고침해 주세요.";
  if (!status.worker) return "지금은 분석 서버가 꺼져 있습니다. 이미지를 올리면 분석하지 않고 접수만 합니다.";
  if (!status.detect || !status.judge) return "이 서버에는 AI 분석 키가 없습니다. 이미지를 올리면 AI 분석 없이 '추가 검토 필요'로 결재함에 올라갑니다.";
  return "";
}

/** idle: 업로드 원 · running: 진행 목록 · stopped: 끝났지만 결재 화면으로 넘기지 않고 이유를 알림 · error: 올리기나 읽기 실패 */
type Phase = "idle" | "running" | "stopped" | "error";

export default function Home({ status, watch }: { status: Status | null; watch: string | null }) {
  const router = useRouter();
  const name = useSavedName();
  const inputRef = useRef<HTMLInputElement>(null);
  const [phase, setPhase] = useState<Phase>(watch ? "running" : "idle");
  const [id, setId] = useState(watch);
  const [review, setReview] = useState<Review | null>(null);
  const [notice, setNotice] = useState("");
  const [dragging, setDragging] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [clock, setClock] = useState({ now: 0, start: 0, stages: {} as Record<string, number> });
  const running = phase === "running";
  const limit = limitText(status);

  // 분석 중에는 1초마다 경과 시간을 갱신한다. 단계의 시간은 화면에서 처음 본 때부터 센다.
  useEffect(() => {
    if (!running) return undefined;
    const tick = () => setClock((c) => ({ ...c, now: Date.now(), start: c.start || Date.now() }));
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [running]);

  // 맡긴 문서의 상태를 1초마다 물어본다
  useEffect(() => {
    if (!id) return undefined;
    let stopped = false;
    window.history.replaceState(null, "", "/");   // 뒤로 왔을 때 끝난 분석을 다시 보여 주지 않게
    (async () => {
      for (let misses = 0; !stopped; ) {
        let next: Review;
        try {
          next = await fetchReview(id);
          misses = 0;
        } catch (e) {
          misses += 1;   // 잠깐 끊긴 건 다시 물어본다
          if (misses >= 5 && !stopped) {
            setNotice((e as Error).message);
            setPhase("error");
            return;
          }
          await sleep(1000);
          continue;
        }
        if (stopped) return;
        setReview(next);
        setClock((c) => {
          const row = progressRows(next).find((r) => r.status === "running");
          return row && !c.stages[row.key] ? { ...c, stages: { ...c.stages, [row.key]: Date.now() } } : c;
        });
        if (next.status === "failed") {
          setNotice("파일을 열지 못했습니다. 깨졌거나 암호가 걸려 있는지 확인해 주세요.");
          setPhase("error");
          return;
        }
        if (next.status !== "analyzing") {
          const failed = next.stages.filter((s) => s.status === "failed").map((s) => s.key);
          if (failed.includes("detect") || failed.includes("judge")) {
            // AI가 보지 못한 문서를 분석한 것처럼 넘기지 않는다
            const what = failed.includes("detect") ? "이미지를 분석하지 못했습니다" : "판결을 마치지 못했습니다";
            const why = status && (!status.detect || !status.judge) ? "서버에 AI 분석 키가 없어 " : "";
            setNotice(`${why}${what}. 표현 사전과 기념일로 찾은 근거만 붙여 '추가 검토 필요'로 결재함에 올렸습니다.`);
            setPhase("stopped");
            return;
          }
          // 마지막 체크가 찍히는 걸 보여 준 뒤, 화면 전체를 부드럽게 지우고 결재 화면으로
          await sleep(CHECK_HOLD_MS);
          if (stopped) return;
          setLeaving(true);
          await sleep(LEAVE_MS);
          if (!stopped) router.push(`/reviews/${id}`);
          return;
        }
        await sleep(1000);
      }
    })();
    return () => { stopped = true; };
  }, [id, router, status]);

  async function accept(file: File | undefined) {
    if (running || !file) return;   // 분석 중에는 새 파일을 받지 않는다
    const problem = fileProblem(file);
    setNotice(problem);
    if (problem) return;
    setId(null);
    setReview(null);
    setClock({ now: Date.now(), start: Date.now(), stages: { preprocess: Date.now() } });
    setPhase("running");
    const form = new FormData();
    form.set("file", file);
    form.set("title", file.name.replace(/\.[^.]+$/, "").slice(0, 80) || "제목 없음");
    form.set("requester", name || "이름 없음");
    try {
      setId((await send<{ id: string }>("/reviews", form)).id);
    } catch (e) {
      setNotice((e as Error).message);
      setPhase("error");
    }
  }

  let tagline: TaglineStatus | null = null;
  if (running) tagline = review && review.status !== "analyzing" ? { text: "분석이 끝났습니다", tone: "done" } : { text: progressText(review), tone: "running" };
  if (phase === "stopped") tagline = { text: "직접 검토가 필요합니다", tone: "done" };
  if (phase === "error" && (review || id === null) && notice) tagline = { text: "분석에 실패했습니다", tone: "error" };

  const waiting = running && review?.stages.every((s) => s.status === "pending") && !status?.worker;
  const rows = progressRows(review).map((r) => (phase === "error" && r.status === "running" ? { ...r, status: "error" as const, detail: "" } : r));
  const live = Object.fromEntries(Object.entries(clock.stages).map(([k, t]) => [k, Math.max(0, (clock.now - t) / 1000)]));
  const elapsed = secondsText(Math.max(0, (clock.now - clock.start) / 1000));

  return (
    <div
      className={`single-page${leaving ? " is-leaving" : ""}`}
      // 화면 어디에 끌어다 놓아도 업로드된다 (가운데 원은 끌어오는 동안 강조만)
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false); }}
      onDrop={(e) => { e.preventDefault(); setDragging(false); accept(e.dataTransfer.files?.[0]); }}
    >
      <RadarBackground slow={running} />
      <header className="top-logo">
        <h1><Image src="/logo.png" alt="SOS" width={720} height={334} priority unoptimized /></h1>
      </header>
      <nav aria-label="바로가기"><Link href="/inbox" className="inbox-link">결재함</Link></nav>
      <HelpSheet />
      <section aria-label="안내"><Tagline status={tagline} /></section>
      <main className="single-main">
        <input ref={inputRef} type="file" accept={ACCEPT} aria-label="검사할 파일" hidden onChange={(e) => { accept(e.target.files?.[0]); e.target.value = ""; }} />
        {phase === "idle" ? (
          <button type="button" className={`drop-zone${dragging ? " is-dragging" : ""}`} aria-describedby={limit ? "limit" : undefined} onClick={() => inputRef.current?.click()}>
            <span className="upload-icon"><UploadIcon /></span>
            <span className="drop-zone-title">이미지 업로드</span>
          </button>
        ) : (
          // 파일을 올리면 가운데 원 자리에 단계별 진행 목록이 뜬다
          <div className="center-stage">
            <StageList rows={rows} live={live} total={running && clock.start ? `분석 중 · ${elapsed}` : undefined} />
          </div>
        )}
        <div className="below-circle">
          {notice && <p className={`upload-notice${phase === "stopped" ? "" : " is-error"}`} role="alert">{notice}</p>}
          {waiting && <p className="upload-notice">분석 서버가 꺼져 있어 접수만 했습니다. 서버를 켜면 이어서 분석하고, 문서는 결재함의 &lsquo;분석 중&rsquo;에서 볼 수 있습니다.</p>}
          {phase === "idle" && !notice && limit && <p className="upload-notice" id="limit">{limit}</p>}
          <div className="below-actions">
            {phase === "idle" && limit && status && <Link href="/inbox" className="retry-button">데모 문서로 결재해 보기</Link>}
            {phase === "stopped" && <Link href={`/reviews/${id}`} className="retry-button">결재 화면으로 이동</Link>}
            {(phase === "stopped" || waiting) && <Link href="/inbox" className="retry-button">데모 문서 보기</Link>}
            {(phase === "stopped" || phase === "error") && (
              <button type="button" className="retry-button" onClick={() => inputRef.current?.click()}>다른 이미지 올리기</button>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
