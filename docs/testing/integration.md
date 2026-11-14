# ①~⑥ 연결 검증

업로드 화면에서 파일·게시 정보를 `/analyze`에 보내고, 판결을 확인한 뒤 응답의 `approval_id`에 해당하는 결재 화면으로 이동한다. 업로드와 결재 API는 같은 `VITE_API_URL`을 사용한다.

## 실행 결과

| 검증 | 결과 | 범위 |
|---|---|---|
| `python -m pytest backend/tests backend/s6_approval/tests -q` | 34 passed | 파이프라인·API·결재, 새 통합 테스트 12건 포함 |
| `python -m pytest backend/s1_input/tests -q` | 1 passed | 전처리 스레드 분리와 임시 업로드 정리 |
| backend에서 ②~⑤ 테스트 | 99 passed, 1 skipped | PaddleOCR 전용 모듈 1개는 수집 제외, 실제 OCR 통합 1건은 skip |
| frontend에서 `npm run test:e2e` | 8 passed | 실제 Chromium, 분석·결재 HTTP 응답은 대역 |
| frontend에서 `npm run build` | 통과 | 프로덕션 번들 생성 |
| 로컬 HTTP 확인 | 통과 | 브라우저 → Vite 프록시 → FastAPI → ②~⑤ → 결재 등록 → 특정 결재 조회 → 승인 완료 |

②~⑤ 회귀 테스트는 공용 맥락 DB 변경에 영향을 받지 않도록 `SUPABASE_KEY`를 빈 값으로 설정하고 로컬 데이터를 사용했다. 저장소 루트에서 다음과 같이 재현할 수 있다.

```bash
cd backend
python -c "import os,pytest; os.environ['SUPABASE_KEY']=''; raise SystemExit(pytest.main(['s2_preprocess','s3_detect','s4_retrieve','s5_judge','--ignore=s2_preprocess/tests/test_ocr.py','-q']))"
```

이 환경에는 PaddleOCR과 모델 API 키·결재용 비밀 키가 없다. 새 통합 테스트와 로컬 HTTP 확인에서는 OCR·Gemini/Claude 응답과 Supabase 전송을 대역으로 바꿨다. **실제 모델 판단 품질, PaddleOCR 추론, bge-m3 인덱스, 공용 Supabase 접속·RPC 동작을 검증한 결과는 아니다.** 공용 결재 DB에 쓰지 않았다.

## 새 테스트가 확인하는 연결

- PNG·WEBP·2페이지 PDF를 실제 변환하고 모델 입력용 이미지 파일을 생성한다.
- 탐지 응답을 실제 후보 형식으로 변환·병합하고, OCR 글자와 함께 로컬 TF-IDF 검색에 전달한다.
- 실제 판결 입력 구성·근거 ID 검증·채널 가중을 실행한다.
- 판결 스냅샷이 결재 등록·조회에 동일하게 유지되고, 승인·반려·수정 요청이 상태와 이력에 반영되는지 확인한다.
- 근거 ID가 없거나 탐지가 실패하면 결재에도 `추가 검토 필요`가 남는다.
- 결재 등록 실패 시 분석 결과를 보존한다. 브라우저에서는 잘못된 결재 링크를 표시하지 않는다.
- 파일 변경·제거 후 이전 응답을 무시하고, 이전 응답이 새 분석의 진행 상태를 해제하지 않는다.

## 화면

저장소의 합성 포스터와 테스트 응답을 사용한 캡처다.

![데스크톱 분석 결과와 결재 링크](upload-analysis-desktop.png)

![모바일 분석 결과](upload-analysis-mobile.png)
