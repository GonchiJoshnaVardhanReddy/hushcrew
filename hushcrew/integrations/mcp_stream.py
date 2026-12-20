"""Frame HTTP server-sent events for the MCP SDK. State is private to one response."""
import httpx

from hushcrew.core.domain import Problem

try:
    from hushcrew_recall import McpEvents as _native_events
except ImportError:
    _native_events = None

SESSION_BYTES = 2 * 1024 * 1024


class PortableEvents:
    """Normalize CRLF, CR and LF. Forward complete UTF-8 events only."""

    def __init__(self):
        self.pending = bytearray()
        self.received = 0
        self.after_cr = False
        self.started = False

    def feed(self, chunk):
        self.received += len(chunk)
        if self.received > SESSION_BYTES:
            raise ValueError("MCP stream too large")
        if not chunk:
            return b""
        if self.after_cr and chunk.startswith(b"\n"):
            chunk = chunk[1:]
        self.after_cr = chunk.endswith(b"\r")
        scan = max(0, len(self.pending) - 1)
        self.pending.extend(chunk.replace(b"\r\n", b"\n").replace(b"\r", b"\n"))
        last = self.pending.rfind(b"\n\n", scan)
        end = last + 2 if last >= 0 else int(self.pending.startswith(b"\n"))
        if not end:
            return b""
        block = bytes(memoryview(self.pending)[:end])
        del self.pending[:end]
        if not self.started:
            self.started = True
            block = block.removeprefix(b"\xef\xbb\xbf")
        if b"\0" in block:
            raise ValueError("Invalid MCP event data")
        if not block.isascii():
            block.decode("utf-8", errors="strict")
        return block


def event_reader():
    return (_native_events or PortableEvents)()


class LimitedStream(httpx.AsyncByteStream):
    """Count raw bytes across requests before any per-response framing."""

    def __init__(self, stream, transport, *, events=False):
        self.stream = stream
        self.transport = transport
        self.reader = event_reader() if events else None

    async def __aiter__(self):
        async for chunk in self.stream:
            self.transport.remaining -= len(chunk)
            if self.transport.remaining < 0 or self.transport.rejected.is_set():
                self.transport.rejected.set()
                raise Problem("MCP session rejected.")
            if self.reader is not None:
                try:
                    chunk = self.reader.feed(chunk)
                except ValueError:
                    self.transport.rejected.set()
                    raise Problem("Invalid MCP stream.") from None
            if chunk:
                yield chunk

    async def aclose(self):
        self.reader = None
        await self.stream.aclose()
