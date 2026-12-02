#!/usr/bin/env python3
"""Verify passwordless VNC and a complete framebuffer on a loopback listener."""
import argparse
import socket
import struct


def read(sock, size):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise RuntimeError('VNC connection closed unexpectedly')
        data.extend(chunk)
    return bytes(data)


def check(port, host):
    with socket.create_connection((host, port), timeout=15) as sock:
        assert read(sock, 12) == b'RFB 003.008\n'
        sock.sendall(b'RFB 003.008\n')
        types = read(sock, read(sock, 1)[0])
        assert types == bytes([1]), f'Expected only None authentication, got {types!r}'
        sock.sendall(bytes([1]))
        status, = struct.unpack('>I', read(sock, 4))
        assert status == 0, 'Passwordless connection failed'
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
        print(f'{name}: passwordless connection OK, received {width}x{height} framebuffer')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', type=int)
    parser.add_argument('--host', choices=['127.0.0.1', '::1'], default='127.0.0.1')
    args = parser.parse_args()
    check(args.port, args.host)


if __name__ == '__main__':
    main()
