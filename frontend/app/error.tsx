"use client";
import Link from "next/link";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="approval-page">
      <div className="message-box">
        <h1>검사 서버에 연결하지 못했습니다</h1>
        <p>서버가 켜지는 중일 수 있습니다. 잠시 뒤 다시 불러와 주세요.</p>
        <button type="button" className="pill-button" onClick={reset}>다시 불러오기</button>{" "}
        <Link href="/" className="pill-button">처음으로</Link>
      </div>
    </main>
  );
}
