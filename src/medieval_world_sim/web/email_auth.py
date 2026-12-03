"""Opt-in localhost email signup/recovery. No plaintext passwords in storage.

The delivery callback is supplied by the server configuration. Only the
isolated preview may print links to the operator's terminal.
"""
from __future__ import annotations

import secrets
import hmac
import time
from urllib.parse import quote
from . import accounts
from ..errors import ActionError


class EmailAuth:
    def __init__(self, game, deliver, base_url):
        self.game, self.deliver, self.base_url = game, deliver, base_url
        with game._lock:
            game.db.executescript("""
                CREATE TABLE IF NOT EXISTS email_challenges(
                    digest BLOB PRIMARY KEY, purpose TEXT NOT NULL,
                    email TEXT NOT NULL COLLATE NOCASE, expires INTEGER NOT NULL,
                    display_name TEXT, salt BLOB, password_hash BLOB,
                    UNIQUE(purpose,email)
                );
                CREATE TABLE IF NOT EXISTS verified_emails(
                    actor_id TEXT PRIMARY KEY REFERENCES accounts(actor_id)
                );
            """)

    def _issue(self, email, purpose, display_name=None, salt=None, password_hash=None):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.game._lock:
            db = self.game.db
            db.execute("DELETE FROM email_challenges WHERE expires<=?", (now,))
            row = db.execute("SELECT expires FROM email_challenges WHERE purpose=? AND email=?",
                             (purpose, email)).fetchone()
            # Suppress repeated delivery for the same address for one minute.
            lifetime = 86400 if purpose == "verify" else 1800
            if row and row[0] > now + lifetime - 60:
                return
            if db.execute("SELECT COUNT(*) FROM email_challenges").fetchone()[0] >= 1000:
                raise ActionError("Please try again later")
            db.execute("INSERT OR REPLACE INTO email_challenges VALUES(?,?,?,?,?,?,?)",
                       (accounts._digest(token), purpose, email, now + lifetime,
                        display_name, salt, password_hash))
        try:
            self.deliver(email, purpose, self.base_url + "/#" + purpose + "=" + quote(token))
        except Exception:
            with self.game._lock:
                self.game.db.execute("DELETE FROM email_challenges WHERE digest=?",
                                     (accounts._digest(token),))
            raise ActionError("Email service unavailable. Please try again later") from None

    def register(self, email, password, name):
        email, name = accounts.validate_registration(email, password, name)
        if "@" not in email:
            raise ActionError("Enter a valid email address")
        salt = secrets.token_bytes(16)
        hashed = accounts._password_hash(password, salt)
        with self.game._lock:
            exists = self.game.db.execute("SELECT actor_id FROM accounts WHERE username=?", (email,)).fetchone()
        if exists:
            # Identical browser response for existing and new emails. A
            # verified existing owner gets a recovery link instead.
            self.request_reset(email)
        else:
            self._issue(email, "verify", name, salt, hashed)

    def request_reset(self, email):
        if not isinstance(email, str) or len(email) > 254 or "@" not in email:
            return
        email = email.strip().lower()
        with self.game._lock:
            row = self.game.db.execute(
                "SELECT a.actor_id FROM accounts a JOIN verified_emails v ON v.actor_id=a.actor_id WHERE a.username=?",
                (email,)).fetchone()
        if row:
            self._issue(email, "reset")

    def _challenge(self, token, purpose):
        if not isinstance(token, str) or not 32 <= len(token) <= 128:
            raise ActionError("Invalid or expired email link")
        digest = accounts._digest(token)
        row = self.game.db.execute(
            "SELECT email,display_name,salt,password_hash FROM email_challenges "
            "WHERE digest=? AND purpose=? AND expires>?",
            (digest, purpose, int(time.time()))).fetchone()
        if not row:
            raise ActionError("Invalid or expired email link")
        return digest, row

    def verify(self, token, password):
        import json
        with self.game._lock:
            digest, (email, name, salt, hashed) = self._challenge(token, "verify")
            if not isinstance(password, str) or len(password)>128 or not hmac.compare_digest(
                    accounts._password_hash(password, salt), hashed):
                raise ActionError("Incorrect registration password")
            return accounts.register_hashed(
                self.game, email, name, salt, hashed, None,
                lambda obj: json.dumps(obj, sort_keys=True, separators=(",", ":")),
                verified_digest=digest)

    def reset(self, token, password):
        accounts.validate_registration("placeholder@example.com", password, "Placeholder")
        salt = secrets.token_bytes(16)
        hashed = accounts._password_hash(password, salt)
        with self.game._lock:
            digest, (email, _, _, _) = self._challenge(token, "reset")
            db = self.game.db
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT a.actor_id FROM accounts a JOIN verified_emails v ON v.actor_id=a.actor_id WHERE a.username=?",
                                 (email,)).fetchone()
                if not row:
                    raise ActionError("Invalid or expired email link")
                actor = row[0]
                db.execute("UPDATE accounts SET salt=?,password_hash=?,failed_logins=0,blocked_until=0 WHERE actor_id=?",
                           (salt, hashed, actor))
                db.execute("DELETE FROM sessions WHERE actor_id=?", (actor,))
                db.execute("DELETE FROM email_challenges WHERE digest=?", (digest,))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
