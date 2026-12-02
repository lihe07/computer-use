#!/usr/bin/env python3
"""Verify X509Plain login and a raw framebuffer, using an existing WayVNC config."""
import argparse
from pathlib import Path
import socket
import ssl
import struct


def read(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise RuntimeError('VNC connection closed unexpectedly')
        data.extend(chunk)
    return bytes(data)


def check(config, host, reject=False):
    with socket.create_connection((host, int(config['port'])), timeout=15) as raw:
        assert read(raw, 12) == b'RFB 003.008\n'
        raw.sendall(b'RFB 003.008\n')
        types = read(raw, read(raw, 1)[0])
        assert types == bytes([19]), f'Expected only VeNCrypt, got {types!r}'
        raw.sendall(bytes([19]))
        assert read(raw, 2) == b'\x00\x02'
        raw.sendall(b'\x00\x02')
        assert read(raw, 1) == b'\x00'
        count = read(raw, 1)[0]
        subtypes = struct.unpack('>' + 'I' * count, read(raw, 4 * count))
        assert subtypes == (262,), f'Expected only X509Plain, got {subtypes}'
        raw.sendall(struct.pack('>I', 262))
        assert read(raw, 1) == b'\x01'
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        with context.wrap_socket(raw, server_hostname=host) as sock:
            # Pin the existing certificate, including for self-signed deployments.
            expected = ssl.PEM_cert_to_DER_cert(Path(config['certificate_file']).read_text())
            assert sock.getpeercert(binary_form=True) == expected, 'Certificate changed'
            user = config['username'].encode()
            password = (config['password'] + '-invalid' if reject else config['password']).encode()
            sock.sendall(struct.pack('>II', len(user), len(password)) + user + password)
            status, = struct.unpack('>I', read(sock, 4))
            if reject:
                assert status != 0, 'Invalid password was accepted'
                print(f"{config['username']}: invalid password rejected")
                return
            assert status == 0, 'VNC authentication failed'
            sock.sendall(b'\x01')  # Shared session: leave other clients connected.
            width, height = struct.unpack('>HH', read(sock, 4))
            read(sock, 16)
            length, = struct.unpack('>I', read(sock, 4))
            name = read(sock, length).decode()
            # Ask for 32-bit little-endian true color and raw encoding.
            sock.sendall(struct.pack('>BBBBBBBBHHHBBBxxx', 0, 0, 0, 0, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
            sock.sendall(struct.pack('>BBHi', 2, 0, 1, 0))
            sock.sendall(struct.pack('>BBHHHH', 3, 0, 0, 0, width, height))
            assert read(sock, 1) == b'\x00', 'Expected framebuffer update'
            _, rectangles = struct.unpack('>BH', read(sock, 3))
            pixels = 0
            for _ in range(rectangles):
                x, y, w, h, encoding = struct.unpack('>HHHHi', read(sock, 12))
                assert encoding == 0, f'Unexpected encoding {encoding}'
                read(sock, w * h * 4)
                pixels += w * h
            assert pixels == width * height, 'Incomplete framebuffer'
            print(f'{name}: TLS certificate pinned, login OK, received {width}x{height} framebuffer')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('--host', default='127.0.0.1')
    args = parser.parse_args()
    config = dict(line.split('=', 1) for line in args.config.read_text().splitlines()
                  if line.strip() and not line.lstrip().startswith('#'))
    check(config, args.host, reject=True)
    check(config, args.host)


if __name__ == '__main__':
    main()
