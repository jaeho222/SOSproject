import type { Metadata } from "next";
import { connection } from "next/server";
import UploadForm from "@/components/UploadForm";
import { fromApi, type Review, type Status } from "@/lib/api";

export const metadata: Metadata = { title: "검수 맡기기" };

export default async function NewPage({ searchParams }: { searchParams: Promise<{ from?: string }> }) {
  await connection();
  const { from } = await searchParams;
  const [status, before] = await Promise.all([
    fromApi<Status>("/status"),
    from ? fromApi<Review>(`/reviews/${encodeURIComponent(from)}`) : null,
  ]);
  const asked = before?.events.findLast((e) => e.action === "revision_requested");
  return (
    <main className="mx-auto max-w-[1240px] px-4 pt-6">
      <h1 className="text-[26px] font-bold">{before ? "고친 문서 올리기" : "검수 맡기기"}</h1>
      {asked && (
        <p className="sheet mt-3 p-4">
          <b className="text-stamp">{asked.actor}</b>의 수정 요청: {asked.comment}
        </p>
      )}
      <UploadForm from={before} status={status!} />
    </main>
  );
}
