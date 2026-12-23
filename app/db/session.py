from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool
from app.core.config import get_settings


@lru_cache
def get_sessionmaker():
    # Serverless: no app-side pool (Supavisor pools for us). prepare_threshold=None
    # is required by the Supabase transaction pooler (port 6543).
    engine = create_engine(get_settings().sqlalchemy_url, poolclass=NullPool,
                           connect_args={"prepare_threshold": None, "connect_timeout": 10})
    return sessionmaker(engine, expire_on_commit=False)


def get_db():
    db: Session = get_sessionmaker()()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
