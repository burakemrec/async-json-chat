import asyncio
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import client
from protocol import HOST, MAX_LINE, MAX_MESSAGE, MAX_NAME, encode, read_packet, valid_name
from server import ChatServer


class ChatTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.chat = ChatServer(port=0)
        self.listener = await asyncio.start_server(
            self.chat.handle_client, HOST, 0, limit=MAX_LINE
        )
        self.port = self.listener.sockets[0].getsockname()[1]
        self.writers = []

    async def asyncTearDown(self):
        self.listener.close()
        for writer in self.writers:
            writer.close()
            await writer.wait_closed()
        await self.listener.wait_closed()

    async def connect(self):
        reader, writer = await asyncio.open_connection(HOST, self.port, limit=MAX_LINE)
        self.writers.append(writer)
        return reader, writer

    async def receive(self, reader):
        return await asyncio.wait_for(read_packet(reader), timeout=2)

    async def join(self, name):
        reader, writer = await self.connect()
        writer.write(encode({"type": "join", "username": name}))
        self.assertEqual((await self.receive(reader))["type"], "system")
        return reader, writer

    async def test_broadcast_uses_session_name_and_skips_sender(self):
        ada, writer = await self.join("Ada")
        can, other = await self.join("Can")
        self.assertIn("Can sohbete katıldı", (await self.receive(ada))["message"])
        writer.write(encode({"type": "message", "sender": "Can", "message": "Günaydın 👋"}))
        self.assertEqual(
            await self.receive(can),
            {"type": "message", "sender": "Ada", "message": "Günaydın 👋"},
        )
        other.close()
        self.assertIn("Can sohbetten ayrıldı", (await self.receive(ada))["message"])
        await self.join("Can")

    async def test_duplicate_name_does_not_remove_first_user(self):
        _, first = await self.join("Ada")
        reader, writer = await self.connect()
        writer.write(encode({"type": "join", "username": "Ada"}))
        self.assertEqual((await self.receive(reader))["type"], "error")
        self.assertIsNone(await self.receive(reader))
        can, _ = await self.join("Can")
        first.write(encode({"type": "message", "message": "Merhaba"}))
        self.assertEqual((await self.receive(can))["sender"], "Ada")

    async def test_one_name_per_connection(self):
        reader, writer = await self.join("Ada")
        writer.write(encode({"type": "join", "username": "Can"}))
        self.assertEqual((await self.receive(reader))["type"], "error")
        self.assertEqual(list(self.chat.clients), ["Ada"])

    async def test_join_required(self):
        reader, writer = await self.connect()
        writer.write(encode({"type": "message", "message": "Merhaba"}))
        self.assertEqual((await self.receive(reader))["type"], "error")
        self.assertIsNone(await self.receive(reader))

    async def test_invalid_messages_are_not_forwarded(self):
        ada, writer = await self.join("Ada")
        can, _ = await self.join("Can")
        await self.receive(ada)
        for text in (None, [], " ", "a\nb", "\x1b[2J", "x" * (MAX_MESSAGE + 1)):
            writer.write(encode({"type": "message", "message": text}))
            self.assertEqual((await self.receive(ada))["type"], "error")
        writer.write(encode({"type": "message", "message": "Geçerli"}))
        self.assertEqual((await self.receive(can))["message"], "Geçerli")

    async def test_malformed_or_oversized_input_closes_connection(self):
        for raw in (b"[]\n", b"{\n", b"\xff\n", b"x" * (MAX_LINE + 1) + b"\n"):
            reader, writer = await self.connect()
            writer.write(raw)
            self.assertIsNone(await self.receive(reader))

    def test_name_rules(self):
        for name in ("", " ", None, "a\nb", "[HATA]", "SİSTEM", "x" * (MAX_NAME + 1)):
            self.assertFalse(valid_name(name))
        self.assertTrue(valid_name("Çağrı"))

    async def test_client_filters_untrusted_terminal_output(self):
        reader = asyncio.StreamReader()
        reader.feed_data(encode({"type": "system", "message": "\x1b[2J"}))
        reader.feed_data(encode({"type": "message", "sender": "a\nb", "message": "gizle"}))
        reader.feed_data(encode({"type": "message", "sender": "Ada", "message": "göster"}))
        reader.feed_eof()
        with redirect_stdout(io.StringIO()) as output:
            await client.listen_to_server(reader)
        self.assertNotIn("\x1b[2J", output.getvalue())
        self.assertNotIn("gizle", output.getvalue())
        self.assertIn("göster", output.getvalue())

    async def test_client_stops_waiting_for_input_on_disconnect(self):
        await self.join("Ada")
        reader, writer = await self.connect()

        async def wait_for_input(prompt):
            await asyncio.Event().wait()

        with patch("client.aioconsole.ainput", wait_for_input), redirect_stdout(io.StringIO()):
            await asyncio.wait_for(client.chat(reader, writer, "Ada"), timeout=2)
        self.assertTrue(writer.is_closing())

    async def test_exit_closes_client(self):
        reader, writer = await self.connect()
        with (
            patch("client.aioconsole.ainput", return_value="/exit"),
            redirect_stdout(io.StringIO()),
        ):
            await asyncio.wait_for(client.chat(reader, writer, "Ada"), timeout=2)
        self.assertTrue(writer.is_closing())

    async def test_server_shutdown_closes_active_and_pending_connections(self):
        reader, _ = await self.join("Ada")
        pending, writer = await self.connect()
        writer.write(b"{")
        # start() aynı yerel dinleyiciyi kullansın.
        with patch("server.asyncio.start_server", return_value=self.listener):
            task = asyncio.create_task(self.chat.start())
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=2)
        self.assertIsNone(await self.receive(reader))
        self.assertIsNone(await self.receive(pending))
