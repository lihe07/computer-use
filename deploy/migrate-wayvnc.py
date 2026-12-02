#!/usr/bin/env python3
"""Prepare a user's XFCE service from an authenticated WayVNC configuration.

Does not stop/start desktops or remove packages. Run as root, then follow README.
"""
import argparse
import datetime
import ipaddress
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('user')
    parser.add_argument('--display', required=True, type=int)
    parser.add_argument('--geometry', default='1920x1080')
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error('run as root')
    if not re.fullmatch(r'[a-z_][a-z0-9_-]*', args.user):
        parser.error('unsupported username')
    if not 1 <= args.display <= 99 or not re.fullmatch(r'[1-9][0-9]*x[1-9][0-9]*', args.geometry):
        parser.error('invalid display or geometry')
    user = pwd.getpwnam(args.user)
    home = Path(user.pw_dir)
    if not re.fullmatch(r'/[a-zA-Z0-9_./-]+', str(home)):
        parser.error('unsupported home path')
    config = {}
    for line in (home / '.config/wayvnc/config').read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#'):
            key, value = line.split('=', 1)
            config[key.strip()] = value.strip()
    if config.get('enable_auth') != 'true' or config.get('username') != args.user or not config.get('password'):
        parser.error('requires authenticated WayVNC config for this user')
    address = str(ipaddress.ip_address(config.get('address', '127.0.0.1')))
    port = int(config.get('port', '5900'))
    if not 1 <= port <= 65535:
        parser.error('invalid port')
    cert = Path(config['certificate_file']).read_bytes()
    key = Path(config['private_key_file']).read_bytes()
    password_hash = subprocess.run(['openssl', 'passwd', '-6', '-stdin'],
        input=config['password'] + '\n', text=True, capture_output=True, check=True).stdout.strip()
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup = Path('/var/backups/xfce-vnc') / f'{args.user}-{stamp}'
    backup.mkdir(parents=True, mode=0o700)
    os.chmod(backup.parent, 0o700)

    def write(path, content, mode=0o644, owner=None):
        if path.exists():
            target = backup / str(path).lstrip('/')
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Set restrictive permissions before writing any credentials.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(content.encode() if isinstance(content, str) else content)
        if owner:
            os.chown(path, owner.pw_uid, owner.pw_gid)

    directory = home / '.config/tigervnc'
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chown(directory, user.pw_uid, user.pw_gid)
    os.chmod(directory, 0o700)
    write(directory / 'tls-cert.pem', cert, 0o600, user)
    write(directory / 'tls-key.pem', key, 0o600, user)
    write(directory / 'passwd.pam', f'{args.user}:{password_hash}\n', 0o600, user)
    write(Path(f'/etc/pam.d/xfce-vnc-{args.user}'),
          f'auth required pam_pwdfile.so pwdfile={directory}/passwd.pam\n'
          'account required pam_permit.so\nsession required pam_permit.so\npassword required pam_deny.so\n')
    write(Path(f'/etc/xfce-vnc/{args.user}.env'),
          f'VNC_DISPLAY=:{args.display}\nVNC_PORT={port}\nVNC_ADDRESS={address}\n'
          f'VNC_GEOMETRY={args.geometry}\nVNC_CERT={directory}/tls-cert.pem\n'
          f'VNC_KEY={directory}/tls-key.pem\nXDG_RUNTIME_DIR=/run/user/{user.pw_uid}\n')
    write(Path(f'/etc/systemd/system/xfce-vnc@{args.user}.service.d/session.conf'),
          f'[Unit]\nRequires=user@{user.pw_uid}.service\nAfter=user@{user.pw_uid}.service\n')
    source = Path(__file__).resolve().parent
    write(Path('/usr/local/bin/xfce-vnc-xstartup'), (source / 'xfce-vnc-xstartup').read_bytes(), 0o755)
    write(Path('/etc/systemd/system/xfce-vnc@.service'), (source / 'xfce-vnc@.service').read_bytes())
    subprocess.run(['loginctl', 'enable-linger', args.user], check=True)
    subprocess.run(['systemctl', 'start', f'user@{user.pw_uid}.service'], check=True)
    subprocess.run(['systemctl', 'daemon-reload'], check=True)
    print(f'Prepared xfce-vnc@{args.user}: display :{args.display}, port {port}. Backup: {backup}')
    print('Stop the old desktop before enabling the new service. See deploy/README.md.')


if __name__ == '__main__':
    main()
