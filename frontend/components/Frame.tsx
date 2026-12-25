import Image from "next/image";
import Link from "next/link";

const NAV = [
  ["/inbox", "결재함"],
  ["/new", "게시 정보와 함께 올리기"],
  ["/context", "맥락 DB"],
  ["/guide", "판정 기준"],
  ["/ops", "운영"],
];

/** 결재 화면과 같은 틀: 왼쪽 위 처음으로, 가운데 로고 */
export function Top({ inbox }: { inbox?: boolean }) {
  return (
    <>
      <Link className="approval-home" href="/">
        <svg viewBox="0 0 16 16" aria-hidden="true" fill="none">
          <path d="M10 3 5 8l5 5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        처음으로
      </Link>
      {inbox && <Link className="approval-home is-right" href="/inbox">결재함</Link>}
      <Link className="approval-logo" href="/">
        <Image src="/logo.png" alt="SOS 첫 화면으로" width={720} height={334} priority unoptimized />
      </Link>
    </>
  );
}

/** 결재함과 안내 화면 */
export default function Frame({ path, title, lead, children }: { path: string; title: string; lead: string; children: React.ReactNode }) {
  return (
    <main className="approval-page">
      <Top />
      <div className="approval-container is-wide">
        <nav className="page-nav" aria-label="주 메뉴">
          {NAV.map(([href, name]) => (
            <Link key={href} href={href} aria-current={href === path ? "page" : undefined}>{name}</Link>
          ))}
        </nav>
        <div className="approval-heading">
          <div>
            <h1>{title}</h1>
            <p>{lead}</p>
          </div>
        </div>
        {children}
      </div>
    </main>
  );
}
