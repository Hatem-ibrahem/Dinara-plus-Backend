"""Thin client for Supabase Auth (GoTrue) and Storage REST APIs."""
import httpx
import logging
log = logging.getLogger("dinara")
from app.core.config import get_settings
from app.core.errors import AppError


class Supabase:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.s = get_settings()
        self.transport = transport

    def _call(self, method: str, path: str, *, key: str | None = None, token: str | None = None, headers=None, **kw):
        key = key or self.s.SUPABASE_ANON_KEY
        h = {"apikey": key, **(headers or {})}
        # New-style sb_ keys are not JWTs and must not be sent as a bearer token.
        if token:
            h["Authorization"] = f"Bearer {token}"
        elif key and not key.startswith("sb_"):
            h["Authorization"] = f"Bearer {key}"
        try:
            with httpx.Client(base_url=self.s.SUPABASE_URL, timeout=20, transport=self.transport) as c:
                r = c.request(method, path, headers=h, **kw)
        except httpx.HTTPError:
            raise AppError(503, "خدمة المصادقة أو التخزين غير متاحة حالياً", "upstream_unavailable")
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {}
            log.error(
                "Supabase error: method=%s path=%s status=%s code=%s message=%s",
                method,
                path,
                r.status_code,
                body.get("code") or body.get("error_code") or body.get("error"),
                body.get("msg") or body.get("message") or body.get("error_description")
            )
            code = str(body.get("error_code") or body.get("error") or "")
            if r.status_code == 429:
                raise AppError(429, "محاولات كثيرة، حاول لاحقاً", "rate_limited")
            if code in ("invalid_credentials", "invalid_grant"):
                raise AppError(401, "بيانات الدخول غير صحيحة", "invalid_credentials")
            if code == "email_not_confirmed":
                raise AppError(403, "يرجى تأكيد البريد الإلكتروني أولاً", "email_not_confirmed")
            if code in ("user_already_exists", "email_exists"):
                raise AppError(409, "البريد الإلكتروني مسجل بالفعل", "conflict")
            if code == "weak_password":
                raise AppError(422, "كلمة المرور ضعيفة", "weak_password")
            raise AppError(502 if r.status_code >= 500 else 400, "تعذر إتمام العملية لدى Supabase", "upstream_error")
        return r

    def _json(self, *a, **kw):
        r = self._call(*a, **kw)
        return r.json() if r.content else {}

    # ---- auth
    def sign_up(self, email, password, metadata):
        return self._json("POST", "/auth/v1/signup", json={"email": email, "password": password, "data": metadata})

    def sign_in(self, email, password):
        return self._json("POST", "/auth/v1/token", params={"grant_type": "password"},
                          json={"email": email, "password": password})

    def refresh(self, refresh_token):
        return self._json("POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
                          json={"refresh_token": refresh_token})

    def logout(self, access_token):
        self._call("POST", "/auth/v1/logout", token=access_token)

    def recover(self, email):
        self._call("POST", "/auth/v1/recover", params={"redirect_to": self.s.PASSWORD_RESET_REDIRECT_URL},
                   json={"email": email})

    def resend(self, email):
        self._call("POST", "/auth/v1/resend", json={"type": "signup", "email": email})

    def update_password(self, access_token, password):
        self._call("PUT", "/auth/v1/user", token=access_token, json={"password": password})

    def delete_user(self, user_id):
        self._call("DELETE", f"/auth/v1/admin/users/{user_id}", key=self.s.SUPABASE_SERVICE_ROLE_KEY)

    # ---- storage (service role: server side only)
    @property
    def _svc(self):
        return self.s.SUPABASE_SERVICE_ROLE_KEY

    def signed_upload_url(self, bucket, path) -> str:
        d = self._json("POST", f"/storage/v1/object/upload/sign/{bucket}/{path}", key=self._svc, json={})
        return f"{self.s.SUPABASE_URL}/storage/v1{d['url']}"

    def upload(self, bucket, path, data: bytes, mime: str):
        self._call("POST", f"/storage/v1/object/{bucket}/{path}", key=self._svc, content=data,
                   headers={"Content-Type": mime})

    def inspect(self, bucket, path) -> tuple[int, bytes]:
        """Return (size, first 16 bytes) of a stored object."""
        r = self._call("GET", f"/storage/v1/object/{bucket}/{path}", key=self._svc, headers={"Range": "bytes=0-15"})
        total = r.headers.get("content-range", "").rpartition("/")[2]
        return (int(total) if total.isdigit() else len(r.content)), r.content[:16]

    def remove(self, bucket, path):
        self._call("DELETE", f"/storage/v1/object/{bucket}/{path}", key=self._svc)

    def signed_url(self, bucket, path, expires=300) -> str:
        d = self._json("POST", f"/storage/v1/object/sign/{bucket}/{path}", key=self._svc, json={"expiresIn": expires})
        return f"{self.s.SUPABASE_URL}/storage/v1{d['signedURL']}"

    def public_url(self, bucket, path) -> str:
        return f"{self.s.SUPABASE_URL}/storage/v1/object/public/{bucket}/{path}"


def get_supabase() -> Supabase:
    return Supabase()
