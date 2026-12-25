import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

type Row = { id: string; file_name: string };

/** 데모 문서의 번호. 결재한 뒤에도 찾을 수 있게 모든 상태에서 찾는다. */
async function idOf(page: Page, file: string): Promise<string> {
  const { items } = (await (await page.request.get("/api/reviews")).json()) as { items: Row[] };
  return items.find((r) => r.file_name === file)!.id;
}
const doc = async (page: Page, file: string) => `/reviews/${await idOf(page, file)}`;

/** 서버의 진행 상태만 바꿔 끼운다. 모델이 없는 환경에서도 분석 중 화면을 본다. */
async function fakeProgress(page: Page, id: string, change: object) {
  const real = await (await page.request.get(`/api/reviews/${id}`)).json();
  await page.route(`**/api/reviews/${id}`, (route) => route.fulfill({ json: { ...real, ...change } }));
}
const stages = (...statuses: string[]) =>
  ["preprocess", "ocr", "detect", "retrieve", "judge"].map((key, i) => ({ key, status: statuses[i], source: "live", attempts: 1, detail: null, error: null, seconds: statuses[i] === "done" ? 3 : null }));

async function problems(page: Page, name: string): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page }).analyze();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  return [...violations.flatMap((v) => v.nodes.map((n) => `${name} ${v.id}: ${n.html}`)), ...(overflow > 0 ? [`${name} 가로로 ${overflow}px 넘침`] : [])];
}

test("모든 화면의 접근성과 가로 넘침", async ({ page }) => {
  test.setTimeout(120_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  const paths = ["/", "/inbox", "/inbox?view=working", "/inbox?view=done", "/new", "/context", "/guide", "/ops", "/reviews/없는-문서"];
  for (const f of ["tank-day.png", "serum.pdf", "festival.png", "sea-map-1.png"]) paths.push(await doc(page, f));
  const found: string[] = [];
  for (const path of paths) {
    await page.goto(path);
    await expect(page.locator("h1").first()).toBeVisible();   // 불러오는 중 화면이 지나갈 때까지
    // 펼치면 이름이 '접기'로 바뀌므로 남은 첫 버튼을 계속 누른다
    const more = page.getByRole("button", { name: /^(펼치기|자세히)/ });
    while (await more.count()) await more.first().click();
    found.push(...(await problems(page, path)));
  }
  await page.goto("/");
  await page.getByRole("button", { name: "도움말" }).click();
  found.push(...(await problems(page, "도움말")));
  const id = await idOf(page, "tank-day.png");
  await fakeProgress(page, id, { status: "analyzing", stages: stages("done", "done", "done", "done", "running") });
  await page.goto(`/?review=${id}`);
  await expect(page.getByText("논란 가능성을 판단하는 중입니다").first()).toBeVisible();
  found.push(...(await problems(page, "분석 중")));
  expect(found).toEqual([]);
});

test("레이더는 돌고, 움직임 줄이기 설정이면 멈춘다", async ({ page }) => {
  const frame = () => page.locator("canvas.radar-background").evaluate((c: HTMLCanvasElement) => c.toDataURL());
  await page.goto("/");
  const first = await frame();
  await expect.poll(frame).not.toBe(first);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.reload();
  const still = await frame();
  await page.waitForTimeout(600);
  expect(await frame()).toBe(still);
});

test("키가 없으면 첫 화면에서 알리고, 데모 문서로 갈 수 있다", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("이미지를 올리면 분석하지 않고 접수만 합니다")).toBeVisible();
  await page.getByRole("link", { name: "데모 문서로 결재해 보기" }).click();
  await page.waitForURL("/inbox");
  await page.getByRole("link", { name: "5월 텀블러 할인 포스터" }).first().click();
  await expect(page.getByRole("heading", { name: "콘텐츠 검토 및 결재" })).toBeVisible();
});

test("도움말은 키보드로 열고 닫으며 초점이 돌아온다", async ({ page }) => {
  await page.goto("/");
  const help = page.getByRole("button", { name: "도움말" });
  await help.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toBeHidden();
  await expect(help).toBeFocused();
});

test("잘못된 파일은 이유를 말하고, 워커가 꺼져 있으면 접수만 했다고 말한다", async ({ page }) => {
  await page.goto("/");
  const file = page.locator("input[type=file]");
  const notice = page.locator("main").getByRole("alert");
  await file.setInputFiles({ name: "a.gif", mimeType: "image/gif", buffer: Buffer.from("GIF89a") });
  await expect(notice).toContainText("PDF 파일을 선택해 주세요");
  await file.setInputFiles({ name: "a.png", mimeType: "image/png", buffer: Buffer.from("그림이 아님") });
  await expect(notice).toContainText("PNG 형식이 아니에요");

  const png = await (await page.request.get(`/api${await doc(page, "tumbler.png")}/pages/0`)).body();
  await page.getByRole("button", { name: "다른 이미지 올리기" }).waitFor();
  await file.setInputFiles({ name: "새 포스터.png", mimeType: "image/png", buffer: png });
  await expect(page.getByText("분석을 기다리는 중입니다").first()).toBeVisible();
  await expect(page.getByText("분석 서버가 꺼져 있어 접수만 했습니다")).toBeVisible();
  await page.getByRole("link", { name: "결재함", exact: true }).click();
  await page.getByRole("link", { name: /분석 중/ }).click();
  await expect(page.getByRole("link", { name: "새 포스터" }).first()).toBeVisible();
});

test("분석이 끝나면 결재 화면으로, 모델이 못 봤으면 이유를 말하고 멈춘다", async ({ page }) => {
  const id = await idOf(page, "tank-day.png");
  await page.goto(`/?review=${id}`);
  await page.waitForURL(`/reviews/${id}`);

  const failed = await idOf(page, "festival.png");
  await page.goto(`/?review=${failed}`);
  await expect(page.getByText("직접 검토가 필요합니다").first()).toBeVisible();
  await expect(page.getByRole("alert").first()).toContainText("이미지를 분석하지 못했습니다");
  await expect(page.locator(".stage.is-warn")).toContainText("탐지 실패");
  await page.getByRole("link", { name: "결재 화면으로 이동" }).click();
  await page.waitForURL(`/reviews/${failed}`);
});

test("이미지의 번호를 누르면 그 항목으로 가고, 근거를 펼칠 수 있다", async ({ page }) => {
  await page.goto(await doc(page, "tank-day.png"));
  await page.getByRole("button", { name: /3번 검토 항목 위치/ }).click();
  await expect(page.locator("#finding-2")).toBeFocused();
  const first = page.locator("#finding-0");
  await first.getByRole("button", { name: /자세히/ }).click();
  await expect(first.getByRole("link", { name: /출처 기사 보기/ }).first()).toBeVisible();
});

test("데모 문서는 무엇이 실제 모델 출력인지 밝힌다", async ({ page }) => {
  await page.goto(await doc(page, "tank-day.png"));
  await expect(page.getByText("AI 판결 (손으로 쓴 예시)")).toBeVisible();
  await expect(page.getByText(/저장해 둔 실제 모델 출력: 요소 탐지/)).toBeVisible();
});

test("문구와 날짜를 적으면 올리기 전에 근거를 보여 준다", async ({ page }) => {
  await page.goto("/new");
  await page.getByLabel("마케팅 문구").fill("탱크데이 한정 텀블러");
  await page.getByLabel("게시 예정일").fill("2027-05-17");
  const quick = page.getByRole("region", { name: "문구와 날짜에서 바로 찾은 근거" });
  await expect(quick).toContainText("5·18 민주화운동 기념일");
  await expect(quick).toContainText("탱크데이");
});

test("다른 사이트에서 보낸 요청은 받지 않는다", async ({ request }) => {
  const res = await request.post("/api/context/check", { headers: { origin: "https://example.com" }, data: { text: "a" } });
  expect(res.status()).toBe(403);
});

// 문서 상태를 바꾸므로 마지막에 둔다. 데스크톱과 모바일이 서로 다른 문서를 결재한다.
test("이유 없이는 승인되지 않고, 결정은 이력으로 남는다", async ({ page }, info) => {
  await page.goto(await doc(page, info.project.name === "desktop" ? "serum.pdf" : "festival.png"));
  const dock = page.getByRole("region", { name: "최종 결재" });
  await dock.getByLabel("결재자").fill("이결재");
  await dock.getByRole("button", { name: "승인" }).click();
  await expect(dock.getByRole("alert")).toContainText("사유를 입력해 주세요");
  await dock.getByLabel("결재 의견").fill("문구를 고친 뒤 다시 올려 주세요.");
  await dock.getByRole("button", { name: "수정 요청" }).click();
  await expect(dock).toContainText("이결재 · 문구를 고친 뒤 다시 올려 주세요.");
  await expect(page.locator(".history")).toContainText("수정을 요청했습니다");
  await dock.getByRole("link", { name: "고친 파일 올리기" }).click();
  await expect(page.getByText("이결재의 수정 요청")).toBeVisible();
  await expect(page.getByLabel("제목")).not.toHaveValue("");
});
