# Okta MFA & Corporate Password Reset SOP

## Purpose & Scope
This standard operating procedure covers self-service corporate password resets, Okta Verify / Authenticator MFA re-enrollment after a phone upgrade or device replacement, account lockout cooldowns, and IT Helpdesk identity verification rules.

## Self-Service Password Reset
1. Open the corporate SSO login portal at `https://sso.internal.corp` and select **Need help signing in? -> Forgot password**.
2. Verify your identity using your enrolled hardware security key (YubiKey) or registered recovery email address.
3. Create a new passphrase with at least 14 characters. New passwords cannot match any of your previous 5 corporate passwords.
4. Once updated, macOS FileVault and corporate Wi-Fi credentials sync automatically within 5 minutes.

## Okta Verify & Authenticator MFA Re-Enrollment
- **If you still have a secondary MFA factor (YubiKey or SMS):**
  1. Sign into `https://sso.internal.corp` and navigate to **Settings -> Security Methods**.
  2. Click **Remove** next to your old **Okta Verify** or **Google Authenticator** enrollment.
  3. Select **Set up** on Okta Verify and scan the QR code from your new phone to restore push notifications and TOTP codes.
- **If you are locked out of all MFA factors (lost or upgraded phone):**
  1. Submit a support ticket with your employee ID and corporate email.
  2. IT Helpdesk performs mandatory identity verification via a 2-minute live video check with photo ID or direct manager confirmation in Slack `#it-approvals`.
  3. After verification, IT resets your Okta Verify factor and issues a single-use **15-minute temporary Okta Bypass Code** so you can enroll your new phone.

## Account Lockout Cooldown Policy
- Entering an incorrect password **5 consecutive times** triggers an automatic **15-minute account lockout cooldown**.
- Accounts unlock automatically once the 15-minute cooldown expires—no ticket is required unless you have forgotten your password or remain locked out after 15 minutes.
- Repeated lockouts from unfamiliar geographic locations must be escalated immediately to Security Ops as a Critical incident.
