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
   and a password of at least 12 characters.
2. Follow the verification link printed in the preview terminal. Confirm the
   original password, then choose your lineage and appearance.
3. Continue to the welcome page and enter the realm.
4. Sign out and test Forgot password. Follow the reset link printed in the
   terminal and sign in with your new password.

Preview messages are printed locally, never sent to actual email addresses.
Verification and recovery links expire and can only be used once.
Only salted scrypt hashes are persisted, not plaintext passwords.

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
operational monitoring.
