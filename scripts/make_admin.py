"""Promote an already registered user: python -m scripts.make_admin you@example.com"""
import sys
from sqlalchemy import select
from app.db.session import get_sessionmaker
from app.models.models import Profile

if len(sys.argv) != 2:
    sys.exit(__doc__)
with get_sessionmaker()() as db:
    p = db.scalar(select(Profile).where(Profile.email == sys.argv[1]))
    if not p:
        sys.exit("No profile with this email. Register first.")
    p.role = "admin"
    db.commit()
    print("admin:", p.email)
