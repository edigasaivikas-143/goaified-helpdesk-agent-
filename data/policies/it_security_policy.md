# IT Security & Equipment Policy (v2026.1)

## Password Reset & Multi-Factor Authentication (MFA)
- Employees locked out of Okta/Google Workspace can trigger a self-service reset via the IT portal or ask the Helpdesk Agent to open a `P1 - Access` IT ticket.
- Hardware MFA or Authenticator App MFA is mandatory for all production, cloud, and GitHub accounts. SMS OTP alone is not permitted for engineering roles.

## VPN & Remote Access Troubleshooting
- If VPN fails to connect: (1) verify system clock is synced, (2) disconnect corporate Wi-Fi/hotspot and retry, (3) clear stale WireGuard profile and re-authenticate SSO.
- If the issue persists for more than 15 minutes, open an IT ticket under category `NETWORK`.

## Laptop Replacement & Hardware SLA
- Critical hardware failures (dead motherboard, screen crack, battery swelling) have a **4-business-hour response SLA** and a **24-hour loaner laptop SLA**.
- Standard battery/peripheral replacements are fulfilled within **3 business days**.
- Laptops are eligible for a standard refresh every **36 months**.

## Phishing & Security Incident Reporting
- Never click suspicious links or share OTPs. Report suspected phishing immediately via an IT ticket marked `SECURITY / CRITICAL` — the InfoSec team responds within **15 minutes**.
