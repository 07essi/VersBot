#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR"

echo "=================================================="
echo " Starting Cloudflare HTTPS Tunnel for Discord Activity..."
echo " Exposing local port 3000 to the public web..."
echo "=================================================="

/home/sanchit/.local/bin/cloudflared tunnel --url http://localhost:3000
