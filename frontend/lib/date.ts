const DAY = 86_400_000;
const WEEK = "일월화수목금토";

const utc = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`);

/** "2027년 2월 20일 (토)" */
export function dayText(iso: string, year = true): string {
  const d = utc(iso);
  return `${year ? `${d.getUTCFullYear()}년 ` : ""}${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일 (${WEEK[d.getUTCDay()]})`;
}

/** 한국 날짜로 오늘 */
export function today(now = new Date()): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(now);
}

/** "57일 뒤", "오늘", "3일 지남" */
export function untilText(iso: string, from: string): string {
  const n = Math.round((utc(iso).getTime() - utc(from).getTime()) / DAY);
  return n === 0 ? "오늘" : n > 0 ? `${n}일 뒤` : `${-n}일 지남`;
}

/** "12월 25일 16:20" (한국 시각) */
export function timeText(iso: string): string {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false })
      .formatToParts(new Date(iso))
      .map((x) => [x.type, x.value]),
  );
  return `${p.month}월 ${p.day}일 ${p.hour}:${p.minute}`;
}
