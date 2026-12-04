from app.integrations.ai.tavily_adapter import tavily_adapter


async def search_topic(query: str, include_images: bool = False) -> dict:
    return await tavily_adapter.search(query, include_images=include_images)
