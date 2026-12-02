# XFCE desktops with TigerVNC

Run one systemd service per desktop user. XFCE runs directly on TigerVNC's X11
server; computer-use captures and controls that same desktop without a portal.
The session survives VNC disconnections and starts at boot.

This follows the reference host: passwordless VNC bound only to IPv4/IPv6
loopback (`-localhost yes -SecurityTypes None`). Use an SSH tunnel for remote
access. Existing VNC port numbers are retained; old passwords and certificates
are not used. Local processes can connect without a VNC password.

## Prepare a migration (Debian 13)

Install the desktop and server:

```sh
sudo apt-get install --no-install-recommends \
  xfce4 xfce4-terminal tigervnc-standalone-server tigervnc-tools \
  xclip xauth dbus-x11 xdg-desktop-portal-gtk
```

Choose unused X display numbers independently of the VNC ports. For
example, with existing `~/.config/wayvnc/config` files:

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
python3 deploy/check-vnc.py 5900
python3 deploy/check-vnc.py 5901
```

This verifies that only passwordless authentication is advertised and receives
a complete framebuffer. Repeat with `--host ::1` for IPv6 loopback. The checker
uses only Python's standard library and sends no keyboard or pointer input.
Run `sudo ss -ltnp` and confirm the VNC ports listen only on `127.0.0.1` and
`[::1]`, never `0.0.0.0`, `[::]`, or an external address.

Also call MCP `control`, `monitors`, `screenshot`, and `windows`; test input in
a disposable window, then release control. Verify both service instances are
enabled and repeat the checks after a service restart.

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

TigerVNC writes desktop logs under `~/.config/tigervnc/`. For remote access,
forward a local port over SSH, then point your VNC viewer at that local port:

```sh
ssh -N -L 15900:127.0.0.1:5900 mimi@YOUR_HOST
# In another terminal:
vncviewer 127.0.0.1::15900
```

For yanxiang, forward `15901:127.0.0.1:5901` and connect to
`127.0.0.1::15901`. SSH handles authentication and encryption. No VNC password
is required. The X display number (`:10`) is independent of the VNC port (`5900`).
