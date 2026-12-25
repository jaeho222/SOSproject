"use client";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** 분석이 도는 동안만 화면을 새로 읽는다. 탭이 가려져 있으면 쉰다. */
export default function AutoRefresh({ seconds = 2 }: { seconds?: number }) {
  const router = useRouter();
  useEffect(() => {
    const id = setInterval(() => document.visibilityState === "visible" && router.refresh(), seconds * 1000);
    return () => clearInterval(id);
  }, [router, seconds]);
  return null;
}
