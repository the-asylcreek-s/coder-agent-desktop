terraform {
  required_providers {
    coder   = { source = "coder/coder", version = "2.18.0" }
    proxmox = { source = "bpg/proxmox", version = "0.114.0" }
  }
}
provider "coder" {}
provider "proxmox" {}
data "coder_workspace" "me" {}

data "coder_parameter" "vm_id" {
  name         = "vm_id"
  default      = "13001"
  display_name = "Unused Proxmox VM ID"
  description  = "Choose an unused ID from 13000–13999. Proxmox refuses existing IDs."
  type         = "number"
  mutable      = false
  validation {
    min = 13000
    max = 13999
  }
}
data "coder_parameter" "memory" {
  name         = "memory"
  display_name = "Memory (MiB)"
  type         = "number"
  default      = "8192"
  mutable      = true
  validation {
    min = 4096
    max = 8192
  }
}
data "coder_parameter" "cores" {
  name    = "cores"
  type    = "number"
  default = "4"
  mutable = true
  validation {
    min = 2
    max = 8
  }
}
data "coder_parameter" "disk_size" {
  name         = "disk_size"
  display_name = "Disk size (GiB)"
  type         = "number"
  default      = "100"
  mutable      = true
  validation {
    min       = 50
    max       = 100
    monotonic = "increasing"
  }
}
variable "t3_version" {
  description = "Initial T3 nightly only. Installed versions and remote updates are preserved."
  type        = string
  default     = "0.1.10-nightly.20261116.4787"
  validation {
    condition     = can(regex("^[0-9][0-9A-Za-z.-]+$", var.t3_version))
    error_message = "Expected a T3 release version without the leading v."
  }
}
variable "base_vm_id" {
  description = "Clean Debian 13 cloud image template on pve. Never use the isolated Coder base."
  type        = number
}
variable "service_environment" {
  description = "Provider environment delivered through the provisioner's secret channel. Stored in Terraform state and the private cloud-init snippet."
  type        = map(string)
  sensitive   = true
  default     = {}
  validation {
    condition     = alltrue([for key in keys(var.service_environment) : can(regex("^[A-Za-z_][A-Za-z0-9_]*$", key))])
    error_message = "Service environment keys must be valid environment variable names."
  }
}
locals {
  node = "pve"
  provider_env = merge({
    CLIPROXY_API_KEY     = sensitive(trimspace(file(pathexpand("~/.cliproxy-api-key"))))
    ANTHROPIC_AUTH_TOKEN = sensitive(trimspace(file(pathexpand("~/.cliproxy-api-key"))))
    KANEO_API_KEY        = sensitive(trimspace(file(pathexpand("~/.kaneo-api-key"))))
  }, var.service_environment)
  vm_id        = tonumber(data.coder_parameter.vm_id.value)
  workspace_id = data.coder_workspace.me.id
  tool_path    = "/home/coder/.local/share/mise/shims:/home/coder/.nix-profile/bin:/home/coder/.local/bin:/home/linuxbrew/.linuxbrew/bin:/home/linuxbrew/.linuxbrew/sbin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
  browser_env = {
    AGENT_BROWSER_EXECUTABLE_PATH = "/usr/bin/helium"
    AGENT_BROWSER_HEADED          = "true"
    AGENT_BROWSER_PROFILE         = "/home/coder/.local/share/agent-browser/profile"
  }
  service_env = merge(local.provider_env, local.browser_env, {
    T3CODE_LAN = "true", T3CODE_PORT = "3773"
    DISPLAY    = ":0", XAUTHORITY = "/home/coder/.Xauthority"
  })
}
resource "coder_agent" "main" {
  arch           = "amd64"
  os             = "linux"
  env            = merge(local.provider_env, local.browser_env, { PATH = local.tool_path, SHELL = "/usr/bin/zsh", DISPLAY = ":0", XAUTHORITY = "/home/coder/.Xauthority" })
  startup_script = "#!/bin/bash\nset -euo pipefail\nmkdir -p ~/Documents\n"
  display_apps {
    vscode          = false
    vscode_insiders = false
    web_terminal    = true
    ssh_helper      = true
  }
}
module "zed" {
  count    = data.coder_workspace.me.start_count
  source   = "registry.coder.com/coder/zed/coder"
  version  = "1.1.5"
  agent_id = coder_agent.main.id
  folder   = "/home/coder/Documents"
}
resource "coder_script" "t3" {
  agent_id           = coder_agent.main.id
  display_name       = "T3"
  icon               = "/icon/terminal.svg"
  run_on_start       = true
  start_blocks_login = false
  timeout            = 900
  script             = <<-SH
    #!/bin/bash
    set -euo pipefail
    export XDG_RUNTIME_DIR="/run/user/$(id -u)"
    export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
    export T3CODE_BOOTSTRAP_VERSION='${var.t3_version}'
    python3 /opt/agent-desktop/t3-first-start.py
  SH
}
resource "terraform_data" "snippet" {
  input = {
    workspace = local.workspace_id
    node      = local.node
    cloud_config = "#cloud-config\n${yamlencode({
      hostname         = data.coder_workspace.me.name
      manage_etc_hosts = true
      timezone         = "Africa/Lagos"
      users            = [{ name = "coder", groups = ["sudo"], shell = "/bin/bash", lock_passwd = true, sudo = "ALL=(ALL) NOPASSWD:ALL" }]
      ssh_pwauth       = false
      package_update   = true
      packages         = ["qemu-guest-agent", "ca-certificates", "curl", "gnupg", "git", "python3", "sudo", "zsh", "build-essential", "procps", "file", "nix-bin", "xfce4", "lightdm", "xserver-xorg", "x11vnc", "novnc", "websockify", "dbus-x11", "libgl1-mesa-dri", "libegl1", "mesa-utils"]
      write_files = concat([
        { path = "/etc/netplan/90-agent-desktop-dns.yaml", permissions = "0600", content = "network:\n  version: 2\n  ethernets:\n    eth0:\n      dhcp4-overrides:\n        use-dns: false\n        use-domains: false\n      nameservers:\n        addresses: [10.0.10.1]\n        search: []\n" },
        {
          path        = "/home/coder/.config/agents/secrets.env"
          owner       = "coder:coder"
          defer       = true
          permissions = "0600"
          content     = join("", [for key, value in local.provider_env : "export ${key}='${replace(value, "'", "'\"'\"'")}'\n"])
        },
        { path = "/opt/agent-desktop/setup.sh", permissions = "0755", content = file("${path.module}/scripts/setup.sh") },
        { path = "/opt/agent-desktop/install-littlesnitch.sh", permissions = "0755", content = file("${path.module}/scripts/install-littlesnitch.sh") },
        { path = "/opt/agent-desktop/Brewfile", content = file("${path.module}/config/Brewfile") },
        { path = "/opt/agent-desktop/home-manager.tar.gz", encoding = "b64", content = filebase64("${path.module}/home-manager.tar.gz") },
        { path = "/opt/agent-desktop/t3-first-start.py", content = file("${path.module}/scripts/t3-first-start.py") },
        { path = "/opt/agent-desktop/agent.sh", permissions = "0755", content = replace(coder_agent.main.init_script, "trap waitonexit EXIT", "trap waitonexit EXIT\ntrap 'trap - EXIT; exit 0' TERM INT") },
        { path = "/etc/coder-agent.env", permissions = "0600", content = "CODER_AGENT_TOKEN=${coder_agent.main.token}\n" },
        { path = "/home/coder/.t3/service.env", owner = "coder:coder", defer = true, permissions = "0600", content = join("", [for key, value in local.service_env : "${key}=\"${replace(replace(value, "\\", "\\\\"), "\"", "\\\"")}\"\n"]) },
        { path = "/home/coder/.config/systemd/user/t3code.service.d/10-desktop-environment.conf", owner = "coder:coder", defer = true, content = "[Service]\nEnvironmentFile=%h/.t3/service.env\nEnvironment=\"PATH=${local.tool_path}\"\nStandardOutput=journal\nStandardError=journal\n" },
        { path = "/etc/lightdm/lightdm.conf.d/50-agent-desktop.conf", content = "[Seat:*]\nautologin-user=coder\nautologin-user-timeout=0\nuser-session=xfce\n" },
        { path = "/etc/systemd/system/coder-agent.service", content = <<-UNIT
          [Unit]
          Description=Coder workspace agent
          After=network-online.target
          Wants=network-online.target
          [Service]
          User=coder
          WorkingDirectory=/home/coder
          EnvironmentFile=/etc/coder-agent.env
          Environment="PATH=${local.tool_path}"
          ExecStart=/bin/bash /opt/agent-desktop/agent.sh
          Restart=always
          RestartSec=5
          [Install]
          WantedBy=multi-user.target
        UNIT
        },
        { path = "/etc/systemd/system/desktop-vnc.service", content = <<-UNIT
          [Unit]
          Description=Share the agent's desktop on loopback
          After=lightdm.service
          Requires=lightdm.service
          [Service]
          User=coder
          ExecStartPre=/bin/sh -c 'until /usr/bin/pgrep -u coder -x xfce4-session >/dev/null; do /usr/bin/sleep 1; done'
          ExecStart=/usr/bin/x11vnc -display :0 -auth /home/coder/.Xauthority -localhost -forever -shared -nopw -rfbport 5900
          Restart=always
          RestartSec=5
          [Install]
          WantedBy=graphical.target
        UNIT
        },
        { path = "/etc/systemd/system/desktop-web.service", content = <<-UNIT
          [Unit]
          Description=Private desktop web client
          After=desktop-vnc.service
          Requires=desktop-vnc.service
          [Service]
          User=coder
          ExecStart=/usr/bin/websockify --web=/usr/share/novnc/ 127.0.0.1:6080 127.0.0.1:5900
          Restart=always
          RestartSec=5
          [Install]
          WantedBy=graphical.target
        UNIT
        }
      ])
      runcmd = [["/opt/agent-desktop/setup.sh"]]
    })}"
  }
  triggers_replace = [local.workspace_id]
  provisioner "local-exec" {
    command     = "python3 scripts/snippet.py up"
    environment = { WORKSPACE_ID = self.input.workspace, WORKSPACE_NODE = self.input.node, CLOUD_CONFIG = self.input.cloud_config }
  }
  provisioner "local-exec" {
    when        = destroy
    command     = "python3 scripts/snippet.py down"
    environment = { WORKSPACE_ID = self.input.workspace, WORKSPACE_NODE = self.input.node }
  }
}
resource "proxmox_virtual_environment_vm" "desktop" {
  depends_on = [terraform_data.snippet]
  name       = "agent-${local.vm_id}-${data.coder_workspace.me.name}"
  node_name  = local.node
  vm_id      = local.vm_id
  pool_id    = "coder-workspaces"
  started    = false
  on_boot    = false
  tags       = ["coder", "agent-desktop"]
  clone {
    vm_id        = var.base_vm_id
    full         = true
    datastore_id = "local-lvm2"
  }
  cpu {
    cores = tonumber(data.coder_parameter.cores.value)
    type  = "host"
  }
  memory { dedicated = tonumber(data.coder_parameter.memory.value) }
  disk {
    datastore_id = "local-lvm2"
    interface    = "scsi0"
    size         = tonumber(data.coder_parameter.disk_size.value)
  }
  agent {
    enabled = true
    timeout = "2m"
  }
  vga { type = "std" }
  network_device {
    bridge   = "vmbr0"
    model    = "virtio"
    firewall = false
  }
  initialization {
    datastore_id      = "local-lvm2"
    user_data_file_id = "coder-snippets:snippets/${local.workspace_id}.yaml"
    dns {
      servers = ["10.0.10.1"]
      domain  = ""
    }
    ip_config {
      ipv4 {
        address = "dhcp"
      }
    }
  }
  lifecycle { ignore_changes = [started, clone] }
}
resource "terraform_data" "power" {
  depends_on       = [proxmox_virtual_environment_vm.desktop]
  input            = { vm_id = local.vm_id, node = local.node }
  triggers_replace = [data.coder_workspace.me.start_count, coder_agent.main.token, local.service_env, filesha256("${path.module}/scripts/power.py")]
  provisioner "local-exec" {
    command = "python3 scripts/power.py ${self.input.vm_id} ${data.coder_workspace.me.start_count == 1 ? "start" : "stop"}"
    environment = {
      WORKSPACE_AGENT_TOKEN  = coder_agent.main.token
      WORKSPACE_AGENT_SCRIPT = coder_agent.main.init_script
      WORKSPACE_SERVICE_ENV  = jsonencode(local.service_env)
    }
  }
}
resource "coder_app" "desktop" {
  agent_id     = coder_agent.main.id
  slug         = "desktop"
  display_name = "Desktop"
  icon         = "/icon/desktop.svg"
  url          = "http://127.0.0.1:6080/?autoconnect=true&resize=remote"
  subdomain    = true
  share        = "owner"
  healthcheck {
    url       = "http://127.0.0.1:6080/vnc.html"
    interval  = 10
    threshold = 6
  }
}
