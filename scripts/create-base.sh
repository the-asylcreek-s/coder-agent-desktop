#!/bin/bash
# Run on pve as root: bash create-base.sh 9010
set -euo pipefail
vmid=${1:?Supply an unused base VM ID from 9010 to 9099}
[[ $vmid =~ ^90[1-9][0-9]$ ]] || { echo 'Expected ID 9010–9099' >&2; exit 1; }
[[ $(hostname -s) == pve ]] || { echo 'Run on pve' >&2; exit 1; }
if qm config "$vmid" >/dev/null 2>&1; then
  echo "VM $vmid already exists; refusing to modify it" >&2
  exit 1
fi
work=$(mktemp -d /var/tmp/agent-desktop-image.XXXXXX)
trap 'rm -rf "$work"' EXIT
cd "$work"
url=https://cloud.debian.org/images/cloud/trixie/latest
image=debian-13-generic-amd64.qcow2
curl -fLO "$url/$image"
curl -fLO "$url/SHA512SUMS"
awk -v image="$image" '$2 == image || $2 == "*" image' SHA512SUMS > selected.sha512
[[ $(wc -l < selected.sha512) == 1 ]]
sha512sum -c selected.sha512
qm create "$vmid" --name agent-desktop-debian13-base \
  --memory 4096 --cores 4 --cpu host --net0 virtio,bridge=vmbr0 \
  --scsihw virtio-scsi-single --agent enabled=1 --vga std --onboot 0
qm set "$vmid" --scsi0 "local-lvm2:0,import-from=$work/$image,discard=on"
qm set "$vmid" --ide2 local-lvm2:cloudinit --boot order=scsi0 --ipconfig0 ip=dhcp
qm template "$vmid"
# Clone privilege follows the existing Coder provisioner convention.
pveum acl modify "/vms/$vmid" --users coder-provisioner@pve --roles CoderClone
printf 'Created clean base %s. No existing base image was changed.\n' "$vmid"
