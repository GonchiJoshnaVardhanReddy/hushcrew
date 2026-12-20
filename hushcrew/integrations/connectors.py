"""User-driven MCP discovery and text resource import, without model-initiated calls."""
import asyncio
import hashlib
import json
import ipaddress
from pathlib import Path
import socket
import sys

import httpx
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from hushcrew.access import gateway
from hushcrew.integrations.mcp_stream import LimitedStream, SESSION_BYTES
from hushcrew.core.domain import Problem, require


try:
    from hushcrew_recall import resource_text as _native_text
except ImportError:
    _native_text = None

PREVIEW_LIMIT = 12_000
# Avoid crossing the Python/Rust boundary for a handful of small strings.
NATIVE_PREVIEW_MIN = 65_536


def _portable_text(parts):
    """Keep at most the preview, while checking every part including the discarded tail."""
    pieces = []
    remaining = PREVIEW_LIMIT
    truncated = False
    for index, text in enumerate(parts):
        if "\x00" in text:
            raise ValueError("Invalid resource text")
        if index:
            if remaining:
                pieces.append("\n")
                remaining -= 1
            else:
                truncated = True
        if len(text) > remaining:
            truncated = True
        if remaining:
            pieces.append(text[:remaining])
            remaining -= min(remaining, len(text))
    return "".join(pieces), truncated


def resource_preview(parts):
    """Validate the entire response and keep a bounded, character-based preview."""
    size = sum(map(len, parts)) + max(0, len(parts) - 1)
    if len(parts) == 1 or size <= PREVIEW_LIMIT:
        text = parts[0] if len(parts) == 1 else "\n".join(parts)
        require("\x00" not in text, "Invalid resource text.")
        return text[:PREVIEW_LIMIT], size > PREVIEW_LIMIT
    # Avoid materializing UTF-8 copies of large Python Unicode strings.
    try:
        if _native_text is not None and size >= NATIVE_PREVIEW_MIN and all(map(str.isascii, parts)):
            return _native_text(parts)
        return _portable_text(parts)
    except ValueError:
        raise Problem("Invalid resource text.") from None


def endpoint(raw):
    try:
        url = httpx.URL(raw)
        require(url.host and not (url.userinfo or url.fragment or url.query) and "\\" not in raw,
                "Enter the server URL without credentials, query or fragment.")
        if url.host == "127.0.0.1":
            require(url.scheme in ("http","https") and (url.port or 0)>1023,
                    "Choose a local MCP port above 1023.")
        else:
            require(url.scheme=="https", "Use HTTPS or a local http://127.0.0.1 address.")
        return url
    except (httpx.InvalidURL, UnicodeError):
        raise Problem("Enter a valid MCP URL.")


class ResourceTransport(httpx.AsyncHTTPTransport):
    """Connect to the validated address. Keep the original name for TLS and Host."""
    def __init__(self, approved):
        super().__init__(trust_env=False)
        self.approved = approved
        self.remaining = SESSION_BYTES
        self.rejected = asyncio.Event()

    async def stop_on_rejection(self):
        # The SDK can reconnect a broken SSE stream. A policy rejection must
        # end this browse, including any other open stream, before a retry.
        await self.rejected.wait()
        raise Problem("MCP session rejected.")

    async def handle_async_request(self, request):
        require(not self.rejected.is_set(), "MCP session rejected.")
        url = endpoint(str(request.url))
        require(url == self.approved and request.method in ("GET", "POST", "DELETE"),
                "The MCP endpoint changed.")
        request.headers["Accept-Encoding"] = "identity"
        if url.host != "127.0.0.1":
            info = await asyncio.get_running_loop().getaddrinfo(url.host,url.port or 443,type=socket.SOCK_STREAM)
            addresses = [ipaddress.ip_address(hit[4][0]) for hit in info]
            require(addresses and all(ip.is_global and not ip.is_multicast for ip in addresses),
                    "Use a public HTTPS host or the explicit local loopback address.")
            request.extensions["sni_hostname"] = url.raw_host.decode("ascii")
            request.url = url.copy_with(host=str(addresses[0]))
        require(not self.rejected.is_set() and gateway.owner(gateway.current()), "Access ended.")
        response = await super().handle_async_request(request)
        try:
            self.check_response(request, response)
        except (ValueError, OverflowError):
            self.rejected.set()
            await response.aclose()
            raise Problem("Invalid MCP response.") from None
        return response

    def check_response(self, request, response):
        headers = response.headers
        require(not response.is_redirect and headers.get("Content-Encoding", "identity").lower() == "identity",
                "MCP responses must be direct and uncompressed.")
        if "Content-Length" in headers:
            declared = headers["Content-Length"]
            require(declared.isascii() and declared.isdecimal() and int(declared) <= self.remaining,
                    "Invalid MCP response length.")
        require(len(headers.get_list("Content-Type")) <= 1, "Ambiguous MCP response type.")
        media = headers.get("Content-Type", "").partition(";")[0].strip().lower()
        events = media == "text/event-stream"
        if response.is_success and response.status_code not in (202, 204) and request.method in ("GET", "POST"):
            require(events or (request.method == "POST" and media == "application/json"),
                    "Expected an MCP response.")
        if events:
            response.encoding = "utf-8"
        response.stream = LimitedStream(response.stream, self, events=events)


def text_type(value):
    media = (value or "text/plain").partition(";")[0].strip().lower()
    return media if media.startswith("text/") or media == "application/json" else None


def stamp(resource):
    # Change detector for the displayed resource, never an access credential.
    return hashlib.sha256(json.dumps(resource, sort_keys=True).encode()).hexdigest()


async def catalog(streams, selection, connector, expected):
    async with ClientSession(*streams[:2]) as session:
        server = await session.initialize()
        external = connector["id"] != "builtin"
        if external:
            info = dict(name=server.serverInfo.name, version=server.serverInfo.version,
                        protocol=server.protocolVersion, endpoint=connector["url"])
            require(all(isinstance(v, str) and 0 < len(v) <= 600 and v.isprintable()
                        for v in info.values()), "Invalid server identity.")
            require(connector.setdefault("identity", info) == info, "MCP server changed.")
        resources, tools = [], []
        seen = set()
        if server.capabilities.resources:
            cursor = None
            for _ in range(10):
                page = await session.list_resources(cursor=cursor)
                for resource in page.resources:
                    uri = str(resource.uri)
                    mime = text_type(resource.mimeType)
                    if not mime or len(uri) > 2000:
                        continue
                    require(uri not in seen and uri.isprintable() and resource.name.isprintable(),
                            "Ambiguous resource listing.")
                    seen.add(uri)
                    item = dict(name=resource.name[:150], uri=uri, media=mime)
                    if external:
                        item["stamp"] = stamp([connector["id"], info, uri, resource.name, mime])
                    resources.append(item)
                    if len(resources) >= 500:
                        break
                cursor = page.nextCursor
                if not cursor or len(resources) >= 500:
                    break
        if selection:
            item = next((r for r in resources if r["uri"] == selection), None)
            if not item or (external and item["stamp"] != expected):
                return {}
            response = await session.read_resource(item["uri"])
            require(response.contents and all(
                str(c.uri) == selection and isinstance(getattr(c, "text", None), str)
                and text_type(c.mimeType) == item["media"] for c in response.contents),
                "Unexpected MCP content.")
            text, truncated = resource_preview([c.text for c in response.contents])
            return {"name": item["name"], "text": text, "truncated": truncated}
        if server.capabilities.tools:
            tools = [t.name[:100] for t in (await session.list_tools()).tools[:100]]
        return dict(resources=resources, tools=tools, server=server.serverInfo.name[:120])


async def browse(connector, selection="", expected=""):
    if connector["id"] != "builtin" and "identity" in connector:
        require(connector["url"] == connector["identity"].get("endpoint"), "MCP endpoint changed.")
    try:
        async with asyncio.timeout(25):
            if connector["id"] == "builtin":
                params = StdioServerParameters(command=sys.executable,
                            args=[str(Path(__file__).with_name("handbook.py"))],env={})
                async with stdio_client(params) as streams:
                    result = await catalog(streams, selection, connector, expected)
            else:
                url = endpoint(connector["url"])
                auth = {"Authorization":"Bearer "+connector["bearer"]} if connector["bearer"] else {}
                transport = ResourceTransport(url)
                async with httpx.AsyncClient(headers=auth, timeout=18, trust_env=False,
                        transport=transport, follow_redirects=False) as http:
                    async with asyncio.TaskGroup() as group:
                        guard = group.create_task(transport.stop_on_rejection())
                        try:
                            async with streamable_http_client(str(url), http_client=http) as streams:
                                result = await catalog(streams, selection, connector, expected)
                        finally:
                            guard.cancel()
                    require(not transport.rejected.is_set() and gateway.owner(gateway.current()), "Access ended.")
    except Exception:
        raise Problem("MCP read failed. Check the endpoint, server version, access and text format.") from None
    require(result and (not selection or result.get("text")), "Refresh the catalog and select a listed text resource.")
    return result


async def checklist(workflow):
    """Run only the bundled review tool. Never forward case notes to a remote server."""
    from hushcrew.core.domain import GROUPS
    require(workflow in GROUPS, "Unknown review workflow.")
    params = StdioServerParameters(command=sys.executable,
                                   args=[str(Path(__file__).with_name("handbook.py"))], env={})
    try:
        async with asyncio.timeout(20):
            async with stdio_client(params) as streams:
                async with ClientSession(*streams[:2]) as session:
                    await session.initialize()
                    result = await session.call_tool("review_checklist", {"workflow": workflow})
                    if not result.isError:
                        return result.content[0].text[:600]
    except Exception as error:
        raise Problem("Handbook unavailable. Retry or disable the checklist for this role.") from error
    raise Problem("The handbook could not supply the checklist.")

