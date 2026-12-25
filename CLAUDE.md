# SOS

마케팅 이미지·PDF의 역사·사회·문화 위험을 결재 전에 검수한다. FastAPI + PostgreSQL(pgvector) + 워커 + Next.js.

- 전체 실행: `docker compose up --build` → http://localhost:3000
- 백엔드 검사(`backend/`): `ruff check . && ruff format --check . && pytest -q && python -m evals.retrieval`. 테스트에는 `sos_test` DB가 필요하고, pgvector가 없어도 된다.
- 프론트 검사(`frontend/`): `npm run lint && npm run typecheck && npm test && npm run build`
- 화면 테스트: 워커 없이 앱을 띄운 뒤 `npm run e2e`. 데모 문서를 결재하므로 다시 돌리려면 DB를 새로 만든다.

## 규칙
- 실패한 단계를 '특이 위험 미발견'으로 넘기지 않는다. 판결은 `app/pipeline.py`의 `finalize`에서만 확정한다. 새 단계를 넣으면 `_gaps`에도 넣는다.
- 결재 이력(`approval_events`)은 추가만 한다. 트리거를 지우거나 우회하지 않는다.
- 모델 호출은 `shared/llm.py`의 `call`만 쓴다. 스레드에서 부를 때는 `submit`을 쓴다. 안 그러면 비용 기록과 상한이 빠진다.
- `anthropic`, `openai`, `paddleocr`, `sentence_transformers`는 함수 안에서 import한다. API 이미지에는 없다.
- 사례는 출처 기사에서 확인되는 사실만 중립적으로 쓴다. 원문을 확인했을 때만 `출처확인`에 날짜를 적는다.
- 비하 표현을 화면, API 목록, 문서에 나열하지 않는다.
- 데모 자료는 가상 브랜드만 쓴다. 손으로 쓴 결과를 `live`나 `recorded`로 표시하지 않는다.
- `evals/cases.json`의 `held_out`을 보고 사전이나 기준값을 고치지 않는다. `baseline.json`은 좋아졌을 때만 갱신한다.
- API 스키마를 바꾸면 `PYTHONPATH=. python scripts/export_openapi.py > ../frontend/openapi.json` 뒤에 `npm run gen:api`.
- 모델(표)을 바꾸면 `alembic revision --autogenerate`로 마이그레이션을 만든다.
- 화면은 공모전 디자인을 지킨다. 고치기 전에 docs/decisions.md 7번을 읽는다. 검은 배경 한 가지만 쓰고, 새 화면은 `styles/approval.css`의 색과 부품으로 만든다.
- 빨강·주황·초록 배지는 판정(위험 후보, 추가 검토 필요, 특이 위험 미발견)과 상태에 쓴다. 파랑 같은 새 강조색을 더하지 않는다.
