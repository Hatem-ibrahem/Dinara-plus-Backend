"""Security fixes, missing columns/tables, sector reference data."""
from pathlib import Path
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = depends_on = None


def upgrade():
    sql = (Path(__file__).parent / "sql" / "0002_security_and_additions.sql").read_text(encoding="utf-8")
    op.get_bind().connection.cursor().execute(sql)


def downgrade():
    raise RuntimeError("Security fixes are forward-only")
