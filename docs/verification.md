# Verification

Evidence collected November 17 to 21, 2026. These are test results, not a live
status page.

## Tested

- Pilot `agent-desktop-test`, VM 13001 on pve: 8 GiB RAM, 100 GiB disk with a
  grown root filesystem, DNS `10.0.10.1`, no search domain, Africa/Lagos timezone
  and Proxmox autostart disabled. Coder power controls preserved the disk.
- Xfce displayed Ghostty and Helium; agent-browser controlled headed Helium.
  A dedicated browser-profile storage marker survived reboot and stop/start.
- Desktop's authenticated public route returned the noVNC page and JavaScript.
  Its loopback backend completed a WebSocket upgrade and VNC handshake. VNC waits
  for the coder Xfce session before attaching.
- T3 used the official launcher. Home Manager reactivation preserved its unit;
  reboot and Coder updates preserved identity and installed version. Credential
  presence and display variables were checked without printing values. Codex and
  Claude each completed an inference request.
- Live Terraform environment addition and removal preserved the VM boot ID and
  Xfce session while restarting T3 with the correct values. The T3 unit and
  pairing capture stayed unchanged, including after another Home Manager activation.
- Zed's Coder URL targets `/home/coder/Documents`. No in-VM Zed installation
  remains. The earlier `~/projects` directory was preserved.
- A fresh disposable clone, VM 13002, completed first-boot provisioning and became
  healthy. [Little Snitch attribution and reboot persistence passed](littlesnitch.md).
  The disposable workspace and VM were deleted. Little Snitch was not installed
  on the existing pilot.
- A second fresh clone passed headed Helium and Ghostty checks, the authenticated
  Desktop route, and browser/T3/monitoring persistence across Coder stop/start.
  Testing exposed a Little Snitch/cloud-init boot cycle; correcting the vendor
  service ordering restored clean cloud-init completion on reboot and stop/start.
- Terraform validation, formatting, shell syntax and 16 Python tests passed.
  A synthetic multiline/Unicode environment also passed systemd's actual parser.

## Remaining checks

Manual login/MFA takeover, USB security-key access, book-side T3 pairing,
desktop-initiated T3 updates, long-duration workloads and backup restoration.
The pve backup schedule covers all guests, but restore behavior is untested.

For a new deployment, verify Desktop interaction, intended agent control,
workspace shutdown deadlines and backup coverage before relying on it.
