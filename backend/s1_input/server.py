"""Standalone FastAPI app for the input upload service."""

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


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}
