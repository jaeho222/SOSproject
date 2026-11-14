import { useEffect, useState } from "react";

// SOS 로고와 업로드 원 사이 문구: 한 문장씩 나타났다가 사라지며 돌아간다.
// 파일을 올리면 돌던 문구 대신 지금 진행 중인 단계를 보여 준다
// (status = { text, tone: "running" | "done" | "error" }, App.jsx 의 statusText).
const PHRASES = [
  "광고 속 역사·문화 리스크를 찾아줍니다.",
  "논란이 될 수 있는 표현을 찾아줍니다.",
  "게시 전에 놓친 맥락을 찾아줍니다.",
];
const CYCLE_MS = 3200;   // 한 문장이 나타나서 사라질 때까지 (styles.css 의 tagline-fade 와 같게)

export default function Tagline({ status = null }) {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    if (status) return undefined;           // 진행 상황을 보여 주는 동안은 멈춘다
    const id = setInterval(() => setIndex((i) => (i + 1) % PHRASES.length), CYCLE_MS);
    return () => clearInterval(id);
  }, [status]);

  return (
    <p className="tagline" aria-live="polite">
      {status ? (
        <span key={`s:${status.text}`} className={`tagline-text is-status is-${status.tone}`}>
          {status.text}
          {status.tone === "running" && (
            // 점 세 개가 하나씩 떠오르며 찍히고, 다 찍히면 같이 사라진다 (styles.css 의 tagline-dot)
            <span className="tagline-dots" aria-hidden="true"><i>.</i><i>.</i><i>.</i></span>
          )}
        </span>
      ) : (
        <span key={index} className="tagline-text">{PHRASES[index]}</span>
      )}
    </p>
  );
}
