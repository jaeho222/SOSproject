"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { send, type Evidence, type Review } from "@/lib/api";
import { EASY_TO_FIX, HARD_TO_REVERT } from "@/lib/channels";
import { saveName, useSavedName } from "@/lib/name";
import { ACCEPT, fileProblem } from "@/lib/upload";
import EvidenceItem from "./EvidenceItem";

export default function UploadForm({ from }: { from: Review | null }) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const saved = useSavedName();
  const [name, setName] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [title, setTitle] = useState(from?.title ?? "");
  const [text, setText] = useState(from?.copy_text ?? "");
  const [date, setDate] = useState(from?.post_date ?? "");
  const [found, setFound] = useState<Evidence[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => () => URL.revokeObjectURL(preview), [preview]);

  // 문구나 날짜를 적으면 모델 없이 바로 찾을 수 있는 근거를 옆에 보여 준다
  useEffect(() => {
    let stale = false;
    const id = setTimeout(async () => {
      if (!text.trim() && !date) return setFound(null);
      try {
        const result = await send<Evidence[]>("/context/check", { text, post_date: date || null });
        if (!stale) setFound(result);
      } catch {
        if (!stale) setFound(null);   // 미리보기일 뿐이라 실패해도 올리는 데는 지장이 없다
      }
    }, 400);
    return () => {
      stale = true;
      clearTimeout(id);
    };
  }, [text, date]);

  function choose(f: File | undefined) {
    if (!f) return;
    const problem = fileProblem(f);
    setError(problem);
    if (problem) return;
    setFile(f);
    setPreview(/\.(png|jpe?g|webp)$/i.test(f.name) ? URL.createObjectURL(f) : "");
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, "").slice(0, 80));
  }

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!file) return setError("검사할 파일을 선택해 주세요.");
    const form = new FormData(e.currentTarget);
    form.set("file", file);
    if (from) form.set("parent_id", from.id);
    setBusy(true);
    setError("");
    try {
      const made = await send<{ id: string }>("/reviews", form);
      saveName(String(form.get("requester")));
      router.push(`/?review=${made.id}`);   // 첫 화면에서 분석 진행을 보여 준다
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="two-column">
      <form onSubmit={submit} className="approval-panel">
        <input ref={input} type="file" accept={ACCEPT} hidden aria-label="검사할 파일" onChange={(e) => choose(e.target.files?.[0])} />
        <div className="file-drop" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); choose(e.dataTransfer.files[0]); }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {preview && <img src={preview} alt="" />}
          <button type="button" className="pill-button" onClick={() => input.current?.click()}>{file ? "다른 파일 선택" : "파일 선택"}</button>
          <p>{file ? file.name : "여기에 끌어다 놓아도 됩니다"}<span className="form-help">PNG · JPG · WEBP · HEIC · PDF(20쪽까지), 25MB 이하</span></p>
        </div>
        <label className="form-row">
          <span className="form-label">제목</span>
          <input name="title" className="form-input" required maxLength={80} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="form-row">
          <span className="form-label">올리는 사람</span>
          <input name="requester" className="form-input" required maxLength={40} autoComplete="name" value={name ?? saved} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="form-row">
          <span className="form-label">마케팅 문구</span>
          <textarea name="text" className="form-input" rows={3} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <div className="form-pair">
          <label className="form-row">
            <span className="form-label">게시 예정일</span>
            <input name="post_date" type="date" className="form-input" value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <label className="form-row">
            <span className="form-label">채널</span>
            <select name="channel" className="form-input" defaultValue={from?.channel ?? ""}>
              <option value="">미정</option>
              <optgroup label="게시한 뒤 고치기 어려움">{HARD_TO_REVERT.map((c) => <option key={c}>{c}</option>)}</optgroup>
              <optgroup label="바로 고칠 수 있음">{EASY_TO_FIX.map((c) => <option key={c}>{c}</option>)}</optgroup>
            </select>
          </label>
          <label className="form-row">
            <span className="form-label">대상 국가</span>
            <input name="target_country" className="form-input" defaultValue={from?.target_country ?? "KR"} required pattern="[A-Za-z]{2}" maxLength={2} title="KR처럼 두 글자 국가 코드" />
          </label>
        </div>
        <p className="form-help">게시일을 비우면 기념일과 겹치는지 확인하지 못합니다. 게시한 뒤 고치기 어려운 채널은 위험도를 한 단계 올립니다.</p>
        <button className="regen-button" style={{ marginTop: 24 }} disabled={busy}>{busy ? "올리는 중" : "검사하기"}</button>
        {error && <p className="approval-warning" role="alert">{error}</p>}
      </form>

      <section className="approval-panel" aria-labelledby="quick" aria-live="polite">
        <h2 className="panel-title" id="quick">문구와 날짜에서 바로 찾은 근거</h2>
        {found === null && <p className="lead">문구나 게시 예정일을 적으면 표현 사전, 과거 사례, 기념일과 맞춰 봅니다. AI는 쓰지 않습니다.</p>}
        {found?.length === 0 && <p className="lead">겹치는 항목이 없습니다. 이미지 속 요소는 올린 뒤에 확인합니다.</p>}
        {found?.map((e) => <EvidenceItem key={e.id} evidence={e} />)}
      </section>
    </div>
  );
}
