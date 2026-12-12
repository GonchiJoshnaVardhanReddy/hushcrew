"""User-driven MCP discovery and text resource import, without model-initiated calls."""
import asyncio
import ipaddress
from pathlib import Path
import socket
import sys

import httpx
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

from domain import Problem, require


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
    async def handle_async_request(self, request):
        url = endpoint(str(request.url))
        if url.host != "127.0.0.1":
            info = await asyncio.get_running_loop().getaddrinfo(url.host,url.port or 443,type=socket.SOCK_STREAM)
            addresses = [ipaddress.ip_address(hit[4][0]) for hit in info]
            require(addresses and all(ip.is_global and not ip.is_multicast for ip in addresses),
                    "Use a public HTTPS host or the explicit local loopback address.")
            request.extensions["sni_hostname"] = url.raw_host.decode("ascii")
            request.url = url.copy_with(host=str(addresses[0]))
        return await super().handle_async_request(request)


async def catalog(streams, selection):
    async with ClientSession(*streams[:2]) as session:
        server = await session.initialize()
        resources, tools = [], []
        if server.capabilities.resources:
            cursor = None
            for _ in range(10):
                page = await session.list_resources(cursor=cursor)
                resources.extend({"name":r.name[:150],"uri":str(r.uri)} for r in page.resources)
                cursor = page.nextCursor
                if not cursor:
                    break
        if selection:
            item = next((r for r in resources if r["uri"]==selection), None)
            if item:
                response = await session.read_resource(item["uri"])
                body = "\n".join(c.text for c in response.contents if hasattr(c,"text"))
                return {"name":item["name"],"text":body[:12000],"truncated":len(body)>12000}
            return {}
        if server.capabilities.tools:
            tools = [t.name[:100] for t in (await session.list_tools()).tools]
        return dict(resources=resources[:500], tools=tools[:100], server=server.serverInfo.name[:120])


async def browse(connector, selection=""):
    try:
        async with asyncio.timeout(25):
            if connector["id"] == "builtin":
                params = StdioServerParameters(command=sys.executable,
                            args=[str(Path(__file__).with_name("handbook.py"))],env={})
                async with stdio_client(params) as streams:
                    result = await catalog(streams,selection)
            else:
                url = endpoint(connector["url"])
                auth = {"Authorization":"Bearer "+connector["bearer"]} if connector["bearer"] else {}
                async with httpx.AsyncClient(headers=auth,timeout=18,trust_env=False,
                        transport=ResourceTransport(),follow_redirects=False) as http:
                    async with streamable_http_client(str(url), http_client=http) as streams:
                        result = await catalog(streams,selection)
    except Exception:
        raise Problem("Couldn’t connect. Check the Streamable HTTP address, server and bearer access.")
    require(result and (not selection or result.get("text")), "Select a listed, readable text resource.")
    return result



async def checklist(workflow):
    """Run only the bundled review tool. Never forward case notes to a remote server."""
    from domain import GROUPS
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

