import { connection } from "next/server";
import Home from "@/components/Home";
import { fromApi, type Status } from "@/lib/api";

/** 첫 화면. ?review=<id>로 오면 그 문서의 분석 진행을 보여 준다 (수정안 다시 검사, 게시 정보와 함께 올리기). */
export default async function Page({ searchParams }: { searchParams: Promise<{ review?: string }> }) {
  await connection();
  const { review } = await searchParams;
  const status = await fromApi<Status>("/status").catch(() => null);
  return <Home key={review ?? ""} status={status} watch={review && /^[0-9a-f-]{36}$/.test(review) ? review : null} />;
}
