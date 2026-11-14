import { useEffect, useRef, useState } from "react";
import { API_BASE } from './api.js'

const titleLineOne = "광고 너머의 맥락까지,";
const titleLineTwoHighlight = "민감 요소";
const titleLineTwoRest = "를 먼저 살펴보세요.";
const titleLength = Array.from(
  `${titleLineOne}${titleLineTwoHighlight}${titleLineTwoRest}`,
).length;

const criteria = [
  ["고정관념", "성별 · 직업 · 지역 재현"],
  ["차별과 혐오", "배제 · 비하 표현 탐지"],
  ["문화적 상징", "종교 · 전통의 맥락"],
  ["역사적 맥락", "사건 · 상징의 민감성"],
  ["다양성과 포용", "세대 · 신체 · 정체성"],
  ["대상화", "인물 묘사와 시선"],
];

function Brand({ footer = false }) {
  return (
    <a
      className={`brand${footer ? " brand-footer" : ""}`}
      href="#top"
      aria-label="SOS 홈"
    >
      <span className="brand-symbol">S</span>
      <strong>SOS</strong>
      {!footer && (
        <span className="brand-caption">SOCIAL CONTEXT CHECK FOR ADS</span>
      )}
    </a>
  );
}

function UploadIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" fill="none">
      <path
        d="M12 15V4m0 0L8 8m4-4 4 4M5 14v5h14v-5"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function App() {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [dragging, setDragging] = useState(false);
  const [notice, setNotice] = useState("");
  const [uploading, setUploading] = useState(false);
  const [analysis, setAnalysis] = useState(null)
  const [metadata, setMetadata] = useState({ text: '', post_date: '', channel: '', target_country: 'KR' })
  const uploadRequestRef = useRef(0);
  const [typedChars, setTypedChars] = useState(0);

  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview)
    }
  }, [preview])

  const updateMetadata = (event) => {
    setMetadata((current) => ({ ...current, [event.target.name]: event.target.value }))
    setAnalysis(null)
    setNotice('')
  }

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setTypedChars(titleLength);
      return undefined;
    }
    if (typedChars >= titleLength) return undefined;

    const timer = window.setTimeout(
      () => setTypedChars((count) => count + 1),
      65,
    );
    return () => window.clearTimeout(timer);
  }, [typedChars]);

  const lineOneChars = Array.from(titleLineOne);
  const highlightChars = Array.from(titleLineTwoHighlight);
  const restChars = Array.from(titleLineTwoRest);
  const lineTwoProgress = Math.max(0, typedChars - lineOneChars.length);
  const visibleHighlight = highlightChars.slice(0, lineTwoProgress).join("");
  const visibleRest = restChars
    .slice(0, Math.max(0, lineTwoProgress - highlightChars.length))
    .join("");

  const acceptFile = (nextFile) => {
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
    setAnalysis(null)
    setFile(nextFile);
    setPreview(URL.createObjectURL(nextFile));
  };

  const inspectImage = async () => {
    if (!file) {
      inputRef.current?.click();
      return;
    }

    const requestId = ++uploadRequestRef.current;
    setUploading(true);
    setNotice("");
    setAnalysis(null)
    const formData = new FormData();
    formData.append("file", file);
    for (const [name, value] of Object.entries(metadata)) {
      if (value.trim()) formData.append(name, value.trim())
    }

    try {
      const response = await fetch(`${API_BASE}/analyze`, {
        method: "POST",
        body: formData,
      });

      const result = await response.json()
      if (!response.ok) {
        throw new Error(typeof result.detail === 'string' ? result.detail : '분석 요청에 실패했습니다.')
      }
      if (!result.verdict?.overall || typeof result.verdict?.approver_summary !== 'string') {
        throw new Error('분석 결과를 받지 못했습니다. 다시 시도해 주세요.')
      }
      if (uploadRequestRef.current === requestId) setAnalysis(result)
    } catch (error) {
      if (uploadRequestRef.current === requestId) {
        setNotice(error instanceof TypeError || error instanceof SyntaxError
          ? '분석에 실패했습니다. 서버 연결을 확인한 뒤 다시 시도해 주세요.'
          : error.message)
      }
    } finally {
      if (uploadRequestRef.current === requestId) setUploading(false);
    }
  };

  return (
    <div id="top">
      <header className="site-header">
        <div className="header-inner">
          <Brand />
          <nav className="main-nav" aria-label="주요 메뉴">
            <a href="#image-check">이미지 검사</a>
            <a href="#criteria">검토 기준</a>
            <a href="#principles">분석 원칙</a>
          </nav>
          <a className="header-cta" href="#image-check">
            이미지 검사하기
          </a>
        </div>
      </header>

      <main>
        <section className="hero" aria-labelledby="hero-title">
          <div className="hero-content">
            <h1
              id="hero-title"
              aria-label={`${titleLineOne} ${titleLineTwoHighlight}${titleLineTwoRest}`}
            >
              <span aria-hidden="true">
                {lineOneChars.slice(0, typedChars).join("")}
                {typedChars < lineOneChars.length && (
                  <i className="is-typing" aria-hidden="true" />
                )}
                <br />
                <span>{visibleHighlight}</span>
                {visibleRest}
                {typedChars >= lineOneChars.length && (
                  <i
                    className={typedChars < titleLength ? "is-typing" : ""}
                    aria-hidden="true"
                  />
                )}
              </span>
            </h1>
            <p className="hero-description">
              고정관념, 차별적 표현, 문화적 상징과 역사적 맥락처럼 놓치기 쉬운
              사회·문화적 요소를 AI가
              <br className="desktop-break" />
              여러 관점에서 살펴보고 알려드려요.
            </p>
          </div>
        </section>

        <section
          className="checker-section"
          id="image-check"
          aria-label="이미지 맥락 검사"
        >
          <div className="checker-layout">
            <div className="upload-card">
              <div className="card-heading">
                <span className="heading-icon">
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <rect x="4" y="4" width="16" height="16" rx="2" />
                    <circle cx="9" cy="9" r="1.5" />
                    <path d="m20 15-5-5L5 20" />
                  </svg>
                </span>
                <div>
                  <strong>새 이미지 맥락 검사</strong>
                  <span>Social &amp; cultural context review</span>
                </div>
              </div>
              <div
                className={`drop-zone${dragging ? " is-dragging" : ""}${preview ? " has-preview" : ""}`}
                onDragOver={(event) => {
                  event.preventDefault();
                  setDragging(true);
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(event) => {
                  event.preventDefault();
                  setDragging(false);
                  acceptFile(event.dataTransfer.files?.[0]);
                }}
                onClick={() => inputRef.current?.click()}
                role="group"
                aria-label="검사할 이미지 선택 또는 끌어다 놓기"
              >
                {preview ? (
                  <div className="preview-wrap">
                    {file && /\.(jpe?g|png|webp)$/i.test(file.name) ? (
                      <img src={preview} alt="검사할 이미지 미리보기" />
                    ) : (
                      <div className="pdf-preview" aria-label="파일 형식">
                        <span>{file?.name.split(".").pop().toUpperCase()}</span>
                      </div>
                    )}
                    <div className="preview-name">{file?.name}</div>
                    <button
                      className="remove-image"
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        uploadRequestRef.current += 1;
                        setUploading(false);
                        setFile(null);
                        setPreview("");
                        setNotice("");
                        setAnalysis(null)
                        if (inputRef.current) inputRef.current.value = ''
                      }}
                    >
                      이미지 제거
                    </button>
                  </div>
                ) : (
                  <>
                    <span className="upload-icon">
                      <UploadIcon />
                    </span>
                    <h2>살펴볼 이미지를 업로드하세요</h2>
                    <p>게시물, 뉴스, 콘텐츠 이미지를 끌어다 놓으세요</p>
                    <button
                      className="file-button"
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        inputRef.current?.click();
                      }}
                    >
                      파일에서 선택
                    </button>
                    <small>PNG, JPG, WEBP, HEIC, HEIF, PDF · 최대 25MB</small>
                  </>
                )}
                <input
                  ref={inputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp,image/heic,image/heif,application/pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.pdf"
                  onChange={(event) => acceptFile(event.target.files?.[0])}
                  hidden
                />
              </div>
              <form onSubmit={(event) => { event.preventDefault(); inspectImage() }}>
                <fieldset className="analysis-fields" disabled={uploading}>
                  <legend>게시 정보 (선택)</legend>
                  <label className="analysis-copy">
                    마케팅 문구
                    <textarea name="text" value={metadata.text} onChange={updateMetadata} rows={2}
                      placeholder="이미지와 함께 게시할 문구를 입력하세요." />
                  </label>
                  <label>
                    게시일
                    <input type="date" name="post_date" value={metadata.post_date} onChange={updateMetadata} />
                  </label>
                  <label>
                    게시 채널
                    <input name="channel" value={metadata.channel} onChange={updateMetadata} placeholder="예: SNS, 현수막" />
                  </label>
                  <label>
                    대상 국가 코드
                    <input name="target_country" value={metadata.target_country} onChange={updateMetadata}
                      maxLength={2} pattern="[A-Za-z]{2}" placeholder="KR" />
                  </label>
                </fieldset>
                <button
                  className="inspect-button"
                  type="submit"
                  disabled={uploading}
                  aria-busy={uploading}
                >
                  <span aria-hidden="true">✧</span>{" "}
                  {uploading
                    ? "맥락 분석 중..."
                    : file
                      ? "이미지 검사하기"
                      : "이미지를 선택하고 검사하기"}
                </button>
              </form>
              {uploading && <p className="analysis-progress" role="status">탐지·맥락 검색·판결을 진행하고 있습니다. 약 2~5분 걸릴 수 있습니다.</p>}
              {notice && (
                <p
                  className="upload-notice"
                  role="status"
                >
                  {notice}
                </p>
              )}
              {analysis && (
                <section className="analysis-result" aria-label="분석 결과" aria-live="polite">
                  <h2>{analysis.verdict.overall}</h2>
                  <p>{analysis.verdict.approver_summary}</p>
                  {!!analysis.warnings?.length && (
                    <ul>{analysis.warnings.map((warning, index) => <li key={index}>{warning}</li>)}</ul>
                  )}
                  {analysis.approval_id ? (
                    <a className="approval-link" href={`/approval?id=${encodeURIComponent(analysis.approval_id)}`}>결재 화면으로 이동</a>
                  ) : (
                    <p>결재 등록이 완료되지 않았습니다. 아래 분석 내용을 확인해 주세요.</p>
                  )}
                  <details>
                    <summary>분석 상세 결과</summary>
                    {(analysis.verdict.findings ?? []).map((finding) => (
                      <article key={finding.id}>
                        <h3>{finding.title} · {finding.status}</h3>
                        <p>{finding.problem}</p>
                        <p>{finding.explanation}</p>
                        {finding.suggestion && <p>수정 제안: {finding.suggestion}</p>}
                        <ul>{(finding.evidence ?? []).map((source) => <li key={source.id}>{source.title}{source.source && ` · ${source.source}`}</li>)}</ul>
                      </article>
                    ))}
                    {(analysis.verdict.notes ?? []).map((note, index) => <p key={index}>{note}</p>)}
                  </details>
                </section>
              )}
            </div>

            <aside className="context-card">
              <p className="section-kicker">CONTEXT LENS</p>
              <h2>
                한 장의 이미지도
                <br />
                보는 관점은 다양하니까
              </h2>
              <p className="context-description">
                단순 유해성 판별이 아니라 이미지가 놓일 사회적 맥락과 문화적
                배경을 함께 살펴봅니다.
              </p>
              <ol className="lens-list">
                <li>
                  <span>01</span>누군가를 고정된 모습으로 그리는지
                </li>
                <li>
                  <span>02</span>문화와 종교의 의미를 왜곡하지는 않는지
                </li>
                <li>
                  <span>03</span>특정 집단을 배제하거나 대상화하지는 않는지
                </li>
              </ol>
              <div className="context-note">
                결과는 정답이 아닌 검토가 필요한 관점을 제안합니다.
              </div>
            </aside>
          </div>
        </section>

        <section className="criteria-section" id="criteria">
          <div className="criteria-inner">
            <p className="section-kicker">SOCIAL &amp; CULTURAL LENS</p>
            <h2>더 많은 관점으로, 더 신중하게</h2>
            <p className="criteria-description">
              표현의 의도뿐 아니라 받아들이는 사람과 시대적·문화적 맥락까지 함께
              살펴봅니다.
            </p>
            <div className="criteria-grid">
              {criteria.map(([title, description], index) => (
                <article className="criterion-card" key={title}>
                  <span className="criterion-number">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <h3>{title}</h3>
                  <p>{description}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="principles-section" id="principles">
          <div className="principles-inner">
            <p className="section-kicker">OUR PRINCIPLES</p>
            <h2>분석 원칙</h2>
            <ul className="principles-list">
              <li>이미지가 놓인 사회·문화적 맥락을 함께 살펴봅니다.</li>
              <li>다양한 관점에서 검토가 필요한 요소를 제안합니다.</li>
              <li>분석 결과를 정답이나 자동 판정으로 단정하지 않습니다.</li>
              <li>최종 판단은 사람의 검토를 통해 이루어집니다.</li>
            </ul>
          </div>
        </section>
      </main>

      <footer className="site-footer">
        <div className="footer-inner">
          <Brand footer />
          <p>
            SOS는 잠재적 관점을 제안하며, 사회·문화적 맥락에 대한 최종 판단을
            대신하지 않습니다.
          </p>
          <span>© 2025 SOS</span>
        </div>
      </footer>
    </div>
  );
}

export default App;
