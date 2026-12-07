# The DCV desktop over Cloudflare (desk.thesmitshah.com)

Open the ALTAIR desktop at `https://desk.thesmitshah.com` from any network,
with no pem key and no SSH tunnel. Only Smit's email gets past Cloudflare
Access; DCV's own Linux-password login still follows.

## What carries what

- **Through the tunnel:** the DCV picture (WebSocket over TLS) and the FYERS
  browser login / webhook page at `altair.thesmitshah.com/fyers/*`.
- **Not through it:** the market feed, the recorder and FYERS orders. They keep
  their direct path (AF_XDP on enp39s0, DPDK on the spare card).
- `cloudflared` dials out to Cloudflare's Mumbai edge, so no port opens on the
  server. It is pinned to the housekeeping cores (`ops/linux/housekeeping.sh`,
  0,4 on the c7i) with Nice=10, never on the isolated cores 1-3 and 5-7.
- The SSH path stays as the fallback:
  `ssh -i altair.pem -p 443 -L 8443:localhost:8443 ubuntu@<ip>`, then
  `https://localhost:8443`.

## Why desk.thesmitshah.com and not desk.altair.thesmitshah.com

Cloudflare's free Universal SSL certificate covers `thesmitshah.com` and one
level below it (`*.thesmitshah.com`). A two-level name such as
`desk.altair.thesmitshah.com` fails TLS unless Advanced Certificate Manager is
bought. `altair.thesmitshah.com` itself keeps serving the FYERS redirect and
webhook, which must stay reachable without an Access login.

## One-time setup

1. **Connector (server):** `sudo ops/linux/desk_tunnel.sh` asks for the tunnel
   token once (Zero Trust -> Networks -> Tunnels -> the tunnel that serves
   altair.thesmitshah.com -> Configure -> the string after `service install`),
   installs the service and pins it. Stop cloudflared on any other machine that
   used the same tunnel (the old Windows PC).
2. **Hostname (dashboard):** in the same tunnel, add a published application /
   public hostname:
   - Subdomain `desk`, domain `thesmitshah.com`, path empty
   - Service `HTTPS`, URL `localhost:8443`
   - Additional settings -> TLS -> **No TLS Verify: on** (DCV's certificate is
     self-signed)
3. **Access (dashboard):** Zero Trust -> Access -> Applications -> Add ->
   Self-hosted:
   - Domain `desk.thesmitshah.com`, session duration 24 h
   - Policy: Action **Allow**, Include -> Emails -> Smit's email only
   - Login method: One-time PIN (or Google)
4. **Check (server):** `sudo ops/linux/desk_tunnel.sh desk.thesmitshah.com`
   must print `OK: Cloudflare Access guards desk.thesmitshah.com`. If it prints
   a WARNING, the hostname is public: add step 3 before using it.

Do the Access application (3) before or together with the hostname (2), so the
desktop is never public, even for a minute.

## Undo

- Remove the `desk` public hostname in the tunnel: the desktop is off the
  internet at once; the FYERS paths keep working.
- `sudo systemctl disable --now cloudflared` stops the connector entirely
  (the FYERS browser login then needs the SSH path).
