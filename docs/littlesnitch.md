# Little Snitch verification

Tested November 21, 2026 on fresh disposable workspace `agent-desktop-snitch-test`,
VM 13002 from base 9010, with 4 GiB RAM, 2 cores and a 50 GiB disk.

## Results

- Official Debian amd64 package 1.1.1 passed its pinned SHA-256 check. The service
  attached eBPF programs on Linux 6.12 and listened only on `127.0.0.1:3031`.
- A later fresh-VM test caught a vendor-unit ordering cycle with Debian cloud-init.
  The installer preserves the vendor hardening but starts after local filesystems,
  before networking, without sysinit/basic ordering. Reboot and Coder stop/start
  then completed cloud-init cleanly with monitoring and history intact.
- Allow-by-default remained enabled. The only rule was the factory localhost
  allow rule; there were zero deny rules and zero blocklists.
- DNS remained `10.0.10.1` with no search domain. NSS used the observable
  systemd-resolved DNS stub instead of the `resolve` module.

| Probe | DNS answer | HTTPS result |
| --- | --- | --- |
| example.com | `0.0.0.0`, `::` | Connection failed |
| example.org | Public addresses | HTTP/2 200 |

Little Snitch saved `/usr/bin/curl`, parent `/usr/sbin/qemu-ga`, UID 1000,
`example.org`, TCP port 443 after the probe exited. The parent was the test
harness. The record and traffic history survived a service restart and a VM
reboot. The dashboard then exposed `qemu-ga via curl` and `example.org` without
another request to the destination. The disposable workspace and VM were deleted.

## Limits

- The sinkholed example.com attempt appeared as DNS/loopback traffic without its
  domain label. Keep DNS logs for blocked-domain investigations.
- Connection history is aggregated. It is not a full command, PID, browser-tab
  or agent-action audit; parent attribution uses heuristics.
- The initial dashboard filter was one hour. Widen it to inspect older traffic.
  The display filter is separate from disk retention.
- Data lives in `/var/lib/littlesnitch/connections.sqlite`; rules and UI settings
  live in `rules.sqlite`. Deleting the workspace deletes both.
- Long-term retention, pruning and backup restoration remain untested.

References: [downloads and checksums](https://www.obdev.at/products/littlesnitch-linux/download.html),
[configuration](https://help.obdev.at/littlesnitch-linux/advanced-configuration),
[DNS visibility and attribution](https://help.obdev.at/littlesnitch-linux/advanced-topics).
