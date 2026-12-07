#!/usr/bin/env bash
# ops/linux/desk_tunnel.sh -- the DCV desktop at https://altair.thesmitshah.com,
# with /fyers/* still going to the FYERS callback page, over one Cloudflare
# tunnel ("altair") that this server runs.
#
#   cloudflared tunnel login                 once, as ubuntu: click the link, pick thesmitshah.com
#   sudo ops/linux/desk_tunnel.sh            create/refresh the tunnel, config and service
#   sudo ops/linux/desk_tunnel.sh --dns      ...and point altair.thesmitshah.com at it
#                                            (only after the Access apps exist: ops/desk-tunnel.md)
#
# Ingress (/etc/cloudflared/config.yml):
#   ^/fyers(/.*)?$  -> http://127.0.0.1:80     altair-fyers-callback.service (FYERS redirect + webhook)
#   everything else -> https://localhost:8443  DCV (self-signed, so noTLSVerify)
#
# cloudflared only dials OUT to Cloudflare: no inbound port opens, SSH on
# 22/443 and DCV on 8443 stay as they are (the pem + ssh -L path still works).
# It carries the desktop picture and the FYERS page only: the feed, the
# recorder and the order router keep their direct path (AF_XDP / DPDK).
# cloudflared is pinned to the housekeeping cores (0,4 on the c7i), Nice=10,
# never the isolated trading cores 1-3 and 5-7. Safe to rerun in market hours.
#
# Secrets (~ubuntu/.cloudflared/cert.pem, /etc/cloudflared/<id>.json) stay on
# this server only.
# Stop it:  sudo systemctl disable --now cloudflared

set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run it with sudo" >&2; exit 2; }
here="$(cd "$(dirname "$0")" && pwd)"
HOST=altair.thesmitshah.com
NAME=altair
user="${SUDO_USER:-ubuntu}"; uhome="$(getent passwd "$user" | cut -d: -f6)"
cert="$uhome/.cloudflared/cert.pem"
hk="$("$here/housekeeping.sh")"          # e.g. 0,4

if ! command -v cloudflared >/dev/null; then
    mkdir -p --mode=0755 /usr/share/keyrings
    curl -fsSL https://pkg.cloudflare.com/cloudflare-main.gpg -o /usr/share/keyrings/cloudflare-main.gpg
    echo 'deb [signed-by=/usr/share/keyrings/cloudflare-main.gpg] https://pkg.cloudflare.com/cloudflared any main' \
        > /etc/apt/sources.list.d/cloudflared.list
    nice -n 19 apt-get update -qq
    nice -n 19 apt-get install -y -qq cloudflared
fi
[ -s "$cert" ] || { echo "no $cert: run 'cloudflared tunnel login' as $user first" >&2; exit 2; }
export TUNNEL_ORIGIN_CERT="$cert"

mkdir -p /etc/cloudflared
id="$(cloudflared tunnel list -n "$NAME" -o json 2>/dev/null | python3 -c 'import json,sys; t=json.load(sys.stdin); print(t[0]["id"] if t else "")')"
if [ -z "$id" ]; then
    cloudflared tunnel create --credentials-file /etc/cloudflared/altair.json "$NAME" >/dev/null
    id="$(cloudflared tunnel list -n "$NAME" -o json | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["id"])')"
fi
creds=/etc/cloudflared/altair.json
[ -s "$creds" ] || { echo "tunnel $NAME ($id) exists but $creds is missing: delete it (cloudflared tunnel delete $NAME) and rerun" >&2; exit 3; }
chmod 600 "$creds"

cat > /etc/cloudflared/config.yml <<EOF
# ops/linux/desk_tunnel.sh -- tunnel $NAME ($id)
tunnel: $id
credentials-file: $creds
ingress:
  - hostname: $HOST
    path: ^/fyers(/.*)?\$
    service: http://127.0.0.1:80
  - hostname: $HOST
    service: https://localhost:8443
    originRequest:
      noTLSVerify: true
  - service: http_status:404
EOF
cloudflared tunnel --config /etc/cloudflared/config.yml ingress validate >/dev/null

[ -f /etc/systemd/system/cloudflared.service ] || cloudflared --config /etc/cloudflared/config.yml service install >/dev/null 2>&1 || true
dropin=/etc/systemd/system/cloudflared.service.d
mkdir -p "$dropin"
cat > "$dropin/10-altair-cores.conf" <<EOF
# ops/linux/desk_tunnel.sh: keep the tunnel off the isolated trading cores.
[Service]
CPUAffinity=${hk//,/ }
AllowedCPUs=$hk
Nice=10
EOF
systemctl daemon-reload
systemctl enable cloudflared >/dev/null 2>&1 || true
systemctl restart cloudflared
sleep 4
pid="$(systemctl show -p MainPID --value cloudflared)"
[ "${pid:-0}" != 0 ] || { echo "cloudflared is not running: journalctl -u cloudflared -n 30" >&2; exit 4; }
echo "cloudflared: tunnel $NAME ($id), pid $pid, cores $(taskset -cp "$pid" | awk -F': ' '{print $2}') (want $hk)"
echo "DCV on https://localhost:8443 -> HTTP $(curl -sk -o /dev/null -w '%{http_code}' https://localhost:8443/ || true)"

if [ "${1:-}" = --dns ]; then
    cloudflared tunnel route dns --overwrite-dns "$NAME" "$HOST"
    sleep 5
fi
root="$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' "https://$HOST/" || true)"
fy="$(curl -s -o /dev/null -w '%{http_code}' "https://$HOST/fyers/callback" || true)"
echo "https://$HOST/ -> $root"
echo "https://$HOST/fyers/callback -> $fy (anything but a redirect to cloudflareaccess = open)"
case "$root" in
    30?\ *cloudflareaccess.com*) echo "OK: Cloudflare Access guards the desktop." ;;
    200*) echo "WARNING: the desktop answers WITHOUT an Access login." >&2; exit 5 ;;
esac
