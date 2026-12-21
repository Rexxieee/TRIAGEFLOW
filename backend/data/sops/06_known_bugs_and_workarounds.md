# Known Platform Bugs & Verified Workarounds SOP

## 1. Safari SSO Infinite Login / Cookie Redirect Loop
- **Symptom:** Users signing in on macOS/iOS Safari bounce repeatedly between `sso.internal.corp` and the application dashboard without completing login.
- **Root Cause:** Safari's **Intelligent Tracking Prevention ("Prevent cross-site tracking")** blocks third-party Okta session cookies during SAML/OIDC handshakes.
- **Verified Workaround:**
  1. In Safari, open **Settings -> Privacy** and temporarily uncheck **Prevent cross-site tracking** (or disable Content Blockers for the app domain).
  2. Clear cookies for `sso.internal.corp` and reload the page.
  3. Alternatively, sign in using **Google Chrome**, **Brave**, or **Firefox**, which are unaffected.

## 2. Large CSV Export Timeouts (> 50,000 Rows)
- **Symptom:** Exporting audit logs or analytics tables with more than **50,000 rows** fails in the browser with HTTP `504 Gateway Timeout` after 30 seconds.
- **Verified Workaround:**
  1. Open the Export dialog and switch **Export Mode** from *Instant Download* to **Async Background Export**.
  2. The worker compiles the CSV asynchronously and emails you a pre-signed download link valid for **24 hours**.
  3. If you require an immediate download, narrow the date picker to **30-day chunks** (keeping each export under 50,000 rows).

## 3. Public API HTTP 429 Rate-Limit Backoff
- **Symptom:** Automated integrations receive `HTTP 429 Too Many Requests` when bursting webhook or REST requests.
- **Verified Workaround:**
  1. Inspect the **`Retry-After`** (seconds) and **`X-RateLimit-Reset`** (Unix epoch) response headers before retrying.
  2. Implement exponential backoff with jitter (`2s -> 6s -> 18s`) on `429` responses instead of immediate tight-loop retries.
  3. Consolidate high-frequency updates into batch payloads where supported, or open a Medium-priority ticket to request a higher API tier quota.
