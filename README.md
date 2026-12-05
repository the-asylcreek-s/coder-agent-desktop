---
display_name: Agent Desktop
description: Persistent Debian desktop with Ghostty, Helium and T3 on Proxmox
icon: /icon/desktop.svg
---

# Agent desktop

Coder template for a persistent Debian 13 Xfce desktop on pve, with Ghostty,
Helium, T3 and Little Snitch network history.

## Defaults

- 4 cores, 8 GiB RAM, 100 GiB disk on local-lvm2. RAM has an 8 GiB minimum
  and no template maximum. Disk supports 50 to 100 GiB and can only grow.
- Choose an unused Proxmox VM ID from 13000 to 13999. Clean base VM is 9010.
- DHCP on vmbr0, DNS server `10.0.10.1`, no search domain, timezone Africa/Lagos.
- Direct LAN access. This template does not use the isolated template's firewall,
  proxy or WireGuard policy.
- No automatic stop, dormancy or deletion. Existing workspace TTL overrides can
  still apply; check the workspace has no shutdown deadline.
- Proxmox start-at-boot is off. Coder controls power; a host reboot does not
  automatically restart the VM.
- Stop preserves the disk and browser sessions. Deleting a workspace removes its
  VM, disk, network history and cloud-init snippet.

## Access

- **Desktop** opens the same X11 session used by agents. The viewer is owner-only;
  VNC and its web backend listen on loopback. Automatic screen locking and display
  blanking are disabled.
- **Zed** opens local Zed over SSH at `/home/coder/Documents`. The client needs
  `coder config-ssh` or Coder Desktop. Zed is not installed inside the VM.
- **Little Snitch** is available at `http://127.0.0.1:3031/` in the VM's browser.
  It starts automatically, allows traffic by default and has no added blocking
  rules or blocklists. DNS handles domain blocking.

For browser automation, run `agent-browser open URL`, then `agent-browser snapshot -i`.
It uses visible Helium with a persistent profile at
`~/.local/share/agent-browser/profile`. Complete login/MFA through Desktop.
Use separate profiles for concurrent browser sessions.

Little Snitch stores history under `/var/lib/littlesnitch/`. Select a wider time
filter or "Show all" when investigating older traffic. Sinkholed domains may
appear as unnamed loopback attempts; DNS logs are needed to identify those names.
See [monitoring verification and limits](docs/littlesnitch.md).

## Configuration and updates

- apt manages the desktop, Helium and Little Snitch. Little Snitch is pinned to
  1.1.1 with a verified package checksum. Its installer derives a local service
  unit from the vendor unit to avoid a Debian cloud-init boot ordering cycle.
- Homebrew manages the CLI tools in `config/Brewfile`.
- Nix/Home Manager supplies Ghostty, mise and dotfiles. The Linux profile lives
  on branch `agent-desktop` at `~/.config/home-manager-agent-desktop`, based on book.
- mise manages Codex, Claude Code and agent-browser.
- T3's official launcher owns `~/.local/bin/t3` and its user service. Do not add a
  competing Home Manager unit or mise installation. `t3_version` pins only the
  initial bootstrap; later starts preserve the installed version and pairing.

Cloud-init installs software on creation. Template updates do not reinstall
software or reapply Home Manager to existing desktops. After a profile change,
re-export it for new workspaces and apply it separately to existing ones.
Profile export includes tracked files and the explicit Linux alias file;
unrelated untracked files are excluded.

T3 loads credentials and display variables from mode-0600 `~/.t3/service.env`.
Shells load `~/.config/agents/secrets.env`. Coder builds refresh these files and
restart T3 when its running environment differs. The provisioner needs
`~/.cliproxy-api-key` and `~/.kaneo-api-key`; `service_environment` can add or
replace values. Secrets exist in Terraform state and private cloud-init snippets.
Never print them or include them in the exported profile or base image.

## Publish

Run from this directory. Requires the configured Coder provisioner, Proxmox
credentials, snippet SFTP account, trusted host keys, app domain and LAN DHCP.

```sh
python3 scripts/export-home-manager.py ~/.config/home-manager-agent-desktop
terraform init -backend=false
python3 scripts/publish.py 9010
```

The publisher uploads only runtime sources, makes the template private and
configures indefinite lifetime. Wait for both publication and metadata updates
before creating workspaces.

Only when a new base is needed, choose an unused ID from 9010 to 9099 and run
`ssh hl01 bash -s -- ID < scripts/create-base.sh`. Never use the authenticated
VM 127 or isolated bases 9005/9006. Base creation refuses an existing ID and leaves
partial new VMs for inspection on failure.

## Troubleshooting

First boot downloads packages and builds Home Manager; Coder allows up to 90
minutes after the guest agent becomes available. Inspect
`/var/log/cloud-init-output.log` for setup failures. After correcting the cause,
rerun `/opt/agent-desktop/setup.sh` as root. It preserves an existing profile.
Successful setup writes `/var/lib/agent-desktop/setup-complete`, allowing Coder
to retry even if cloud-init still records the original failure.

For service failures, check `systemctl status desktop-vnc desktop-web coder-agent
littlesnitch` and `systemctl --user status t3code` as coder. Check T3 ownership
before changing its unit; a terminal-only environment import will not persist.

[Verification and remaining checks](docs/verification.md)
