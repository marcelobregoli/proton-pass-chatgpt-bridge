# Proton Pass — ChatGPT desktop bridge

## Free-plan architecture

The active route uses the signed-in Proton Pass desktop app plus Proton's official
browser extension. No AI-agent token, paid plan, vault export, clipboard extraction,
or password API is required.

### Safety boundary

- ChatGPT/ReMCP may check whether Proton Pass is running and whether the official
  extension is installed/enabled in a known browser profile.
- Do not inspect Proton Pass item-detail UI through accessibility snapshots. Some
  controls expose password text as accessible names.
- Do not read accessibility control names/values, clipboard contents, local vault
  databases, browser password stores, session files, or secrets.
- Do not return passwords, notes, TOTP seeds/codes, recovery codes, or private keys.
- Website autofill must happen inside Proton's official extension. ChatGPT can
  navigate to the target website and stop for user approval where needed; the
  extension itself handles credential insertion.
- Never submit a payment, create an account, change security settings, or delete
  an item without explicit user authorization.

## Health check

Run:

```bash
~/.local/bin/proton-pass-bridge status
```

The command reports only:
- Proton Pass process running/not running.
- Whether Proton Pass extension is installed/enabled in the configured Brave
  profile and dedicated Firefox automation profile.
- Explicit false flags for secret, vault, clipboard and UI-tree access.

## Browser extension

Proton's official guide confirms the Free plan supports the extension and that
the Chrome extension also works in Brave:
https://proton.me/support/pass-setup

Brave extension listing (official Chrome Web Store):
https://chromewebstore.google.com/detail/proton-pass-free-password/ghmbeldphafepmbegfdlkpapadhbakde

The extension is not installed in the inspected Brave or dedicated Firefox
automation profiles as of 2026-11-27. Installation and permission approval must
be completed by the account owner in the browser. After installation, sign in
using Proton's own flow and enable site access as desired.

## Optional agent-token adapter

`bridge.py` and `setup-agent-token.sh` are legacy optional components for plans
that support Proton Pass AI-agent tokens. The legacy adapter is available as
`~/.local/bin/proton-pass-agent-token-bridge`; it is not required for Proton Free.
The canonical `proton-pass-bridge` command runs the safe desktop health check above.
Do not prompt for a token or upgrade for this workflow.
