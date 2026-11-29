#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Controlador WireGuard nativo via Generic Netlink do Kernel Linux (zero dependencias externas).
Comunica diretamente com o modulo 'wireguard' do kernel Linux (AF_NETLINK / NETLINK_GENERIC),
eliminando qualquer dependencia de pacotes .deb ou versao de glibc (Bullseye/Bookworm/Trixie).
"""
from __future__ import annotations

import base64
import json
import socket
import struct
import sys
from typing import Dict, Iterator, Tuple

NETLINK_GENERIC = 16
NLM_F_REQUEST = 0x01
NLM_F_ACK = 0x04
NLM_F_DUMP = 0x300
NLMSG_ERROR = 0x02
NLMSG_DONE = 0x03
NLA_F_NESTED = 0x8000

GENL_ID_CTRL = 0x10
CTRL_CMD_GETFAMILY = 3
CTRL_ATTR_FAMILY_ID = 1
CTRL_ATTR_FAMILY_NAME = 2

WG_CMD_GET_DEVICE = 0
WG_CMD_SET_DEVICE = 1

WGDEVICE_F_REPLACE_PEERS = 1
WGDEVICE_A_IFNAME = 2
WGDEVICE_A_PRIVATE_KEY = 3
WGDEVICE_A_PUBLIC_KEY = 4
WGDEVICE_A_FLAGS = 5
WGDEVICE_A_LISTEN_PORT = 6
WGDEVICE_A_PEERS = 8

WGPEER_F_REPLACE_ALLOWEDIPS = 2
WGPEER_A_PUBLIC_KEY = 1
WGPEER_A_PRESHARED_KEY = 2
WGPEER_A_FLAGS = 3
WGPEER_A_ENDPOINT = 4
WGPEER_A_PERSISTENT_KEEPALIVE_INTERVAL = 5
WGPEER_A_LAST_HANDSHAKE_TIME = 6
WGPEER_A_RX_BYTES = 7
WGPEER_A_TX_BYTES = 8
WGPEER_A_ALLOWEDIPS = 9

WGALLOWEDIP_A_FAMILY = 1
WGALLOWEDIP_A_IPADDR = 2
WGALLOWEDIP_A_CIDR_MASK = 3


def nla_pack(attr_type: int, payload: bytes) -> bytes:
    nla_len = 4 + len(payload)
    pad_len = (4 - (nla_len % 4)) % 4
    return struct.pack("=HH", nla_len, attr_type) + payload + (b"\x00" * pad_len)


def nla_iter(buf: bytes, start: int = 0, end: int = -1) -> Iterator[Tuple[int, bytes]]:
    if end < 0 or end > len(buf):
        end = len(buf)
    pos = start
    while pos + 4 <= end:
        nla_len, nla_type = struct.unpack_from("=HH", buf, pos)
        if nla_len < 4 or pos + nla_len > end:
            break
        yield (nla_type & 0x7FFF), buf[pos + 4 : pos + nla_len]
        pos += (nla_len + 3) & ~3


def abrir_netlink() -> socket.socket:
    af_nl = getattr(socket, "AF_NETLINK", 16)
    s = socket.socket(af_nl, socket.SOCK_RAW, NETLINK_GENERIC)
    s.settimeout(3.0)
    s.bind((0, 0))
    return s


def obter_family_id_wireguard(s: socket.socket) -> int:
    genl = struct.pack("=BBH", CTRL_CMD_GETFAMILY, 1, 0)
    attrs = nla_pack(CTRL_ATTR_FAMILY_NAME, b"wireguard\x00")
    msg_len = 16 + len(genl) + len(attrs)
    nlhdr = struct.pack("=IHHII", msg_len, GENL_ID_CTRL, NLM_F_REQUEST | NLM_F_ACK, 1, 0)
    s.sendall(nlhdr + genl + attrs)

    fam_id = -1
    while True:
        pkt = s.recv(65536)
        off = 0
        while off + 16 <= len(pkt):
            nl_len, nl_type, _, _, _ = struct.unpack_from("=IHHII", pkt, off)
            if nl_len < 16 or off + nl_len > len(pkt):
                break
            if nl_type == NLMSG_ERROR:
                err = struct.unpack_from("=i", pkt, off + 16)[0]
                if err < 0:
                    raise RuntimeError(f"Modulo kernel wireguard indisponivel (errno={-err})")
                if fam_id > 0:
                    return fam_id
            elif nl_type == GENL_ID_CTRL:
                for atype, aval in nla_iter(pkt, off + 20, off + nl_len):
                    if atype == CTRL_ATTR_FAMILY_ID and len(aval) >= 2:
                        fam_id = struct.unpack_from("=H", aval, 0)[0]
            off += (nl_len + 3) & ~3
        if fam_id > 0:
            return fam_id


def configurar_wg(
    ifname: str,
    listen_port: int,
    priv_b64: str,
    peer_pub_b64: str,
    psk_b64: str,
    allowed_cidr: str,
    keepalive: int = 15,
) -> None:
    priv_raw = base64.b64decode(priv_b64.strip())
    pub_raw = base64.b64decode(peer_pub_b64.strip())
    psk_raw = base64.b64decode(psk_b64.strip())
    if len(priv_raw) != 32 or len(pub_raw) != 32 or len(psk_raw) != 32:
        raise ValueError("Chaves WireGuard devem ter 32 bytes decodificados")

    ip_str, mask_str = allowed_cidr.strip().split("/")
    ip_raw = socket.inet_aton(ip_str)
    mask_int = int(mask_str)

    aip0 = nla_pack(
        0 | NLA_F_NESTED,
        nla_pack(WGALLOWEDIP_A_FAMILY, struct.pack("=H", socket.AF_INET))
        + nla_pack(WGALLOWEDIP_A_IPADDR, ip_raw)
        + nla_pack(WGALLOWEDIP_A_CIDR_MASK, struct.pack("=B", mask_int)),
    )

    peer0 = nla_pack(
        0 | NLA_F_NESTED,
        nla_pack(WGPEER_A_PUBLIC_KEY, pub_raw)
        + nla_pack(WGPEER_A_PRESHARED_KEY, psk_raw)
        + nla_pack(WGPEER_A_FLAGS, struct.pack("=I", WGPEER_F_REPLACE_ALLOWEDIPS))
        + nla_pack(WGPEER_A_PERSISTENT_KEEPALIVE_INTERVAL, struct.pack("=H", keepalive))
        + nla_pack(WGPEER_A_ALLOWEDIPS | NLA_F_NESTED, aip0),
    )

    dev_attrs = (
        nla_pack(WGDEVICE_A_IFNAME, ifname.encode("ascii") + b"\x00")
        + nla_pack(WGDEVICE_A_PRIVATE_KEY, priv_raw)
        + nla_pack(WGDEVICE_A_FLAGS, struct.pack("=I", WGDEVICE_F_REPLACE_PEERS))
        + nla_pack(WGDEVICE_A_LISTEN_PORT, struct.pack("=H", listen_port))
        + nla_pack(WGDEVICE_A_PEERS | NLA_F_NESTED, peer0)
    )

    s = abrir_netlink()
    try:
        fam_id = obter_family_id_wireguard(s)
        genl = struct.pack("=BBH", WG_CMD_SET_DEVICE, 1, 0)
        msg_len = 16 + len(genl) + len(dev_attrs)
        nlhdr = struct.pack("=IHHII", msg_len, fam_id, NLM_F_REQUEST | NLM_F_ACK, 2, 0)
        s.sendall(nlhdr + genl + dev_attrs)

        pkt = s.recv(65536)
        if len(pkt) >= 20:
            _, nl_type, _, _, _ = struct.unpack_from("=IHHII", pkt, 0)
            if nl_type == NLMSG_ERROR:
                err = struct.unpack_from("=i", pkt, 16)[0]
                if err < 0:
                    raise RuntimeError(f"WG_CMD_SET_DEVICE falhou (errno={-err})")
    finally:
        s.close()


def consultar_status_wg(ifname: str) -> Dict[str, object]:
    s = abrir_netlink()
    try:
        fam_id = obter_family_id_wireguard(s)
        genl = struct.pack("=BBH", WG_CMD_GET_DEVICE, 1, 0)
        attrs = nla_pack(WGDEVICE_A_IFNAME, ifname.encode("ascii") + b"\x00")
        msg_len = 16 + len(genl) + len(attrs)
        nlhdr = struct.pack("=IHHII", msg_len, fam_id, NLM_F_REQUEST | NLM_F_DUMP, 3, 0)
        s.sendall(nlhdr + genl + attrs)

        info: Dict[str, object] = {
            "ok": True,
            "ifname": ifname,
            "listen_port": 0,
            "endpoint": None,
            "handshake_ts": 0,
            "rx_bytes": 0,
            "tx_bytes": 0,
        }
        concluido = False
        while not concluido:
            pkt = s.recv(65536)
            off = 0
            while off + 16 <= len(pkt):
                nl_len, nl_type, _, _, _ = struct.unpack_from("=IHHII", pkt, off)
                if nl_len < 16 or off + nl_len > len(pkt):
                    break
                if nl_type == NLMSG_DONE:
                    concluido = True
                    break
                if nl_type == NLMSG_ERROR:
                    err = struct.unpack_from("=i", pkt, off + 16)[0]
                    if err < 0:
                        return {"ok": False, "erro": -err}
                    concluido = True
                    break
                if nl_type == fam_id:
                    for dtype, dval in nla_iter(pkt, off + 20, off + nl_len):
                        if dtype == WGDEVICE_A_LISTEN_PORT and len(dval) >= 2:
                            info["listen_port"] = struct.unpack_from("=H", dval, 0)[0]
                        elif dtype == WGDEVICE_A_PEERS:
                            for _, pblob in nla_iter(dval):
                                for ptype, pval in nla_iter(pblob):
                                    if ptype == WGPEER_A_ENDPOINT and len(pval) >= 8:
                                        af = struct.unpack_from("=H", pval, 0)[0]
                                        if af == socket.AF_INET:
                                            port = socket.ntohs(struct.unpack_from("=H", pval, 2)[0])
                                            ip_s = socket.inet_ntoa(pval[4:8])
                                            info["endpoint"] = f"{ip_s}:{port}"
                                    elif ptype == WGPEER_A_LAST_HANDSHAKE_TIME and len(pval) >= 8:
                                        info["handshake_ts"] = struct.unpack_from("=q", pval, 0)[0]
                                    elif ptype == WGPEER_A_RX_BYTES and len(pval) >= 8:
                                        info["rx_bytes"] = struct.unpack_from("=Q", pval, 0)[0]
                                    elif ptype == WGPEER_A_TX_BYTES and len(pval) >= 8:
                                        info["tx_bytes"] = struct.unpack_from("=Q", pval, 0)[0]
                off += (nl_len + 3) & ~3
        return info
    finally:
        s.close()


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "status":
        print(json.dumps(consultar_status_wg(sys.argv[2])))
        return 0
    if len(sys.argv) >= 8 and sys.argv[1] == "set":
        configurar_wg(
            ifname=sys.argv[2],
            listen_port=int(sys.argv[3]),
            priv_b64=sys.argv[4],
            peer_pub_b64=sys.argv[5],
            psk_b64=sys.argv[6],
            allowed_cidr=sys.argv[7],
            keepalive=int(sys.argv[8]) if len(sys.argv) >= 9 else 15,
        )
        print(json.dumps(consultar_status_wg(sys.argv[2])))
        return 0
    print("Uso: wg_kernel_ctl.py status <ifname> | set <ifname> <port> <priv> <peer_pub> <psk> <allowed_cidr> [keepalive]", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
