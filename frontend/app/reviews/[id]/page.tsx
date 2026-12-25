import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { cache } from "react";
import AutoRefresh from "@/components/AutoRefresh";
import ReviewView from "@/components/ReviewView";
import { fromApi, type Review, type Status } from "@/lib/api";
import { today } from "@/lib/date";

type Props = { params: Promise<{ id: string }> };

const load = cache((id: string) => fromApi<Review>(`/reviews/${encodeURIComponent(id)}`));

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const review = await load((await params).id);
  return { title: review?.title ?? "문서를 찾을 수 없습니다" };
}

export default async function ReviewPage({ params }: Props) {
  await connection();
  const [review, server] = await Promise.all([load((await params).id), fromApi<Status>("/status")]);
  if (!review) notFound();
  const working = review.status === "analyzing" || review.regenerations.some((r) => r.status === "queued" || r.status === "running");
  return (
    <>
      {working && <AutoRefresh />}
      <ReviewView key={review.id} review={review} server={server!} now={today()} />
    </>
  );
}
