# Registration rehearsal

The new registration flow can be exercised independently of your saved realm.
From the repository root, in a separate terminal:

```powershell
python -m medieval_world_sim.web --onboarding-preview --port 8766
```

Open http://127.0.0.1:8766. This starts a disposable multiplayer database,
with a separate session cookie. It never opens your existing realm database.
Restart the preview to begin with a fresh realm.

## Try it

1. Expand Create account and enter a test email, a name such as Knight_123,
   and a password of at least 15 characters.
2. Follow the verification link printed in the preview terminal. The normal
   sign-in screen confirms verification and pre-fills your email; enter your
   original password, then choose your lineage and appearance. Complete this
   first sign-in in the tab where the link opened (within 30 minutes).
3. Continue to the welcome page and enter the realm.
4. Sign out and test Forgot password. Follow the reset link printed in the
   terminal and sign in with your new password.

Preview messages are printed locally, never sent to actual email addresses.
Verification and recovery links expire and can only be used once.
Only salted scrypt hashes are persisted, not plaintext passwords. New
email-auth signup and reset hashes use the OWASP scrypt profile N=32768,
r=8, p=3, with 128 random salt bits. Legacy 16-byte salts remain supported
at their original work factor, so existing invite-based accounts can still
sign in; password reset produces a stronger hash. Email links and first-login
proofs are independent 256-bit random values; only their SHA-256 digests are
stored on the server. The link is exchanged for a separate 30-minute proof
in the browser tab before account creation. This prevents an unsolicited
verification click from activating an attacker-created password. The proof
is removed from tab storage after successful sign-in.

## Real email delivery

The normal invite-based realm is unchanged until email authentication is
explicitly enabled. For local SMTP integration testing, `--email-auth`
requires `OATHMERE_SMTP_HOST` and `OATHMERE_SMTP_FROM`; optional settings
are `OATHMERE_SMTP_PORT` (default 465), `OATHMERE_SMTP_USER` and
`OATHMERE_SMTP_PASSWORD`. Credentials belong in the environment, not source
control. This local implementation generates localhost email links.

Existing invite-created accounts retain their sign-in behavior; email recovery
is presently enabled for verified-email accounts only. Before public launch,
configure the public HTTPS origin and email provider, establish a verified-email
enrollment path for legacy accounts, and review delivery, abuse controls and
operational monitoring. Specifically, require TLS and Secure session cookies,
a compromised-password blocklist, distributed IP and account-based throttles,
enumeration-resistant asynchronous email delivery, restricted database and
backup access, and account/email-change security. Consider passkeys or MFA
for administrators and optionally for players. Email recovery depends on
the security of the user's mailbox. Do not expose this development server
directly to the internet.

References: OWASP Password Storage and Email Validation and Verification
Cheat Sheets; NIST SP 800-63B-4 (Authentication and Authenticator Management).
