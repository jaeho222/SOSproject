from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND.parent / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://sos:sos@localhost:5432/sos"
    storage_dir: Path = BACKEND.parent / "storage"

    # 하루 모델 비용이 이 금액에 닿으면 새 호출을 막는다. 막힌 단계는 실패로 남고 '추가 검토 필요'가 된다.
    daily_budget_usd: float = 5.0
    embedder: str = "ngram"
    ocr_enabled: bool = True
    max_pdf_pages: int = 20
    max_regenerations: int = 5

    lease_seconds: int = 120
    max_attempts: int = 3
    retry_seconds: float = 10.0
    poll_seconds: float = 2.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
