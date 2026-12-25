"use client";
import { useEffect, useState } from "react";

// SOS 로고와 업로드 원 사이 문구: 한 문장씩 나타났다가 사라지며 돌아간다.
// 파일을 올리면 돌던 문구 대신 지금 진행 중인 단계를 보여 준다.
const PHRASES = [
  "광고 속 역사·문화 리스크를 찾아줍니다.",
  "논란이 될 수 있는 표현을 찾아줍니다.",
  "게시 전에 놓친 맥락을 찾아줍니다.",
];
const CYCLE_MS = 3200;   // home.css 의 tagline-fade 와 같게

export type TaglineStatus = { text: string; tone: "running" | "done" | "error" };

export default function Tagline({ status }: { status: TaglineStatus | null }) {
  const [index, setIndex] = useState(0);
  const idle = !status;

  useEffect(() => {
    // 움직임 줄이기 설정이면 첫 문장을 그대로 둔다
    if (!idle || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    const id = setInterval(() => setIndex((i) => (i + 1) % PHRASES.length), CYCLE_MS);
    return () => clearInterval(id);
  }, [idle]);

  return (
    <>
      <p className="tagline" aria-hidden={status ? true : undefined}>
        {status ? (
          <span key={`s:${status.text}`} className={`tagline-text is-status is-${status.tone}`}>
            {status.text}
            {status.tone === "running" && <span className="tagline-dots"><i>.</i><i>.</i><i>.</i></span>}
          </span>
        ) : (
          <span key={index} className="tagline-text">{PHRASES[index]}</span>
        )}
      </p>
      {/* 돌아가는 문구는 읽지 않고, 단계가 바뀔 때만 스크린리더에 알린다 */}
      <p className="sr-only" role="status">{status?.text ?? ""}</p>
    </>
  );
}
