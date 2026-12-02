# XFCE desktops with TigerVNC

Run one systemd service per desktop user. XFCE runs directly on TigerVNC's X11
server; computer-use captures and controls that same desktop without a portal.
The session survives VNC disconnections and starts at boot.

This follows the per-user TigerVNC/XFCE arrangement on the reference host. Its
localhost-only, unauthenticated listener is appropriate behind an SSH tunnel.
For an existing remotely accessible WayVNC deployment, these files instead
preserve the listening address, port, full username/password, and TLS certificate.
Only X509Plain is advertised. The password is stored as a SHA-512 crypt hash in
a user-owned mode-0600 file, checked through a dedicated PAM service. It does
not change the user's Unix password or truncate the VNC password to eight bytes.
See [TigerVNC authentication options](https://tigervnc.org/doc/Xvnc.html).

## Prepare a migration (Debian 13)

Install the desktop and server:

```sh
sudo apt-get install --no-install-recommends \
  xfce4 xfce4-terminal tigervnc-standalone-server tigervnc-tools \
  xclip xauth dbus-x11 libpam-pwdfile openssl xdg-desktop-portal-gtk
```

Choose unused X display numbers independently of the public VNC ports. For
example, with existing authenticated `~/.config/wayvnc/config` files:

```sh
sudo python3 deploy/migrate-wayvnc.py mimi --display 10
sudo python3 deploy/migrate-wayvnc.py yanxiang --display 11
```

The script prepares files and enables user lingering. It does not stop existing
desktops or start new ones. Replaced files are saved under root-only
`/var/backups/xfce-vnc/<user>-<timestamp>/`. Back up the old systemd units,
WayVNC configuration, desktop autostarts, and MCP configuration before cutover.
Never commit credentials, private keys, or backups.

The generated service drop-in waits for the user's systemd manager and D-Bus
socket at boot. `/etc/xfce-vnc/<user>.env` holds the display, port, and geometry.
The startup script updates graphical activation variables on that user's bus
and retains Fcitx input-method support when installed.

## Switch desktops

Switching closes the old graphical session and its applications. Save work
first. Disable old COSMIC portal-environment helpers/autostarts so they cannot
restore stale Wayland variables. Then, using the actual old unit names:

```sh
sudo systemctl disable --now cosmic-vnc.service cosmic-vnc-yanxiang.service
sudo systemctl enable --now xfce-vnc@mimi.service xfce-vnc@yanxiang.service
sudo systemctl status xfce-vnc@mimi.service xfce-vnc@yanxiang.service
```

Set the MCP host's environment explicitly, especially if the host was started
before migration. For Codex on the first example desktop:

```toml
[mcp_servers.computer-use]
command = "computer-use"

[mcp_servers.computer-use.env]
DISPLAY = ":10"
XAUTHORITY = "/home/mimi/.Xauthority"
XDG_SESSION_TYPE = "x11"
WAYLAND_DISPLAY = ""
```

Use `:11` and the correct home for the second user. Reconnect/restart existing
MCP processes to load the binary and environment. SSH-launched applications
also need the correct `DISPLAY` and `XAUTHORITY`.

Build/install a current binary with `cargo build --release --locked`. Both
backends remain supported in the code; removing COSMIC from a host does not
require removing the Wayland backend or its build dependencies.

## Verify before removing COSMIC

```sh
sudo python3 deploy/check-vnc.py /home/mimi/.config/wayvnc/config
sudo python3 deploy/check-vnc.py /home/yanxiang/.config/wayvnc/config
```

This verifies the advertised security types, pins the original TLS certificate,
rejects an incorrect password, logs in with the original credentials, and
receives a complete framebuffer. It never prints passwords. Use `--host HOST`
to test a reachable remote address. The checker uses only Python's standard
library and does not send keyboard or pointer input.

Also call MCP `control`, `monitors`, `screenshot`, and `windows`; test input in
a disposable window, then release control. Verify both service instances are
enabled and repeat the checks after a service restart. A localhost test does
not establish reachability through an external firewall.

Once the new desktops pass, remove the installed COSMIC packages and the unused
outer compositor/VNC stack. Review apt's removal list before proceeding:

```sh
sudo apt-get purge cosmic-session cosmic-files cosmic-icons cosmic-wallpapers \
  sway swaybg wayvnc
sudo update-alternatives --set x-session-manager /usr/bin/startxfce4
```

Remove the disabled old units and obsolete portal helpers, then run
`sudo systemctl daemon-reload`. Preserve personal desktop configuration in the
backup; do not indiscriminately delete users' application data. Other users
without a VNC desktop can use the system-wide XFCE default without provisioning
an additional network listener.

For rollback before package removal, stop the new service and re-enable the
old service. After package removal, reinstall the old packages and restore
configuration from backup before restarting the old desktop.

## Operations

```sh
sudo systemctl restart xfce-vnc@mimi
sudo journalctl -u xfce-vnc@mimi -b
```

TigerVNC writes desktop logs under `~/.config/tigervnc/`. A compatible VNC viewer
should use the same host, explicit TCP port, username, password, and certificate
trust as before. With TigerVNC Viewer, use `host::5900` for an explicit port.
The X display number (`:10`) is independent of the public port (`5900`).
