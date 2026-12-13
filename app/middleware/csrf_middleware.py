"""
CSRF (Cross-Site Request Forgery) protection middleware for FastAPI.
"""
import secrets
from typing import Optional, Set
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import hashlib
import hmac

class CSRFMiddleware(BaseHTTPMiddleware):
    """
    CSRF protection middleware that implements double-submit cookie pattern.

    How it works:
    1. For state-changing requests (POST, PUT, DELETE, PATCH), requires a CSRF token
    2. Token must be present in both cookie and header/form data
    3. Tokens must match to proceed with request
    4. New tokens are generated for each session
    """

    def __init__(
        self,
        app,
        cookie_name: str = "csrf_token",
        header_name: str = "X-CSRF-Token",
        form_field_name: str = "csrf_token",
        secret_key: str = None,
        secure: bool = True,
        httponly: bool = False,  # Must be False for JavaScript to read
        samesite: str = "strict",
        token_length: int = 32,
        max_age: int = 3600 * 24,  # 24 hours
        exclude_paths: Optional[Set[str]] = None,
        exclude_methods: Optional[Set[str]] = None
    ):
        super().__init__(app)
        self.cookie_name = cookie_name
        self.header_name = header_name
        self.form_field_name = form_field_name
        self.secret_key = secret_key or secrets.token_urlsafe(32)
        self.secure = secure
        self.httponly = httponly
        self.samesite = samesite
        self.token_length = token_length
        self.max_age = max_age
        self.exclude_paths = exclude_paths or set()
        self.exclude_methods = exclude_methods or {"GET", "HEAD", "OPTIONS"}

    def generate_csrf_token(self) -> str:
        """Generate a new CSRF token."""
        return secrets.token_urlsafe(self.token_length)

    def sign_token(self, token: str) -> str:
        """Sign a token with the secret key."""
        signature = hmac.new(
            self.secret_key.encode(),
            token.encode(),
            hashlib.sha256
        ).hexdigest()
        return f"{token}.{signature}"

    def verify_token(self, signed_token: str) -> Optional[str]:
        """Verify a signed token and return the original token if valid."""
        try:
            token, signature = signed_token.rsplit(".", 1)
            expected_signature = hmac.new(
                self.secret_key.encode(),
                token.encode(),
                hashlib.sha256
            ).hexdigest()

            if hmac.compare_digest(signature, expected_signature):
                return token
            return None
        except (ValueError, AttributeError):
            return None

    async def dispatch(self, request: Request, call_next):
        cookie = request.cookies.get(self.cookie_name)
        current = self.verify_token(cookie) if cookie else None
        token = current or self.generate_csrf_token()
        request.state.csrf_token = token
        if request.method not in self.exclude_methods and request.url.path not in self.exclude_paths:
            supplied = request.headers.get(self.header_name)
            if not supplied and request.headers.get("content-type", "").startswith("application/json"):
                try:
                    body = await request.json()
                    supplied = body.get(self.form_field_name) if isinstance(body, dict) else None
                except ValueError:
                    supplied = None
            if (not current or not isinstance(supplied, str) or not supplied.isascii()
                    or not hmac.compare_digest(supplied, current)):
                return JSONResponse(status_code=403, content={
                    "detail": "CSRF token validation failed",
                    "error": "missing_or_invalid_csrf_token",
                })

        response = await call_next(request)
        if not current:
            response.set_cookie(self.cookie_name, self.sign_token(token), max_age=self.max_age,
                                secure=self.secure, httponly=self.httponly,
                                samesite=self.samesite, path="/")
        response.headers[self.header_name] = token
        return response


class CSRFProtect:
    def __init__(self, app=None, **kwargs):
        self.config = kwargs
        if app is not None:
            self.init_app(app)

    def init_app(self, app):
        app.add_middleware(CSRFMiddleware, **self.config)

        @app.get("/api/csrf-token")
        async def token_for_client(request: Request, response: Response):
            response.headers["Cache-Control"] = "no-store"
            return {"csrf_token": get_csrf_token(request)}


def get_csrf_token(request: Request) -> Optional[str]:
    return getattr(request.state, "csrf_token", None)
