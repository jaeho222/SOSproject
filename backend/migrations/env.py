import warnings

from alembic import context

from app.db import engine
from app.models import Base


def include_object(obj, name, type_, reflected, compare_to):
    # 벡터 열의 타입은 pgvector 설치 여부에 따라 달라서 자동 비교에서 뺀다
    return not (type_ == "column" and name == "embedding")


# alembic check가 pgvector의 타입 이름을 모른다고 알리는 경고는 의미가 없다
warnings.filterwarnings("ignore", message="Did not recognize type .vector")

with engine.connect() as connection:
    context.configure(
        connection=connection, target_metadata=Base.metadata, compare_type=True, include_object=include_object
    )
    with context.begin_transaction():
        context.run_migrations()
