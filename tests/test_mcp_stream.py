"""Offline MCP stream contract. No network or live credentials are used."""
import asyncio
import random
import unittest
from unittest.mock import patch

import httpx
from httpx_sse import EventSource

from hushcrew.core.domain import Problem
from hushcrew.integrations import connectors, mcp_stream

URL = httpx.URL("http://127.0.0.1:9000/mcp")


class Fragments(httpx.AsyncByteStream):
    def __init__(self, *chunks):
        self.chunks = chunks
        self.reads = 0
        self.closed = False

    async def __aiter__(self):
        for chunk in self.chunks:
            self.reads += 1
            yield chunk

    async def aclose(self):
        self.closed = True


class ReaderTests(unittest.TestCase):
    def readers(self):
        yield mcp_stream.PortableEvents()
        if mcp_stream._native_events:
            yield mcp_stream._native_events()

    def test_every_split_including_utf8_bom_and_trailing_cr(self):
        wire = "\ufeff: ping\r\nid: 42\rdata: café🦀\r\n\r\ndata: ಎರಡು\r\rdata: end\n"
        expected = ": ping\nid: 42\ndata: café🦀\n\ndata: ಎರಡು\n\n".encode()
        raw = wire.encode()
        for cut in range(len(raw) + 1):
            for reader in self.readers():
                output = reader.feed(raw[:cut]) + reader.feed(b"") + reader.feed(raw[cut:])
                self.assertEqual(output, expected)
                self.assertEqual(reader.feed(b"\n"), b"data: end\n\n")
                self.assertEqual(reader.feed(b"\xef\xbb\xbfdata: body\n\n"), b"\xef\xbb\xbfdata: body\n\n")

    def test_random_chunk_sizes_match_complete_events(self):
        rng = random.Random(8521)
        for _ in range(60):
            lines = [": comment", "id: 1", "retry: 75", "data: პირველი", "data: two", "",
                     "id: 2", "data: ", "", "event: message", "data: done", ""]
            wire = "".join(line + rng.choice(["\n", "\r", "\r\n"]) for line in lines).encode()
            # Two adjacent CR and LF bytes are one separator even if generated independently.
            wire += b"\n\ndata: unfinished"
            complete = wire.replace(b"\r\n", b"\n").replace(b"\r", b"\n").rsplit(b"data:", 1)[0]
            for reader in self.readers():
                pos = 0
                output = bytearray()
                while pos < len(wire):
                    size = rng.randint(1, 18)
                    output.extend(reader.feed(wire[pos:pos + size]))
                    pos += size
                self.assertEqual(output, complete)

    def test_invalid_text_and_exact_raw_limit(self):
        for wire in (b"data: \xff\n\n", b"data: \0\n\n", b"data: \xed\xa0\x80\r\r"):
            for reader in self.readers():
                with self.assertRaises(ValueError):
                    reader.feed(wire)
        for reader in self.readers():
            data = b"data: " + b"x" * (mcp_stream.SESSION_BYTES - 10)
            self.assertEqual(reader.feed(data), b"")
            self.assertEqual(reader.feed(b"\r\n\r\n"), data + b"\n\n")
            with self.assertRaises(ValueError):
                reader.feed(b"x")


class StreamTests(unittest.IsolatedAsyncioTestCase):
    def transport(self):
        transport = connectors.ResourceTransport(URL)
        self.addAsyncCleanup(transport.aclose)
        return transport

    async def test_httpx_events_keep_id_retry_comments_and_multiline_data(self):
        transport = self.transport()
        wire = "\ufeff: ok\nid: 8\rretry: 200\r\ndata: 👋\ndata: नमस्ते\r\n\r\ndata: next\r\rdata: partial".encode()
        stream = Fragments(*(wire[i:i+1] for i in range(len(wire))))
        response = httpx.Response(200, headers={"content-type": "text/event-stream; charset=utf-8"},
                                  stream=stream)
        transport.check_response(httpx.Request("POST", URL), response)
        events = [(e.id, e.retry, e.data) async for e in EventSource(response).aiter_sse()]
        self.assertEqual(events, [("8", 200, "👋\nनमस्ते"), ("8", None, "next")])
        self.assertTrue(stream.closed)
        self.assertEqual(transport.remaining, mcp_stream.SESSION_BYTES - len(wire))

    async def test_no_partial_event_on_stream_close_or_cross_response_carryover(self):
        transport = self.transport()
        a = Fragments(b"data: a\r\n\r", b"\ndata: discarded")
        b = Fragments(b"data: b\r\r")
        first = mcp_stream.LimitedStream(a, transport, events=True)
        second = mcp_stream.LimitedStream(b, transport, events=True)
        self.assertEqual(await anext(aiter(first)), b"data: a\n\n")
        self.assertEqual(a.reads, 1)
        await first.aclose()
        self.assertTrue(a.closed)
        self.assertEqual([x async for x in second], [b"data: b\n\n"])
        await second.aclose()

    async def test_shared_budget_counts_raw_bytes_before_normalization(self):
        transport = self.transport()
        transport.remaining = 12
        a = mcp_stream.LimitedStream(Fragments(b": a\r\n\r\n"), transport, events=True)
        b = mcp_stream.LimitedStream(Fragments(b"12345", b"6"), transport)
        self.assertEqual([x async for x in a], [b": a\n\n"])
        cursor = aiter(b)
        self.assertEqual(await anext(cursor), b"12345")
        self.assertEqual(transport.remaining, 0)
        with self.assertRaises(Problem):
            await anext(cursor)
        self.assertTrue(transport.rejected.is_set())

    async def test_response_rejected_before_body_and_no_reconnect(self):
        for headers in ({"Content-Length": "2097153"}, {"Content-Length": "1, 2"},
                        {"Content-Encoding": "gzip"}, {"Content-Type": "text/event-stream-extra"}):
            transport = self.transport()
            body = Fragments(b"unused")
            response = httpx.Response(200, headers={"Content-Type": "application/json", **headers}, stream=body)
            with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", return_value=response) as send:
                for _ in range(2):
                    with self.assertRaises(Problem):
                        await transport.handle_async_request(httpx.Request("POST", URL))
                self.assertEqual(send.await_count, 1)
            self.assertTrue(body.closed)
            self.assertEqual(body.reads, 0)

    async def test_bad_stream_ends_browse_promptly_and_closes_transport(self):
        conn = dict(url=str(URL), id="example", bearer="")
        body = Fragments(b"data: secret\xff\n\n")
        response = httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=body)
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", return_value=response) as send:
            async with asyncio.timeout(5):
                with self.assertRaises(Problem) as error:
                    await connectors.browse(conn)
            self.assertNotIn("secret", str(error.exception))
            self.assertTrue(body.closed)
            self.assertEqual(send.await_count, 1)

    async def test_response_rejection_stops_other_open_streams(self):
        transport = self.transport()
        good = mcp_stream.LimitedStream(Fragments(b"data: one\n\n", b"data: two\n\n"), transport, events=True)
        bad = mcp_stream.LimitedStream(Fragments(b"data: \xff\n\n"), transport, events=True)
        stream = aiter(good)
        self.assertEqual(await anext(stream), b"data: one\n\n")
        with self.assertRaises(Problem):
            await anext(aiter(bad))
        with self.assertRaises(Problem):
            await anext(stream)
        await bad.aclose()
        await good.aclose()

    async def test_duplicate_content_type_is_ambiguous(self):
        transport = self.transport()
        headers = [("Content-Type", "text/event-stream"), ("Content-Type", "application/json")]
        body = Fragments(b"unread")
        response = httpx.Response(200, headers=headers, stream=body)
        with patch.object(httpx.AsyncHTTPTransport, "handle_async_request", return_value=response):
            with self.assertRaises(Problem):
                await transport.handle_async_request(httpx.Request("GET", URL))
        self.assertTrue(body.closed)
        self.assertEqual(body.reads, 0)
