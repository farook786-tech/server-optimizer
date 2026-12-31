"""Run migrations and launch the Render beta without printing credentials."""
import os
import subprocess
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit, unquote


def main():
    raw = os.environ.get("DATABASE_URL", "")
    url = urlsplit(raw)
    if url.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"} or not url.hostname or not url.password:
        raise SystemExit("A valid PostgreSQL DATABASE_URL is required.")
    params = dict(parse_qsl(url.query, keep_blank_values=True))
    params.pop("ssl", None)
    params["sslmode"] = "require"
    sync_url = urlunsplit(("postgresql+psycopg2", url.netloc, url.path, urlencode(params), ""))
    env = os.environ.copy()
    env["DATABASE_URL"] = sync_url
    env["POSTGRES_PASSWORD"] = unquote(url.password)
    env.setdefault("APP_ENV", "production")
    if len(env.get("SECRET_KEY", "")) < 32:
        raise SystemExit("A random SECRET_KEY of at least 32 characters is required.")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)
    params.pop("sslmode", None)
    params.pop("channel_binding", None)
    params["ssl"] = "require"
    env["DATABASE_URL"] = urlunsplit(("postgresql+asyncpg", url.netloc, url.path, urlencode(params), ""))
    os.execve(sys.executable, [sys.executable, "-m", "uvicorn", "backend.app.render_app:app", "--host", "0.0.0.0", "--port", env.get("PORT", "10000")], env)


if __name__ == "__main__":
    main()
