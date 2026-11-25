"""Database-backed authentication throttling."""

import hashlib
import hmac
import json
import os

from flask import current_app, request


def consume_attempt(connection, action, limit, seconds, identity=None):
    peer = request.headers.get("X-Vercel-Forwarded-For") if os.getenv("VERCEL") == "1" else None
    peer = (peer or request.remote_addr or "unknown").split(",")[0].strip()
    scope = json.dumps([action, peer, identity]).encode()
    secret = current_app.secret_key
    key = secret.encode() if isinstance(secret, str) else secret
    bucket = hmac.new(key, scope, hashlib.sha256).hexdigest()
    connection.execute("DELETE FROM auth_throttle WHERE expires_at <= now()")
    row = connection.execute("""
        INSERT INTO auth_throttle (bucket,attempts,expires_at)
        VALUES (%s,1,now() + make_interval(secs => %s))
        ON CONFLICT (bucket) DO UPDATE
        SET attempts = LEAST(auth_throttle.attempts + 1, %s)
        RETURNING attempts
    """, (bucket, seconds, limit+1)).fetchone()
    return row["attempts"] <= limit
