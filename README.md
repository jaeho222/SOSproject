# SOS

AI가 만든 마케팅 자료를, 맥락을 모르는 결재자도 승인 전에 확인할 수 있게.

## 흐름

```
① 입력 → ② 전처리 → ③ 탐지 → ④ 맥락 검색 → ⑤ 판결·검증 → ⑥ 결재
```

| 단계 | 담당 | 폴더 |
|---|---|---|
| ① 입력 | 이기훈 | `backend/s1_input/`, `frontend/upload/` |
| ② 전처리 | 박소연 | `backend/s2_preprocess/` |
| ③ 탐지 | 이주호 | `backend/s3_detect/` |
| ④ 맥락 검색 | 전재호 | `backend/s4_retrieve/` |
| ⑤ 판결·검증 | 장건희 | `backend/s5_judge/` |
| ⑥ 결재 | 미정 | `backend/s6_approval/`, `frontend/approval/` |

- 단계 사이 주고받는 형식: `backend/shared/schemas/` (각 단계 담당이 정함)
- 단계 잇기: `backend/pipeline.py`
- 사례 이미지 테스트: `eval/`

## 규칙

- API 키는 `.env`에만. `.env.example`을 복사해서 쓰고 커밋하지 않는다.
- main 에 바로 push 하지 않는다. 브랜치 → PR.
