#!/bin/sh
# Entrypoint for the dashboard nginx container.
#
# Renders the nginx template with the server-side LADDR_API_KEY. The template
# lives outside /etc/nginx/templates so the stock nginx envsubst hook cannot
# overwrite the nginx runtime variables ($host, $remote_addr, ...).

set -e

TEMPLATE=/etc/nginx/laddr/default.conf.template
TARGET=/etc/nginx/conf.d/default.conf

if [ -f "$TEMPLATE" ]; then
    : "${LADDR_API_KEY:=}"
    export LADDR_API_KEY
    # Only substitute our variable; leave nginx's $variables intact.
    envsubst '${LADDR_API_KEY}' < "$TEMPLATE" > "$TARGET"

    if [ -z "$LADDR_API_KEY" ]; then
        echo "[entrypoint] WARNING: LADDR_API_KEY is empty; API calls will be rejected if the API requires a key." >&2
    fi
fi

exec /docker-entrypoint.sh "$@"
