from alembic import context
from sqlalchemy import create_engine, pool

from apps.api.config import Settings
from apps.api.models import Base, FiniteDecimal, UTCDateTime


def render_type(kind: str, obj: object, context: object) -> str | bool:
    if kind == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    if kind == "type" and isinstance(obj, FiniteDecimal):
        return "sa.Numeric(precision=24, scale=10)"
    return False


config = Settings()  # type: ignore[call-arg]
url = config.database_url.get_secret_value()
if context.is_offline_mode():
    context.configure(
        url=url, target_metadata=Base.metadata, literal_binds=True, render_item=render_type
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=Base.metadata, render_item=render_type
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
