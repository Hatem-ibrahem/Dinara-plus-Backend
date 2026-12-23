"""Base Dinara+ schema (skipped when it already exists in the Supabase project)."""
from pathlib import Path
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT to_regclass('public.profiles')")).scalar():
        return
    sql = (Path(__file__).parent / "sql" / "0001_schema.sql").read_text(encoding="utf-8")
    bind.connection.cursor().execute(sql)


def downgrade():
    raise RuntimeError("Refusing to drop the base schema automatically")
