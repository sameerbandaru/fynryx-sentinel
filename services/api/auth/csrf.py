import hmac
import secrets


def issue_csrf() -> str:
    return secrets.token_urlsafe(32)


def verify_csrf(header_token: str | None, cookie_token: str | None) -> bool:
    if not header_token or not cookie_token:
        return False
    return hmac.compare_digest(header_token, cookie_token)
