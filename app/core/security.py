from functools import lru_cache
import jwt
from app.core.config import get_settings
from app.core.errors import AppError


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{get_settings().SUPABASE_URL}/auth/v1/.well-known/jwks.json", cache_keys=True)


def decode_token(token: str) -> dict:
    """Verify a Supabase access token (signature, expiry, audience, issuer)."""
    s = get_settings()
    try:
        if s.SUPABASE_JWT_SECRET:
            key, algs = s.SUPABASE_JWT_SECRET, ["HS256"]
        else:
            key, algs = _jwks().get_signing_key_from_jwt(token).key, ["ES256", "RS256"]
        return jwt.decode(token, key, algorithms=algs, audience="authenticated",
                          issuer=f"{s.SUPABASE_URL}/auth/v1", options={"require": ["exp", "sub", "aud"]})
    except jwt.PyJWTError:
        raise AppError(401, "جلسة الدخول غير صالحة أو منتهية", "invalid_token")
