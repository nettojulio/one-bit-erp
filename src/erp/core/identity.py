"""Política aplicada a claims já autenticadas pelo OIDC do Streamlit."""

from dataclasses import dataclass
import math
import time


class AccessDenied(Exception):
    pass


class InvalidSession(AccessDenied):
    """Identidade ausente, malformada ou expirada exige novo login."""


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str
    name: str
    expires_at: float

    def require_access(self, allowed_emails):
        if not math.isfinite(self.expires_at) or self.expires_at <= time.time():
            raise InvalidSession("Sua sessão expirou. Saia e entre novamente com Google.")
        if self.email not in {email.strip().lower() for email in allowed_emails}:
            raise AccessDenied("Esta conta não está autorizada a acessar o ERP.")


def identity_from_claims(claims, allowed_emails):
    """Não valida assinatura: recebe exclusivamente st.user autenticado pelo OIDC."""
    if (claims.get("is_logged_in") is not True
            or not isinstance(claims.get("iss"), str)
            or claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}
            or claims.get("email_verified") is not True):
        raise InvalidSession("Entre com uma conta Google com e-mail verificado.")
    try:
        subject = claims["sub"]
        email = claims["email"]
        expires = claims["exp"]
        if (not isinstance(subject, str) or not isinstance(email, str)
                or type(expires) not in (int, float)):
            raise ValueError
        subject = subject.strip()
        email = email.strip().lower()
        expires = float(expires)
    except (KeyError, ValueError, TypeError, OverflowError):
        raise InvalidSession("Não foi possível validar a identidade Google.") from None
    if not subject or not email or not math.isfinite(expires) or not expires > time.time():
        raise InvalidSession("Sessão Google inválida ou expirada. Entre novamente.")
    identity = GoogleIdentity(subject, email, str(claims.get("name") or email).strip(), expires)
    identity.require_access(allowed_emails)
    return identity
