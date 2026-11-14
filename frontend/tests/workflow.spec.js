import { test, expect } from '@playwright/test'

const approvalId = '11111111-1111-1111-1111-111111111111'
const verdict = {
  upload_id: 'doc_test', overall: '위험 후보', approver_summary: '게시일과 문구의 조합을 검토하세요.',
  findings: [{
    id: 'f1', title: '탱크데이 문구', status: '위험 후보', risk_level: 'high', confidence: 'high',
    problem: '게시일과 충돌합니다.', explanation: '역사적 맥락을 확인하세요.',
    evidence: [{ id: 'lex:탱크데이', title: '탱크데이', source: '검증용 출처' }], locations: [],
  }], notes: [],
}
const result = { document_id: 'doc_test', verdict, approval_id: approvalId, warnings: [] }
const file = (name = 'A.png') => ({ name, mimeType: 'image/png', buffer: Buffer.from('test image') })
const inspect = (page) => page.getByRole('button', { name: '이미지 검사하기', exact: true })
const analysis = (page) => page.getByRole('region', { name: '분석 결과' })

test.beforeEach(async ({ page }) => {
  await page.goto('/')
})

test('upload submits metadata, opens its approval, and records a decision', async ({ page }) => {
  let submission
  let decision
  await page.route('**/analyze', async (route) => {
    submission = route.request().postDataBuffer().toString('utf8')
    await route.fulfill({ json: result })
  })
  const pending = { id: approvalId, status: 'pending', verdict_snapshot: verdict }
  await page.route(`**/api/approvals/${approvalId}`, (route) => route.fulfill({ json: pending }))
  await page.route(`**/api/approvals/${approvalId}/decision`, async (route) => {
    decision = route.request().postDataJSON()
    await route.fulfill({ json: { ...pending, status: decision.action } })
  })
  await page.locator('input[type=file]').setInputFiles(file())
  await page.getByLabel('마케팅 문구').fill('5월 한정 탱크데이')
  await page.getByLabel('게시일', { exact: true }).fill('2026-05-18')
  await page.getByLabel('게시 채널').fill('현수막')
  await page.getByLabel('대상 국가 코드').fill('KR')
  await inspect(page).click()
  await expect(analysis(page)).toContainText(verdict.approver_summary)
  for (const value of ['A.png', '5월 한정 탱크데이', '2026-05-18', '현수막', 'KR']) {
    expect(submission).toContain(value)
  }
  await page.getByRole('link', { name: '결재 화면으로 이동' }).click()
  await expect(page).toHaveURL(new RegExp(`/approval\\?id=${approvalId}$`))
  await expect(page.getByRole('heading', { name: '위험 후보', exact: true })).toBeVisible()
  page.on('dialog', (dialog) => dialog.accept('reviewer-test'))
  await page.getByRole('button', { name: '승인', exact: true }).click()
  await expect(page.locator('.approval-status')).toHaveText('승인 완료')
  expect(decision).toEqual({ action: 'approved', reviewer_id: 'reviewer-test', comment: '' })
})

test('failed approval registration preserves the verdict without a misleading approval link', async ({ page }) => {
  await page.route('**/analyze', (route) => route.fulfill({ json: {
    ...result, approval_id: null, warnings: ['⑥ 결재 등록 실패: DB 연결 실패'],
  } }))
  await page.locator('input[type=file]').setInputFiles(file())
  await inspect(page).click()
  await expect(analysis(page)).toContainText('결재 등록이 완료되지 않았습니다.')
  await expect(analysis(page)).toContainText('DB 연결 실패')
  await expect(page.getByRole('link', { name: '결재 화면으로 이동' })).toHaveCount(0)
  await page.getByText('분석 상세 결과', { exact: true }).click()
  await expect(analysis(page)).toContainText('탱크데이 문구')
  await expect(analysis(page)).toContainText('검증용 출처')
})

test('server validation errors are visible and the user can retry', async ({ page }) => {
  await page.route('**/analyze', (route) => route.fulfill({ status: 422, json: { detail: '게시일 형식 오류' } }))
  await page.locator('input[type=file]').setInputFiles(file())
  await inspect(page).click()
  await expect(page.getByRole('status')).toHaveText('게시일 형식 오류')
  await expect(inspect(page)).toBeEnabled()
  await expect(analysis(page)).toHaveCount(0)
})

test('a preprocessing-only response cannot be displayed as completed analysis', async ({ page }) => {
  await page.route('**/analyze', (route) => route.fulfill({ json: { document_id: 'doc_only', pages: [] } }))
  await page.locator('input[type=file]').setInputFiles(file())
  await inspect(page).click()
  await expect(page.getByRole('status')).toContainText('분석 결과를 받지 못했습니다.')
  await expect(analysis(page)).toHaveCount(0)
})

test('replacing a file hides the previous result and ignores its pending response', async ({ page }) => {
  let finish
  const requested = new Promise((resolve) => { finish = resolve })
  let started
  const startedRequest = new Promise((resolve) => { started = resolve })
  await page.route('**/analyze', async (route) => {
    started()
    await requested
    await route.fulfill({ json: result })
  })
  await page.locator('input[type=file]').setInputFiles(file())
  await inspect(page).click()
  await startedRequest
  await expect(page.getByRole('button', { name: '맥락 분석 중...' })).toBeDisabled()
  await page.locator('input[type=file]').setInputFiles(file('B.png'))
  const completed = page.waitForResponse('**/analyze')
  finish()
  await completed
  // Wait for React to consume the old response, rather than asserting before it arrives.
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  await expect(page.locator('.preview-name')).toHaveText('B.png')
  await expect(analysis(page)).toHaveCount(0)
  await expect(inspect(page)).toBeEnabled()
})

test('a completed result is cleared when metadata changes', async ({ page }) => {
  await page.route('**/analyze', (route) => route.fulfill({ json: result }))
  await page.locator('input[type=file]').setInputFiles(file())
  await inspect(page).click()
  await expect(analysis(page)).toBeVisible()
  await page.getByLabel('게시 채널').fill('TV')
  await expect(analysis(page)).toHaveCount(0)
})

test('the previous response cannot finish a newer analysis', async ({ page }) => {
  const responses = []
  await page.route('**/analyze', (route) => { responses.push(route) })
  await page.locator('input[type=file]').setInputFiles(file())
  await inspect(page).click()
  await expect.poll(() => responses.length).toBe(1)
  await page.locator('input[type=file]').setInputFiles(file('B.png'))
  await inspect(page).click()
  await expect.poll(() => responses.length).toBe(2)
  await responses[0].fulfill({ json: result })
  await expect(page.getByRole('button', { name: '맥락 분석 중...' })).toBeDisabled()
  await responses[1].fulfill({ json: { ...result, verdict: { ...verdict, approver_summary: 'B 결과' } } })
  await expect(analysis(page)).toContainText('B 결과')
})

test('file removal invalidates the pending response', async ({ page }) => {
  let pending
  await page.route('**/analyze', (route) => { pending = route })
  await page.locator('input[type=file]').setInputFiles(file())
  await inspect(page).click()
  await expect.poll(() => Boolean(pending)).toBe(true)
  await page.getByRole('button', { name: '이미지 제거' }).click()
  const completed = page.waitForResponse('**/analyze')
  await pending.fulfill({ json: result })
  await completed
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))))
  await expect(analysis(page)).toHaveCount(0)
  await expect(page.locator('.preview-name')).toHaveCount(0)
})
