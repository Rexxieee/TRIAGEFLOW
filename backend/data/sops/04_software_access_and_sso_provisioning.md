# Software Access & SSO Provisioning SOP

## Supported Applications & Catalog
All standard SaaS and cloud access requests are submitted through the internal **SSO Access Catalog** (`https://access.internal.corp`) backed by Okta Workflows:
- **GitHub Organization:** Repository Read, Write, or Maintainer team membership.
- **Jira & Confluence:** Project Viewer (read-only) or Project Member (issue editing/sprints).
- **Figma:** Viewer (free) or Full Editor (paid design seat).
- **AWS IAM Identity Center (SSO):** `ReadOnlyAccess` for staging/production debugging, or `DeveloperPowerUser` for sandbox/staging accounts.

## Approval Matrix
- **Auto-Approved (No Manager Sign-Off Required):** Jira Viewer, Confluence Viewer, Figma Viewer, and GitHub Read access for public internal repositories. Provisioning completes within **15 minutes**.
- **Manager Approval Required:** GitHub Write/Maintainer teams, Figma paid Editor seats, Jira Project Admin, and **AWS SSO `ReadOnlyAccess`** roles. Submitting the request automatically pings your direct manager in Slack for one-click approval.
- **Security Ops Approval Required:** Elevated production AWS write/admin roles are never granted permanently and require a Security Ops ticket with Just-in-Time (JIT) 4-hour expiration.

## Provisioning SLA
- **Standard Provisioning SLA:** **24 business hours** from manager approval.
- Okta-integrated apps (GitHub, Jira, Figma) typically sync within 15 minutes after approval; AWS SSO permission set assignments propagate within 1 hour.
- If an approved role does not appear on your Okta dashboard after 1 hour, sign out of `https://sso.internal.corp` and sign back in to refresh your SAML assertion.
