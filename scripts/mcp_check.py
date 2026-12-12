import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    for name in ("brain", "studio"):
        params = StdioServerParameters(command=sys.executable, args=["scripts/" + name + "_mcp.py"])
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
            await client.initialize()
            print(name, [t.name for t in (await client.list_tools()).tools])
            if name == "brain":
                ret = await client.call_tool("search_knowledge", {"question": "edit footer", "limit": 1})
                assert not ret.is_error
                print(ret.content[0].text[:155])


asyncio.run(main())
