import type { components } from "./schema";

type S = components["schemas"];
export type Row = S["ReviewRow"];
export type Review = S["ReviewDetail"];
export type Finding = S["Finding"];
export type Evidence = S["Evidence"];
export type Stage = S["StageOut"];
export type Status = S["ServerStatus"];
export type CalendarDay = S["CalendarDay"];
export type Context = S["ContextSummary"];
export type Ops = S["OpsSummary"];
export type List = S["ReviewList"];

/** 서버 컴포넌트 전용. 브라우저는 app/api 프록시를 거친다. */
export async function fromApi<T>(path: string): Promise<T | null> {
  const base = process.env.API_URL ?? "http://localhost:8000";
  const res = await fetch(`${base}/api${path}`, { cache: "no-store" });
  if (res.status === 404 || res.status === 422) return null;
  if (!res.ok) throw new Error(`API ${path} ${res.status}`);
  return res.json() as Promise<T>;
}

/** 브라우저에서 부른다. 실패하면 화면에 그대로 보여 줄 문장을 던진다. */
async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, init);
  } catch {
    throw new Error("서버에 연결하지 못했습니다. 잠시 뒤 다시 시도해 주세요.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? data.detail : "입력한 값을 다시 확인해 주세요.");
  return data as T;
}

export const fetchReview = (id: string) => call<Review>(`/reviews/${encodeURIComponent(id)}`, { cache: "no-store" });

export function send<T>(path: string, body: FormData | object): Promise<T> {
  if (body instanceof FormData) return call<T>(path, { method: "POST", body });
  return call<T>(path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
}
