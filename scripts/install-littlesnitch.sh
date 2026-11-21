#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

package=/tmp/littlesnitch_1.1.1_amd64.deb
curl --retry 3 -fsSL https://www.obdev.at/downloads/littlesnitch-linux/littlesnitch_1.1.1_amd64.deb -o "$package"
echo "017664d0bd427253083da87e64b96002017049d07e56f8533559fb41290c421b  $package" | sha256sum --check
apt-get install -y "$package"
rm -f "$package"

# Preserve the vendor hardening, but run before sysinit to avoid cloud-init's
# network ordering cycle. After= dependencies cannot be removed in a drop-in.
sed 's/^After=sysinit.target$/DefaultDependencies=no\nAfter=local-fs.target\nBefore=shutdown.target\nConflicts=shutdown.target/' \
  /usr/lib/systemd/system/littlesnitch.service > /etc/systemd/system/littlesnitch.service
systemctl daemon-reload

# Let Little Snitch observe application DNS queries through resolved's local stub.
# Keep the upstream resolver and the rest of NSS lookup ordering unchanged.
sed -i -E '/^hosts:/ s/[[:space:]]+resolve([[:space:]]+\[[^]]+\])?//g' /etc/nsswitch.conf
systemctl enable --now littlesnitch
