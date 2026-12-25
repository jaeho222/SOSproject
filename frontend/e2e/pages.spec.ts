import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

type Row = { id: string; file_name: string };

/** 데모 문서의 주소. 결재한 뒤에도 찾을 수 있게 모든 상태에서 찾는다. */
async function doc(page: Page, file: string): Promise<string> {
  const { items } = (await (await page.request.get("/api/reviews")).json()) as { items: Row[] };
  return `/reviews/${items.find((r) => r.file_name === file)!.id}`;
}

for (const colorScheme of ["light", "dark"] as const) {
  test(`모든 화면의 접근성과 가로 넘침 (${colorScheme})`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.emulateMedia({ colorScheme });
    const paths = ["/", "/?view=working", "/?view=done", "/new", "/context", "/guide", "/ops", "/reviews/없는-문서"];
    for (const f of ["tank-day.png", "serum.pdf", "festival.png", "sea-map-1.png"]) paths.push(await doc(page, f));
    const problems: string[] = [];
    for (const path of paths) {
      await page.goto(path);
      const { violations } = await new AxeBuilder({ page }).analyze();
      problems.push(...violations.map((v) => `${path} ${v.id}: ${v.nodes[0].html}`));
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      if (overflow > 0) problems.push(`${path} 가로로 ${overflow}px 넘침`);
    }
    expect(problems).toEqual([]);
  });
}

test("문서 위 표시를 누르면 그 지적으로 간다", async ({ page }) => {
  await page.goto(await doc(page, "tank-day.png"));
  await page.getByRole("button", { name: /3번 지적 위치/ }).click();
  await expect(page.locator("#finding-3")).toBeFocused();
  await expect(page.locator("#finding-3")).toContainText("근거를 확인하지 못함");
});

test("데모 문서는 무엇이 실제 모델 출력인지 밝힌다", async ({ page }) => {
  await page.goto(await doc(page, "tank-day.png"));
  await expect(page.getByText("저장해 둔 실제 모델 출력: 요소 탐지")).toBeVisible();
  await expect(page.getByText("손으로 쓴 예시: 판결과 근거 확인")).toBeVisible();
});

test("문구와 날짜를 적으면 올리기 전에 근거를 보여 준다", async ({ page }) => {
  await page.goto("/new");
  await page.getByLabel("마케팅 문구").fill("탱크데이 한정 텀블러");
  await page.getByLabel("게시 예정일").fill("2027-05-17");
  const quick = page.getByRole("region", { name: "문구와 날짜에서 바로 찾은 것" });
  await expect(quick).toContainText("5·18 민주화운동 기념일");
  await expect(quick).toContainText("탱크데이");
});

test("잘못된 파일은 이유를 말하고, 올바른 파일은 문서가 된다", async ({ page }) => {
  await page.goto("/new");
  const file = page.getByLabel("검수할 파일");
  await file.setInputFiles({ name: "a.gif", mimeType: "image/gif", buffer: Buffer.from("GIF89a") });
  await expect(page.locator("form").getByRole("alert")).toContainText("PDF, PNG, JPG");
  await file.setInputFiles({ name: "a.png", mimeType: "image/png", buffer: Buffer.from("그림이 아님") });
  await page.getByLabel("올리는 사람").fill("김요청");
  await page.getByRole("button", { name: "검수 맡기기" }).click();
  await expect(page.locator("form").getByRole("alert")).toContainText("PNG 형식이 아니에요");

  const png = await page.request.get(`/api${await doc(page, "tumbler.png")}/pages/0`);
  await file.setInputFiles({ name: "새 포스터.png", mimeType: "image/png", buffer: await png.body() });
  await page.getByRole("button", { name: "검수 맡기기" }).click();
  await page.waitForURL(/\/reviews\/[0-9a-f-]{36}$/);
  await expect(page.getByRole("heading", { name: "검수하고 있어요" })).toBeVisible();
});

test("다른 사이트에서 보낸 요청은 받지 않는다", async ({ request }) => {
  const res = await request.post("/api/context/check", { headers: { origin: "https://example.com" }, data: { text: "a" } });
  expect(res.status()).toBe(403);
});

// 문서 상태를 바꾸므로 마지막에 둔다. 데스크톱과 모바일이 서로 다른 문서를 결재한다.
test("이유 없이는 승인되지 않고, 결정은 도장과 이력으로 남는다", async ({ page }, info) => {
  await page.goto(await doc(page, info.project.name === "desktop" ? "serum.pdf" : "festival.png"));
  await page.getByLabel("결재자").fill("이결재");
  await page.getByRole("button", { name: "승인", exact: true }).click();
  await expect(page.locator("#decision").getByRole("alert")).toContainText("승인하는 이유");
  await page.getByLabel("이유").fill("문구를 고친 뒤 다시 올려 주세요.");
  await page.getByRole("button", { name: "수정 요청" }).click();
  await expect(page.getByRole("table", { name: "결재란" })).toContainText("이결재");
  await expect(page.getByRole("region", { name: "이력" })).toContainText("문구를 고친 뒤 다시 올려 주세요.");
  await expect(page.locator("#decision")).toHaveCount(0);

  await page.getByRole("link", { name: "고친 파일 올리기" }).click();
  await expect(page.getByText("수정 요청: 문구를 고친 뒤 다시 올려 주세요.")).toBeVisible();
  await expect(page.getByLabel("제목")).not.toHaveValue("");
});
