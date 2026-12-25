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
export async function send<T>(path: string, body: FormData | object): Promise<T> {
  const form = body instanceof FormData;
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method: "POST",
      headers: form ? undefined : { "content-type": "application/json" },
      body: form ? body : JSON.stringify(body),
    });
  } catch {
    throw new Error("연결이 끊겼어요. 인터넷 연결을 확인하고 다시 눌러 주세요.");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "입력한 값을 다시 확인해 주세요.");
  }
  return data as T;
}
