"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="mx-auto max-w-[1240px] px-4 py-16">
      <h1 className="text-[26px] font-bold">검수 서버에 연결하지 못했어요</h1>
      <p className="mt-2">서버가 켜지는 중일 수 있어요. 잠시 뒤 다시 불러와 주세요.</p>
      <button type="button" className="btn btn-main mt-5" onClick={reset}>
        다시 불러오기
      </button>
    </main>
  );
}
