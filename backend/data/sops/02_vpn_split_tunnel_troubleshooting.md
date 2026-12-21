# Corporate WireGuard VPN & Split-Tunnel Troubleshooting SOP

## Split-Tunnel Configuration Overview
Corporate endpoints connect through **WireGuard VPN** using split-tunnel routing so general internet traffic bypasses the VPN while private corporate subnets (`10.0.0.0/8`, `172.16.0.0/12`) and internal DNS zones (`*.internal.corp`, staging, and observability dashboards) route securely through the corporate gateway (`10.10.0.53`).

## Fixing Internal DNS Resolution (`*.internal.corp`)
If external websites load normally while connected to WireGuard VPN but internal `*.internal.corp` staging hosts fail DNS lookup, flush your local DNS cache and reconnect the tunnel:

- **macOS (Terminal):**
  ```bash
  sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
  ```
- **Windows (PowerShell or Command Prompt as Administrator):**
  ```powershell
  ipconfig /flushdns
  ```
- Toggle the WireGuard corporate profile **Deactivate -> Activate** and confirm `DNS = 10.10.0.53` is listed in the active tunnel configuration.

## Resolving Error 412 & Connection Timeouts
- **Error 412 (Stale Handshake / Expired Device Key):**
  1. Device WireGuard keys rotate automatically every 90 days.
  2. Sign into the self-service VPN portal at `https://vpn.internal.corp` via Okta SSO and click **Regenerate Profile**.
  3. Delete the expired tunnel in the WireGuard client and import the newly downloaded `.conf` file.
- **Connection Timeout on Hotel, Airport, or Guest Wi-Fi:**
  1. Standard WireGuard uses **UDP port 51820**, which restrictive guest networks frequently block.
  2. Switch from the default `Corp-Split-UDP` profile to the backup `Corp-Fallback-TCP443` profile, which tunnels over HTTPS port 443.

## When to Escalate to NetOps
Escalate to the Network Operations (`NetOps`) team if:
- Error 412 persists after regenerating a fresh WireGuard profile.
- Tunnel latency exceeds 250ms or packet loss exceeds 5% across multiple networks.
- Multiple employees report regional VPN concentrator timeouts simultaneously (treat as P1/P2 incident).
