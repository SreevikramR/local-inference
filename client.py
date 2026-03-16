import asyncio
import json
import re  # Added for our fallback parser
from openai import AsyncOpenAI
from mcp import ClientSession
from mcp.client.sse import sse_client

llm = AsyncOpenAI(
    base_url="http://localhost:4000/v1", api_key="sk-my-secure-litellm-key"
)


async def main():
    print("Connecting to Time MCP Server...")

    async with sse_client(url="http://localhost:3001/sse") as (
        read_stream,
        write_stream,
    ):
        async with ClientSession(read_stream, write_stream) as mcp_session:
            await mcp_session.initialize()

            mcp_tools = await mcp_session.list_tools()
            openai_tools = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.inputSchema,
                    },
                }
                for tool in mcp_tools.tools
            ]

            messages = [
                {
                    "role": "system",
                    "content": "You are a helpful assistant. Use the tools provided to you if necessary.",
                },
                {"role": "user", "content": "What is the exact time right now?"},
            ]

            print("Asking the LLM...")
            response = await llm.chat.completions.create(
                model="my-local-model", messages=messages, tools=openai_tools
            )

            response_message = response.choices[0].message
            messages.append(response_message)
            content = response_message.content or ""

            # Scenario A: vLLM caught the tool perfectly
            if response_message.tool_calls:
                for tool_call in response_message.tool_calls:
                    print(f"LLM natively called: {tool_call.function.name}()")
                    tool_args = json.loads(tool_call.function.arguments)
                    tool_result = await mcp_session.call_tool(
                        name=tool_call.function.name, arguments=tool_args
                    )

                    result_text = tool_result.content[0].text
                    print(f"MCP Server returned: {result_text}")
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": result_text,
                        }
                    )

                print("Generating final response...")
                final_response = await llm.chat.completions.create(
                    model="my-local-model", messages=messages
                )
                print("\n--- Final Answer ---")
                print(final_response.choices[0].message.content)

            # Scenario B: The model got chatty and spilled the JSON into the text
            elif "```json" in content and '"name"' in content:
                print("\n[Fallback Parser] Caught a leaked tool call in the text!")

                # Scrape the JSON out of the markdown block
                match = re.search(r"```json\s*(\{.*?\})\s*```", content, re.DOTALL)
                if match:
                    tool_call = json.loads(match.group(1))
                    tool_name = tool_call.get("name")
                    tool_args = tool_call.get("arguments", {})

                    print(f"Executing manually: {tool_name}()")
                    tool_result = await mcp_session.call_tool(
                        name=tool_name, arguments=tool_args
                    )

                    result_text = tool_result.content[0].text
                    print(f"MCP Server returned: {result_text}")

                    # Feed the result back to the model as a user prompt to bypass strict API validation
                    messages.append(
                        {
                            "role": "user",
                            "content": f"The tool '{tool_name}' returned this data: {result_text}. Now provide the final answer to my original question.",
                        }
                    )

                    print("\nGenerating final response...")
                    final_response = await llm.chat.completions.create(
                        model="my-local-model", messages=messages
                    )
                    print("\n--- Final Answer ---")
                    print(final_response.choices[0].message.content)

            # Scenario C: The model just answered normally
            else:
                print("\n--- The LLM answered normally ---")
                print(content)


if __name__ == "__main__":
    asyncio.run(main())
