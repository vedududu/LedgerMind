"""Play the assistant: start our MCP server, ask which tools it has, and use both.

Run it:  python -m scripts.try_mcp      (uses the real AI: about 3 Groq calls)
"""

import asyncio
import sys

from mcp import Client, StdioServerParameters

SERVER = StdioServerParameters(command=sys.executable, args=["-m", "src.product.mcp_server"])


async def main():
    async with Client(SERVER) as assistant:
        print("The tools I can use:")
        for tool in (await assistant.list_tools()).tools:
            print(f"   {tool.name}: {tool.description}")

        for tool, question in [("ask_database", "How many gold cards are there?"),
                               ("ask_policies", "How long do I have to dispute a card payment?")]:
            result = await assistant.call_tool(tool, {"question": question})
            print(f"\nI used {tool}:\n{result.content[0].text}")


asyncio.run(main())
