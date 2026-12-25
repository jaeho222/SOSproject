import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-[1240px] px-4 py-16">
      <h1 className="text-[26px] font-bold">문서를 찾을 수 없어요</h1>
      <p className="mt-2">주소가 잘렸거나 다른 서버의 문서일 수 있어요.</p>
      <Link href="/" className="btn btn-main mt-5">
        결재함으로 가기
      </Link>
    </main>
  );
}
