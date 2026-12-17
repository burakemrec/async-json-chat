import asyncio
import sys
from contextlib import suppress

import aioconsole

from protocol import (
    HOST,
    MAX_LINE,
    MAX_MESSAGE,
    MAX_NAME,
    PORT,
    encode,
    read_packet,
    valid_message,
    valid_name,
)


async def listen_to_server(reader: asyncio.StreamReader):
    """Sunucudan gelen JSON mesajlarını doğrular ve terminale yansıtır."""
    while (response := await read_packet(reader)) is not None:
        res_type = response.get("type")
        text = response.get("message")
        if not valid_message(text):
            continue
        if res_type == "system":
            line = f"\033[93m[SİSTEM] {text}\033[0m"
        elif res_type == "message" and valid_name(response.get("sender")):
            line = f"\033[92m[{response['sender']}]:\033[0m {text}"
        elif res_type == "error":
            line = f"\033[91m[HATA] {text}\033[0m"
        else:
            continue
        print(f"\r{line}\n> ", end="", flush=True)
    print("\n[Sistem] Sunucu ile bağlantı kesildi.")


async def send_messages(writer: asyncio.StreamWriter, username: str):
    """Kullanıcının terminale yazdığı mesajları sunucuya JSON olarak gönderir."""
    writer.write(encode({"type": "join", "username": username}))
    await writer.drain()
    while True:
        user_input = await aioconsole.ainput("> ")
        if user_input.strip().lower() == "/exit":
            return
        if not user_input.strip():
            continue
        if not valid_message(user_input):
            print(f"En fazla {MAX_MESSAGE} yazdırılabilir karakter girin.")
            continue
        writer.write(encode({"type": "message", "message": user_input}))
        await writer.drain()


async def chat(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, username: str):
    try:
        async with asyncio.TaskGroup() as tg:
            listener = tg.create_task(listen_to_server(reader))
            sender = tg.create_task(send_messages(writer, username))
            # Normal çıkışta da diğer görev terminal veya ağ girdisi beklememeli.
            _, pending = await asyncio.wait(
                [listener, sender], return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
    except* EOFError:
        pass
    except* (OSError, ValueError):
        print("\nBağlantı kesildi veya sunucudan geçersiz veri geldi.")
    finally:
        writer.close()
        with suppress(OSError):
            async with asyncio.timeout(5):
                await writer.wait_closed()


async def main():
    username = (await aioconsole.ainput("Kullanıcı adınız: ")).strip()
    if not valid_name(username):
        print(f"Geçersiz kullanıcı adı! En fazla {MAX_NAME} karakter girin.")
        return

    try:
        reader, writer = await asyncio.open_connection(HOST, PORT, limit=MAX_LINE)
    except OSError:
        print("Sunucuya bağlanılamadı. Lütfen sunucunun açık olduğundan emin olun.")
        return

    await chat(reader, writer, username)
    print("Sohbet kapatıldı.")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    try:
        asyncio.run(main())
    except (KeyboardInterrupt, EOFError):
        print("\nÇıkış yapıldı.")
