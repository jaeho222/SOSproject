import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "@/styles/base.css";
import "@/styles/home.css";
import "@/styles/approval.css";
import "@/styles/pages.css";
import type { Metadata, Viewport } from "next";

export const metadata: Metadata = {
  title: { default: "SOS — Sensor of Sensitivity", template: "%s | SOS" },
  description: "AI가 만든 마케팅 자료가 한국의 역사·사회·문화 맥락에서 논란이 될 위험이 있는지 승인 전에 점검합니다.",
};
export const viewport: Viewport = { themeColor: "#000000" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
