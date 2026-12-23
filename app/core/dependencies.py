import uuid
from dataclasses import dataclass
from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.errors import AppError, forbidden
from app.core.security import decode_token
from app.db.session import get_db
from app.models.models import Organization, OrganizationMember, Profile

bearer = HTTPBearer(auto_error=False, description="Supabase access token")


@dataclass
class CurrentUser:
    profile: Profile
    token: str
    org: Organization | None

    @property
    def id(self):
        return self.profile.id

    @property
    def is_admin(self):
        return self.profile.role == "admin" and self.profile.account_status == "active"


def user_org(db: Session, user_id: uuid.UUID) -> Organization | None:
    """The organisation the user acts for: owned first, otherwise membership."""
    owned = db.scalar(select(Organization).where(Organization.owner_user_id == user_id)
                      .order_by(Organization.created_at).limit(1))
    if owned:
        return owned
    return db.scalar(select(Organization).join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
                     .where(OrganizationMember.user_id == user_id).order_by(Organization.created_at).limit(1))


def optional_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer),
                  db: Session = Depends(get_db)) -> CurrentUser | None:
    if cred is None:
        return None
    claims = decode_token(cred.credentials)
    try:
        uid = uuid.UUID(claims["sub"])
    except ValueError:
        raise AppError(401, "جلسة الدخول غير صالحة", "invalid_token")
    profile = db.get(Profile, uid)
    if profile is None:
        raise AppError(401, "الحساب غير موجود", "invalid_token")
    if profile.account_status == "suspended":
        raise AppError(403, "تم إيقاف هذا الحساب", "account_suspended")
    return CurrentUser(profile, cred.credentials, user_org(db, uid))


def current_user(user: CurrentUser | None = Depends(optional_user)) -> CurrentUser:
    if user is None:
        raise AppError(401, "يجب تسجيل الدخول", "unauthenticated")
    return user


def admin_user(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    if not user.is_admin:
        raise forbidden()
    return user


def org_user(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    if user.org is None:
        raise forbidden("يجب أن يكون لديك منشأة مسجلة")
    return user


def seller_user(user: CurrentUser = Depends(org_user)) -> CurrentUser:
    """Factory or raw-material supplier organisation."""
    if user.org.org_type not in ("factory", "supplier"):
        raise forbidden("هذا الإجراء متاح للمصانع والموردين فقط")
    return user


@dataclass
class Page:
    page: int
    page_size: int


def paging(page: int = Query(1, ge=1, le=100000), page_size: int = Query(12, ge=1, le=100)) -> Page:
    return Page(page, page_size)


def rate_limit(name: str, limit: int, window_seconds: int = 60):
    """Fixed window limiter stored in Postgres so it works across serverless instances."""
    def dep(request: Request, db: Session = Depends(get_db)):
        if not get_settings().RATE_LIMIT_ENABLED:
            return
        ip = (request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
              or (request.client.host if request.client else "unknown"))
        count = db.execute(text(
            "INSERT INTO api_rate_limits AS r (key, window_start, count) VALUES (:k, now(), 1) "
            "ON CONFLICT (key) DO UPDATE SET "
            "count = CASE WHEN r.window_start < now() - make_interval(secs => :w) THEN 1 ELSE r.count + 1 END, "
            "window_start = CASE WHEN r.window_start < now() - make_interval(secs => :w) THEN now() ELSE r.window_start END "
            "RETURNING count"), {"k": f"{name}:{ip}"[:200], "w": window_seconds}).scalar_one()
        db.commit()
        if count > limit:
            raise AppError(429, "محاولات كثيرة، حاول بعد قليل", "rate_limited")
    return dep
