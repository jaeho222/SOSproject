import Link from "next/link";

export default function NotFound() {
  return (
    <main className="approval-page">
      <div className="message-box">
        <h1>문서를 찾을 수 없습니다</h1>
        <p>주소가 잘렸거나 다른 서버의 문서일 수 있습니다.</p>
        <Link href="/inbox" className="pill-button">결재함으로 가기</Link>
      </div>
    </main>
  );
}
