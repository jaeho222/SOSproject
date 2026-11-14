import { useEffect, useRef, useState } from "react";

// 오른쪽 위 ? 버튼 → 아래에서 올라오는 유리 시트 (애플 시트 느낌)
// 닫기: × 버튼 · 바깥 누르기 · Esc
const CLOSE_MS = 320;   // 닫히는 애니메이션 시간 (styles.css 의 .help-sheet.is-closing 과 같게)

const STEPS = [
  ["이미지 올리기", "광고 이미지나 PDF를 가운데 원에 끌어다 놓거나 눌러서 고릅니다. PNG · JPG · WEBP · HEIC · PDF, 25MB 이하."],
  ["자동 분석", "이미지 속 요소와 글자를 찾고, 맥락 DB에서 출처가 있는 근거를 찾아 판결합니다. 보통 1~2분 걸립니다."],
  ["사람이 결재", "결재 화면에서 지적 위치와 근거를 보고 승인 · 반려 · 수정 요청 중 하나를 고릅니다."],
];

// README 의 판결 정의
const VERDICTS = [
  ["risk", "위험 후보", "검증된 근거가 붙은 지적이 있습니다."],
  ["review", "추가 검토 필요", "근거를 확인하지 못했거나 분석 중 어느 단계가 실패했습니다. 실패를 '미발견'으로 넘기지 않습니다."],
  ["clear", "특이 위험 미발견", "근거가 있는 위험을 찾지 못했습니다. 위험이 없다는 보증은 아닙니다."],
];

const LIMITS = [
  "AI는 논란이 될 수 있는 후보를 찾고 근거를 붙일 뿐, 최종 판단은 결재자가 합니다.",
  "근거 DB에서 확인되지 않은 지적은 확정하지 않고 '추가 검토 필요'로 돌립니다.",
  "게시 날짜를 받지 않기 때문에, 날짜 때문에만 문제가 되는 경우(예: 기념일 당일 게시)는 검사하지 않습니다.",
];

export default function HelpSheet() {
  const [open, setOpen] = useState(false);
  const [closing, setClosing] = useState(false);
  const closeRef = useRef(null);
  const buttonRef = useRef(null);

  const close = () => {
    if (closing) return;
    setClosing(true);
    setTimeout(() => {
      setOpen(false);
      setClosing(false);
      buttonRef.current?.focus();
    }, CLOSE_MS);
  };

  useEffect(() => {
    if (!open) return undefined;
    closeRef.current?.focus();
    const onKey = (e) => { if (e.key === "Escape") close(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <>
      <button
        ref={buttonRef}
        type="button"
        className="help-button"
        aria-label="도움말"
        aria-haspopup="dialog"
        onClick={(e) => { e.stopPropagation(); setOpen(true); }}
      >
        {/* 애플 questionmark.circle 느낌으로 직접 그린 아이콘 (SF Symbols 는 라이선스상 안 씀) */}
        <svg viewBox="0 0 24 24" aria-hidden="true" fill="none">
          <circle cx="12" cy="12" r="9.25" stroke="currentColor" strokeWidth="1.5" />
          <path
            d="M9.6 9.4a2.45 2.45 0 1 1 3.55 2.2c-.7.35-1.15.95-1.15 1.7v.45"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <circle cx="12" cy="16.85" r="1" fill="currentColor" />
        </svg>
      </button>
      {open && (
        <div className={`help-backdrop${closing ? " is-closing" : ""}`} onClick={close}>
          <section
            className={`help-sheet${closing ? " is-closing" : ""}`}
            role="dialog"
            aria-modal="true"
            aria-labelledby="help-title"
            onClick={(e) => e.stopPropagation()}
          >
            <span className="help-grabber" aria-hidden="true" />
            <button ref={closeRef} type="button" className="help-close" aria-label="닫기" onClick={close}>×</button>

            <p className="help-eyebrow">SOS — Sensor of Sensitivity</p>
            <h2 id="help-title">AI가 만든 마케팅 자료를,<br />승인 전에 한 번 더.</h2>
            <p className="help-lead">
              AI로 만든 광고 이미지가 한국의 역사 · 사회 · 문화 맥락에서 논란이 될 위험이 있는지,
              사람이 승인하기 전에 점검합니다.
            </p>

            <h3>어떻게 쓰나요</h3>
            <ol className="help-steps">
              {STEPS.map(([title, text], i) => (
                <li key={title}>
                  <span className="help-step-num">{i + 1}</span>
                  <div><strong>{title}</strong><p>{text}</p></div>
                </li>
              ))}
            </ol>

            <h3>판결은 세 가지입니다</h3>
            <ul className="help-verdicts">
              {VERDICTS.map(([key, title, text]) => (
                <li key={key} className={`is-${key}`}>
                  <span className="help-pill">{title}</span>
                  <p>{text}</p>
                </li>
              ))}
            </ul>

            <h3>알아 두세요</h3>
            <ul className="help-limits">
              {LIMITS.map((t) => <li key={t}>{t}</li>)}
            </ul>
          </section>
        </div>
      )}
    </>
  );
}
