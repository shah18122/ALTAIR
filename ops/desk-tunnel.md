# The DCV desktop over Cloudflare (altair.thesmitshah.com)

Open the ALTAIR desktop at `https://altair.thesmitshah.com` from any network,
with no pem key and no SSH tunnel. Since 2026-12-08 there is no Cloudflare
Access gate on the desktop (Smit's choice: the email OTP never arrived), so the
DCV Linux-password login is the only lock: keep that password long and unique. `/fyers/*` on the same
host stays open for the FYERS redirect and webhook.

## What carries what

One Cloudflare tunnel, `altair`, run by `cloudflared` on the server
(`/etc/cloudflared/config.yml`, written by `ops/linux/desk_tunnel.sh`):

| Path on altair.thesmitshah.com | Goes to | Access |
|---|---|---|
| `/fyers/*` | `http://127.0.0.1:80` (altair-fyers-callback.service) | Bypass (everyone) |
| everything else | `https://localhost:8443` (DCV, noTLSVerify) | none (DCV password only) |

- The market feed, the recorder and FYERS orders do **not** use the tunnel:
  they keep their direct path (AF_XDP on enp39s0, DPDK on the spare card).
- `cloudflared` dials out to Cloudflare's Mumbai edge, so no port opens on the
  server. It is pinned to the housekeeping cores (`ops/linux/housekeeping.sh`,
  0,4 on the c7i) with Nice=10, never on the isolated cores 1-3 and 5-7.
- The SSH path stays as the fallback:
  `ssh -i altair.pem -p 443 -L 8443:localhost:8443 ubuntu@<ip>`, then
  `https://localhost:8443`.

## One-time setup

1. **Server login:** `cloudflared tunnel login` as ubuntu, open the link,
   authorize thesmitshah.com. This leaves `~/.cloudflared/cert.pem` (server only).
2. **Access apps** (Zero Trust -> Access -> Applications -> Add -> Self-hosted):
   - *ALTAIR desktop* (optional, removed 2026-12-08): domain
     `altair.thesmitshah.com`, path empty; policy Allow, Include -> Emails ->
     Smit's email. Without it, the script prints a WARNING that the desktop is
     public; that is expected now.
   - *ALTAIR FYERS*: domain `altair.thesmitshah.com`, path `fyers`;
     policy **Bypass**, Include -> Everyone.
3. **Tunnel:** `sudo ops/linux/desk_tunnel.sh --dns` creates the tunnel,
   writes the config, installs and pins the service, and points
   altair.thesmitshah.com at it. It must end with
   `OK: Cloudflare Access guards the desktop.`; a WARNING means the desktop is
   public, so fix step 2 at once (or `sudo systemctl stop cloudflared`).

Do step 2 before step 3, so the desktop is never public, even for a minute.

## Undo

- `sudo systemctl disable --now cloudflared`: the desktop and the FYERS page
  are off the internet; SSH and DCV on the server are untouched.
- The old dashboard-managed tunnel for altair.thesmitshah.com (connector was
  never on this server) can be deleted in Zero Trust -> Networks -> Tunnels.
