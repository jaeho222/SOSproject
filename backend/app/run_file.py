"""서버 없이 파일 하나를 검수한다. 결재 화면에도 같은 문서가 올라간다.

python -m app.run_file poster.png --date 2027-05-18 --channel 현수막 --text "문구"
"""

import argparse
import json
import time
import uuid
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from app import repository
from app.config import BACKEND, get_settings
from app.db import SessionLocal
from app.models import Review
from app.worker import run_once
from s1_input.files import save_upload
from s5_judge.verify import CHANNELS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file", type=Path)
    ap.add_argument("--text", default="")
    ap.add_argument("--date", type=date.fromisoformat)
    ap.add_argument("--channel", choices=sorted(CHANNELS))
    ap.add_argument("--country", default="KR")
    a = ap.parse_args()
    load_dotenv(BACKEND.parent / ".env")
    settings = get_settings()
    review = Review(
        id=uuid.uuid4(),
        title=a.file.stem,
        requester="명령줄",
        file_name=a.file.name,
        copy_text=a.text,
        post_date=a.date,
        channel=a.channel,
        target_country=a.country.upper(),
    )
    with a.file.open("rb") as f:
        save_upload(a.file.name, f, settings.storage_dir / str(review.id))
    with SessionLocal() as s:
        repository.create_review(s, review)
        s.commit()
        while True:  # 워커가 따로 떠 있으면 그쪽이 처리할 수도 있다
            if not run_once(settings):
                time.sleep(1)  # 다시 하기를 기다리는 중
            s.refresh(review)
            if review.status != "analyzing":
                break
    print(json.dumps(review.verdict, ensure_ascii=False, indent=2) if review.verdict else "파일을 읽지 못했어요.")


if __name__ == "__main__":
    main()
