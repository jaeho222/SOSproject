import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "SOS 결재 전 검수", template: "%s | SOS" },
  description: "마케팅 이미지와 PDF가 한국의 역사·사회·문화 맥락에서 논란이 될 위험을 결재 전에 확인합니다.",
};

const NAV = [
  ["/", "결재함"],
  ["/context", "맥락 DB"],
  ["/guide", "판정 기준"],
  ["/ops", "운영"],
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>
        <a href="#main" className="sr-only bg-ink px-4 py-2 text-sheet focus:not-sr-only focus:absolute focus:z-50">
          본문으로 건너뛰기
        </a>
        <header className="border-b border-ink bg-sheet">
          <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-x-7 gap-y-2 px-4 py-2.5">
            <Link href="/" className="text-[26px] leading-none font-black">
              <span className="sr-only">SOS 처음으로</span>
              <span aria-hidden="true" className="flex items-center">
                S<Image src="/siren.png" alt="" width={133} height={168} className="mx-px h-7 w-auto" priority unoptimized />S
              </span>
            </Link>
            <nav aria-label="주 메뉴" className="order-last flex w-full gap-5 text-[15px] font-semibold sm:order-none sm:w-auto">
              {NAV.map(([href, name]) => (
                <Link key={href} href={href} className="underline-offset-4 hover:underline">
                  {name}
                </Link>
              ))}
            </nav>
            <Link href="/new" className="btn btn-main ml-auto">
              검수 맡기기
            </Link>
          </div>
        </header>
        <div id="main">{children}</div>
        <footer className="mx-auto max-w-[1240px] px-4 py-8 text-[13px] text-mute">
          SOS는 논란이 될 수 있는 부분을 근거와 함께 표시할 뿐이고, 결정은 결재자가 합니다. 맥락 DB에 없는 위험은 찾지 못해요.
        </footer>
      </body>
    </html>
  );
}
