#!/usr/bin/env bash
# Serve the tracker on one more domain: an nginx site pointing at the app, then a certificate.
# Run it on the droplet, after the domain's DNS record points at the droplet:
#
#   sudo bash ~/hotsauce/add-domain.sh hotsauce.maite.dev
#
# Steps: check DNS -> write /etc/nginx/sites-available/<name> (unless it exists) -> link it ->
# nginx -t (removes the link again and stops if the test fails) -> reload nginx (not restart, so
# other sites stay up) -> certbot with the http -> https redirect -> check the site asks for a login.
# The app, its data and its login are shared by every domain; nothing else is touched.
set -euo pipefail

domain="${1:-}"
port="${2:-8200}"
ip="159.223.27.87"

[ -n "$domain" ] || { echo "usage: sudo bash $0 <domain> [port]" >&2; exit 2; }
[[ "$domain" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] || { echo "not a domain name: $domain" >&2; exit 2; }
[[ "$port" =~ ^[0-9]+$ ]] || { echo "not a port: $port" >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "run it with sudo" >&2; exit 1; }

name="${domain//./-}"
avail="/etc/nginx/sites-available/$name"
enabled="/etc/nginx/sites-enabled/$name"

echo "== 1/5 DNS"
resolved="$(getent ahostsv4 "$domain" | awk 'NR==1{print $1}')"
if [ "$resolved" != "$ip" ]; then
  echo "$domain resolves to '${resolved:-nothing}', not $ip. Add the A record (DNS only) and try again." >&2
  exit 1
fi
echo "$domain -> $ip"

echo "== 2/5 nginx site $avail"
if [ -e "$avail" ]; then
  echo "already exists, leaving it as it is"
else
  sed -e "s/__DOMAIN__/$domain/" -e "s/__PORT__/$port/" > "$avail" <<'EOF'
server {
    server_name __DOMAIN__;
    location / {
        proxy_pass http://127.0.0.1:__PORT__;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    listen 80;
}
EOF
  echo "written"
fi

echo "== 3/5 enable and test"
ln -sfn "$avail" "$enabled"
if ! nginx -t; then
  rm -f "$enabled"
  echo "nginx config test failed: removed $enabled again, nothing was reloaded" >&2
  exit 1
fi
systemctl reload nginx

echo "== 4/5 certificate"
certbot --nginx -d "$domain" --redirect

echo "== 5/5 check"
code="$(curl -s -o /dev/null -m 15 -w '%{http_code}' "https://$domain/" || true)"
if [ "$code" = 401 ]; then
  echo "https://$domain is up and asks for a login"
else
  echo "https://$domain answered $code (expected 401)" >&2
  exit 1
fi
