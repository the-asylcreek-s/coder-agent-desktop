#!/bin/bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
rm -f /var/lib/agent-desktop/setup-complete
user_path="/home/coder/.local/share/mise/shims:/home/coder/.nix-profile/bin:/home/coder/.local/bin:/home/linuxbrew/.linuxbrew/bin:/home/linuxbrew/.linuxbrew/sbin:/usr/local/bin:/usr/bin:/bin"
cd /home/coder
# write_files sets file owners, but creates parent directories as root.
chown -R coder:coder /home/coder/.config /home/coder/.t3
chmod 700 /home/coder/.config/agents /home/coder/.t3
# cloud-init runs this only on creation; stop/start never reinstalls applications.
systemctl start qemu-guest-agent
netplan apply
install -d /etc/nix
printf 'experimental-features = nix-command flakes\nsandbox = true\nmax-jobs = 2\ncores = 2\n' > /etc/nix/nix.conf
usermod -aG nix-users coder
systemctl disable nix-daemon.socket
systemctl enable nix-daemon.service
systemctl restart nix-daemon.service
loginctl enable-linger coder

curl -fsSL https://raw.githubusercontent.com/imputnet/helium-linux/main/pubkey.asc -o /tmp/helium-key.asc
gpg --batch --yes --dearmor -o /usr/share/keyrings/helium.gpg /tmp/helium-key.asc
printf 'deb [signed-by=/usr/share/keyrings/helium.gpg] https://pkg.helium.computer/deb stable main\n' > /etc/apt/sources.list.d/helium.list
apt-get update -o APT::Update::Error-Mode=any
apt-get install -y helium-bin
ln -sfn vnc.html /usr/share/novnc/index.html
/bin/bash /opt/agent-desktop/install-littlesnitch.sh

if [[ ! -x /home/linuxbrew/.linuxbrew/bin/brew ]]; then
  curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh -o /tmp/install-homebrew.sh
  runuser -u coder -- env HOME=/home/coder NONINTERACTIVE=1 /bin/bash /tmp/install-homebrew.sh
fi
runuser -u coder -- env HOME=/home/coder HOMEBREW_NO_ANALYTICS=1 \
  /home/linuxbrew/.linuxbrew/bin/brew bundle --file=/opt/agent-desktop/Brewfile

install -d -o coder -g coder /home/coder/.config/home-manager
# Preserve a user's checkout on retries after an interrupted first boot.
if [[ ! -f /home/coder/.config/home-manager/flake.nix ]]; then
  tar -xzf /opt/agent-desktop/home-manager.tar.gz -C /home/coder/.config/home-manager
  chown -R coder:coder /home/coder/.config/home-manager
fi
runuser -u coder -- env HOME=/home/coder PATH="$user_path" \
  nix build path:/home/coder/.config/home-manager#homeConfigurations.coder.activationPackage \
  --out-link /home/coder/home-manager-result
runuser -u coder -- env HOME=/home/coder /home/coder/home-manager-result/activate
/home/coder/.nix-profile/bin/non-nixos-gpu-setup
usermod -s /usr/bin/zsh coder
install -d -o coder -g coder /home/coder/.local/bin /home/coder/.local/state/coder
runuser -u coder -- env HOME=/home/coder PATH="$user_path" \
  /home/coder/.nix-profile/bin/mise install node
# Provider executables are user-owned; T3 itself is owned by its official installer.
runuser -u coder -- env HOME=/home/coder PATH="$user_path" \
  /home/coder/.nix-profile/bin/mise install npm:@openai/codex npm:@anthropic-ai/claude-code npm:agent-browser
for tool in codex claude agent-browser; do
  runuser -u coder -- env HOME=/home/coder PATH="$user_path" "$tool" --version
done
systemctl daemon-reload
systemctl set-default graphical.target
systemctl enable --now lightdm desktop-vnc desktop-web
systemctl enable --now coder-agent
install -d /var/lib/agent-desktop
touch /var/lib/agent-desktop/setup-complete
