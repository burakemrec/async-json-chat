"""İstemci ve sunucunun kullandığı satır tabanlı JSON protokolü."""

import asyncio
import json

HOST = "127.0.0.1"
PORT = 8888
MAX_LINE = 8192  # Bayt, satır sonu hariç
MAX_NAME = 32
MAX_MESSAGE = 2000


def valid_name(name: object) -> bool:
    return (
        isinstance(name, str)
        and 1 <= len(name) <= MAX_NAME
        and name.isprintable()
        and name == name.strip()
        and "[" not in name
        and "]" not in name
        and name.upper() not in {"SİSTEM", "SISTEM", "HATA"}
    )


def valid_message(text: object) -> bool:
    return (
        isinstance(text, str)
        and 1 <= len(text) <= MAX_MESSAGE
        and text.isprintable()
        and bool(text.strip())
    )


def encode(packet: dict) -> bytes:
    return (json.dumps(packet, ensure_ascii=False) + "\n").encode("utf-8")


async def read_packet(reader: asyncio.StreamReader) -> dict | None:
    line = await reader.readline()
    if not line:
        return None
    if not line.endswith(b"\n") or len(line) > MAX_LINE + 1:
        raise ValueError("Geçersiz satır.")
    try:
        packet = json.loads(line.decode("utf-8"))
    except RecursionError as exc:
        raise ValueError("JSON iç içe geçme sınırı aşıldı.") from exc
    if not isinstance(packet, dict):
        raise ValueError("JSON nesnesi bekleniyor.")
    return packet
