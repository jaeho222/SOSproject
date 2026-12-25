"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { send, type Evidence, type Review, type Status } from "@/lib/api";
import { EASY_TO_FIX, HARD_TO_REVERT } from "@/lib/channels";
import { saveName, useSavedName } from "@/lib/name";
import EvidenceItem from "./EvidenceItem";

const ACCEPT = ".pdf,.png,.jpg,.jpeg,.webp,.heic,.heif";

function FieldRow({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div className="grid border-b border-line sm:grid-cols-[8rem_1fr]">
      <label htmlFor={htmlFor} className="bg-form px-3 py-2.5 font-semibold">
        {label}
      </label>
      <div className="p-2">{children}</div>
    </div>
  );
}

export default function UploadForm({ from, status }: { from: Review | null; status: Status }) {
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
        if (!stale) setFound(null); // 미리보기일 뿐이라 실패해도 올리는 데는 지장이 없다
      }
    }, 400);
    return () => {
      stale = true;
      clearTimeout(id);
    };
  }, [text, date]);

  function choose(f: File | undefined) {
    if (!f) return;
    setError("");
    if (!ACCEPT.split(",").some((x) => f.name.toLowerCase().endsWith(x))) return setError("PDF, PNG, JPG, WEBP, HEIC 파일만 올릴 수 있어요.");
    if (f.size > 25 * 1024 * 1024) return setError("파일은 25MB까지 올릴 수 있어요.");
    setFile(f);
    setPreview(/\.(png|jpe?g|webp)$/i.test(f.name) ? URL.createObjectURL(f) : "");
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, ""));
  }

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!file) return setError("검수할 파일을 골라 주세요.");
    const form = new FormData(e.currentTarget);
    form.set("file", file);
    if (from) form.set("parent_id", from.id);
    setBusy(true);
    setError("");
    try {
      const made = await send<{ id: string }>("/reviews", form);
      saveName(String(form.get("requester")));
      router.push(`/reviews/${made.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const missing = [!status.detect && "이미지 분석(GEMINI_API_KEY)", !status.judge && "판결(ANTHROPIC_API_KEY)"].filter(Boolean);
  return (
    <div className="mt-5 grid items-start gap-6 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
      <form onSubmit={submit} className="sheet">
        <div
          className="border-b border-line p-4"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            choose(e.dataTransfer.files[0]);
          }}
        >
          <input ref={input} id="file" type="file" accept={ACCEPT} className="sr-only" tabIndex={-1} aria-label="검수할 파일" onChange={(e) => choose(e.target.files?.[0])} />
          <div className="flex min-h-40 flex-wrap items-center gap-5 border border-dashed border-mute p-4">
            {preview && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={preview} alt="" className="max-h-44 max-w-36 border border-line" />
            )}
            <div>
              <button type="button" className="btn" onClick={() => input.current?.click()}>
                {file ? "다른 파일 고르기" : "파일 고르기"}
              </button>
              <p className="mt-2 font-semibold">{file ? file.name : "여기에 끌어다 놓아도 돼요"}</p>
              <p className="text-[13px] text-mute">PDF, PNG, JPG, WEBP, HEIC. 25MB까지, PDF는 20쪽까지</p>
            </div>
          </div>
        </div>
        <FieldRow label="제목" htmlFor="title">
          <input id="title" name="title" className="field" required maxLength={80} value={title} onChange={(e) => setTitle(e.target.value)} />
        </FieldRow>
        <FieldRow label="올리는 사람" htmlFor="requester">
          <input id="requester" name="requester" className="field" required maxLength={40} autoComplete="name" value={name ?? saved} onChange={(e) => setName(e.target.value)} />
        </FieldRow>
        <FieldRow label="마케팅 문구" htmlFor="text">
          <textarea id="text" name="text" className="field" rows={3} maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} aria-describedby="text-help" />
          <p id="text-help" className="text-[13px] text-mute">
            이미지와 함께 올릴 글이 있으면 적어 주세요.
          </p>
        </FieldRow>
        <FieldRow label="게시 예정일" htmlFor="post_date">
          <input id="post_date" name="post_date" type="date" className="field max-w-52" value={date} onChange={(e) => setDate(e.target.value)} aria-describedby="date-help" />
          <p id="date-help" className="text-[13px] text-mute">
            비워 두면 기념일과 겹치는지 확인하지 못해요.
          </p>
        </FieldRow>
        <FieldRow label="채널" htmlFor="channel">
          <select id="channel" name="channel" className="field max-w-52" defaultValue={from?.channel ?? ""} aria-describedby="channel-help">
            <option value="">미정</option>
            <optgroup label="게시한 뒤 고치기 어려움">
              {HARD_TO_REVERT.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </optgroup>
            <optgroup label="바로 고칠 수 있음">
              {EASY_TO_FIX.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </optgroup>
          </select>
          <p id="channel-help" className="text-[13px] text-mute">
            고치기 어려운 채널은 위험도를 한 단계 올려요.
          </p>
        </FieldRow>
        <FieldRow label="대상 국가" htmlFor="target_country">
          <input id="target_country" name="target_country" className="field max-w-24 uppercase" defaultValue={from?.target_country ?? "KR"} required pattern="[A-Za-z]{2}" maxLength={2} title="KR처럼 두 글자 국가 코드" />
        </FieldRow>
        <div className="p-4">
          <button className="btn btn-main w-full sm:w-auto" disabled={busy}>
            {busy ? "올리는 중" : "검수 맡기기"}
          </button>
          {error && (
            <p role="alert" className="mt-3 font-semibold text-pen">
              {error}
            </p>
          )}
        </div>
      </form>

      <div className="space-y-5">
        {(!status.worker || missing.length > 0) && (
          <section className="sheet p-4" aria-labelledby="ready">
            <h2 id="ready" className="font-bold">
              지금은 일부만 검수할 수 있어요
            </h2>
            <p className="mt-1 text-[14px]">
              {status.worker
                ? `${missing.join(", ")} 키가 없어요. 올리면 표현 사전과 기념일만 확인하고 '추가 검토 필요'로 결재함에 올라가요.`
                : "워커가 꺼져 있어요. 올린 문서는 접수만 되고, docker compose up worker로 켜면 검수를 시작해요."}
            </p>
          </section>
        )}
        <section className="sheet p-4" aria-labelledby="quick" aria-live="polite">
          <h2 id="quick" className="font-bold">
            문구와 날짜에서 바로 찾은 것
          </h2>
          {found === null && <p className="mt-1 text-mute">문구나 게시 예정일을 적으면 표현 사전, 과거 사례, 기념일과 맞춰 봐요.</p>}
          {found?.length === 0 && <p className="mt-1">겹치는 항목이 없어요. 이미지 속 요소는 올린 뒤에 확인해요.</p>}
          {!!found?.length && (
            <div className="mt-3 space-y-3">
              {found.map((e) => (
                <EvidenceItem key={e.id} evidence={e} />
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
