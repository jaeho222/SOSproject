"""Standalone FastAPI app for the input upload service."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.s1_input.analyze import router as analyze_router
from backend.s1_input.api import router as input_router


app = FastAPI(title="SOS Input API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(input_router)
app.include_router(analyze_router)

# ⑥ 결재 API (/api/approvals …) 를 같은 서버·포트에 붙인다. supabase 가 안 깔려 있으면 결재만 빠지고 서버는 뜬다.
try:
    from backend.s6_approval.api import app as approval_app

    app.router.routes.extend(r for r in approval_app.router.routes
                             if getattr(r, "path", "").startswith("/api/approvals"))
except ImportError as exc:
    logging.getLogger(__name__).warning("⑥ 결재 API 비활성: %s", exc)

# ⑦ 수정안 이미지 (/api/approvals/{id}/regenerations …). openai 는 실제로 만들 때만 불러온다.
from backend.s7_regenerate.api import router as regenerate_router  # noqa: E402

app.include_router(regenerate_router)


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}
