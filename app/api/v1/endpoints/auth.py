import logging
import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.dependencies import CurrentUser, current_user, rate_limit
from app.core.errors import AppError, bad_request, conflict
from app.core.security import decode_token
from app.db.session import get_db
from app.models.models import Organization, Profile, Sector
from app.schemas.schemas import (ChangePassword, EmailOnly, Login, ProfilePatch, Refresh, Register, ResetPassword)
from app.services.supabase import Supabase, get_supabase
from app.utils.common import ok, to_dict

router = APIRouter(prefix="/auth", tags=["Auth"])
log = logging.getLogger("dinara")


def _session(d: dict):
    if not d.get("access_token"):
        return None
    return {k: d.get(k) for k in ("access_token", "refresh_token", "expires_in", "token_type")}


@router.post("/register", status_code=201, dependencies=[Depends(rate_limit("register", 5, 600))])
def register(body: Register, db: Session = Depends(get_db), sb: Supabase = Depends(get_supabase)):
    role = "oem_client" if body.account_type == "oem" else body.account_type
    if body.sector_id and not db.get(Sector, body.sector_id):
        raise bad_request("القطاع الصناعي غير موجود")
    res = sb.sign_up(body.email, body.password, {"full_name": body.contact_name, "role": role})
    user = res.get("user") or res
    if user.get("identities") == []:  # Supabase's obfuscated answer for an existing email
        raise conflict("البريد الإلكتروني مسجل بالفعل")
    uid = uuid.UUID(user["id"])
    try:
        profile = db.get(Profile, uid)
        if profile is None:
            raise AppError(500, "تعذر إنشاء ملف المستخدم، تأكد من تطبيق migrations", "profile_missing")
        profile.phone = body.phone
        org = Organization(owner_user_id=uid, name_ar=body.company_name, org_type=role, governorate=body.governorate,
                           phone=body.phone, email=body.email, sector_id=body.sector_id,
                           industrial_registry=body.industrial_registry)
        db.add(org)
        db.commit()
    except Exception:
        db.rollback()
        try:
            sb.delete_user(uid)
        except Exception:
            log.error("could not remove orphan auth user %s", uid)
        raise
    session = _session(res)
    return ok({"user_id": str(uid), "organization_id": str(org.id), "session": session,
               "email_confirmation_required": session is None}, "تم إنشاء الحساب")


def _me(db, profile: Profile, org):
    return {"profile": to_dict(profile), "organization": to_dict(org) if org else None}


@router.post("/login", dependencies=[Depends(rate_limit("login", 10))])
def login(body: Login, db: Session = Depends(get_db), sb: Supabase = Depends(get_supabase)):
    res = sb.sign_in(body.email, body.password)
    claims = decode_token(res["access_token"])
    profile = db.get(Profile, uuid.UUID(claims["sub"]))
    if profile is None or profile.account_status == "suspended":
        raise AppError(403, "تم إيقاف هذا الحساب أو أنه غير مكتمل", "account_suspended")
    return ok({"session": _session(res), "user": to_dict(profile)}, "تم تسجيل الدخول")


@router.post("/refresh", dependencies=[Depends(rate_limit("refresh", 30))])
def refresh(body: Refresh, sb: Supabase = Depends(get_supabase)):
    return ok(_session(sb.refresh(body.refresh_token)))


@router.post("/logout")
def logout(user: CurrentUser = Depends(current_user), sb: Supabase = Depends(get_supabase)):
    sb.logout(user.token)
    return ok(message="تم تسجيل الخروج")


@router.post("/forgot-password", dependencies=[Depends(rate_limit("forgot", 3, 600))])
def forgot(body: EmailOnly, sb: Supabase = Depends(get_supabase)):
    sb.recover(body.email)
    return ok(message="إذا كان البريد مسجلاً فسيصلك رابط إعادة التعيين")


@router.post("/resend-verification", dependencies=[Depends(rate_limit("resend", 3, 600))])
def resend(body: EmailOnly, sb: Supabase = Depends(get_supabase)):
    sb.resend(body.email)
    return ok(message="إذا كان الحساب بانتظار التأكيد فسيصلك البريد")


@router.post("/reset-password", dependencies=[Depends(rate_limit("reset", 5, 600))])
def reset(body: ResetPassword, sb: Supabase = Depends(get_supabase)):
    decode_token(body.access_token)  # token taken from the recovery link
    sb.update_password(body.access_token, body.new_password)
    return ok(message="تم تغيير كلمة المرور")


@router.post("/change-password", dependencies=[Depends(rate_limit("change", 5, 600))])
def change(body: ChangePassword, user: CurrentUser = Depends(current_user), sb: Supabase = Depends(get_supabase)):
    sb.sign_in(user.profile.email, body.current_password)
    sb.update_password(user.token, body.new_password)
    return ok(message="تم تغيير كلمة المرور")


@router.get("/me")
def me(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return ok(_me(db, user.profile, user.org))


@router.patch("/me")
def update_me(body: ProfilePatch, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(user.profile, k, v)
    db.commit()
    db.refresh(user.profile)
    return ok(_me(db, user.profile, user.org), "تم تحديث الملف الشخصي")
