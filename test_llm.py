import os
import asyncio
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

async def main():
    api_key = os.getenv("OPENROUTER_API_KEY")
    model = os.getenv("OPENROUTER_MODEL", "openrouter/free")

    print("MODEL:", model)
    print("KEY:", "SET" if api_key else "NOT SET")

    client = AsyncOpenAI(
        api_key=api_key,
        base_url="https://openrouter.ai/api/v1",
    )

    response = await client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": "Explain in two sentences why choosing the right visual matters in data storytelling.",
            }
        ],
        temperature=0.2,
        max_tokens=300,
    )

    print("CHOICES:", len(response.choices))

    if response.choices:
        choice = response.choices[0]
        print("FINISH:", choice.finish_reason)
        print("CONTENT:", repr(choice.message.content))

asyncio.run(main())