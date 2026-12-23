from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool
from app.core.config import get_settings

engine = create_engine(get_settings().sqlalchemy_url, poolclass=NullPool, connect_args={"prepare_threshold": None})
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
