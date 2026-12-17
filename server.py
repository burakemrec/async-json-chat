import asyncio
import logging
from contextlib import suppress

from protocol import HOST, MAX_LINE, PORT, encode, read_packet, valid_message, valid_name

logger = logging.getLogger("ChatServer")
JOIN_TIMEOUT = 15
WRITE_TIMEOUT = 5


async def send(writer: asyncio.StreamWriter, payload: bytes):
    writer.write(payload)
    async with asyncio.timeout(WRITE_TIMEOUT):
        await writer.drain()


class ChatServer:
    def __init__(self, host: str = HOST, port: int = PORT):
        self.host = host
        self.port = port
        self.clients: dict[str, asyncio.StreamWriter] = {}
        self.connections: set[asyncio.StreamWriter] = set()

    async def broadcast(self, message: dict, exclude_user: str | None = None):
        payload = encode(message)
        for username, writer in list(self.clients.items()):
            if username == exclude_user or writer.is_closing():
                continue
            try:
                await send(writer, payload)
            except OSError:
                # Temizliği yalnızca bu bağlantının kendi görevi yapar.
                writer.close()

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.connections.add(writer)
        username = None
        try:
            # Yalnızca ilk paket kullanıcı adı belirleyebilir.
            async with asyncio.timeout(JOIN_TIMEOUT):
                first = await read_packet(reader)
            if first is None:
                return
            name = first.get("username")
            if first.get("type") != "join" or not valid_name(name) or name in self.clients:
                await send(
                    writer,
                    encode(
                        {"type": "error", "message": "Geçersiz veya alınmış kullanıcı adı."}
                    ),
                )
                return

            username = name
            self.clients[username] = writer
            logger.info("Kullanıcı bağlandı: %s", username)
            await send(writer, encode({"type": "system", "message": f"Hoş geldin {username}!"}))
            await self.broadcast(
                {"type": "system", "message": f"{username} sohbete katıldı!"},
                exclude_user=username,
            )

            while (packet := await read_packet(reader)) is not None:
                text = packet.get("message")
                if packet.get("type") != "message" or not valid_message(text):
                    await send(writer, encode({"type": "error", "message": "Geçersiz mesaj."}))
                    continue

                # Gönderen adını oturumdan al.
                await self.broadcast(
                    {"type": "message", "sender": username, "message": text},
                    exclude_user=username,
                )
        except ValueError:
            logger.info("Geçersiz veri nedeniyle bağlantı kapatıldı.")
        except OSError:
            logger.info("Bağlantı kesildi veya zaman aşımına uğradı.")
        finally:
            self.connections.discard(writer)
            writer.close()
            if username is not None:
                del self.clients[username]
                logger.info("Kullanıcı ayrıldı: %s", username)
                await self.broadcast(
                    {"type": "system", "message": f"{username} sohbetten ayrıldı."}
                )
            with suppress(OSError):
                async with asyncio.timeout(WRITE_TIMEOUT):
                    await writer.wait_closed()

    async def start(self):
        server = await asyncio.start_server(
            self.handle_client, self.host, self.port, limit=MAX_LINE
        )
        logger.info("Sohbet sunucusu %s:%s üzerinde aktif.", self.host, self.port)
        async with server:
            # start_server bağlantıları kabul ediyor. Ctrl+C tüm oturumları kapatır.
            try:
                await asyncio.Future()
            finally:
                server.close()
                for writer in self.connections:
                    writer.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    try:
        asyncio.run(ChatServer().start())
    except KeyboardInterrupt:
        logger.info("Sunucu kapatılıyor.")
