from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator
from app.integrations.research import find_sources

router = APIRouter()


class ResearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)

    @field_validator("query")
    @classmethod
    def trim_query(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Query must contain at least two non-space characters")
        return value


@router.post("/search")
async def research_search(request: ResearchRequest):
    results, notes = await find_sources(request.query)
    return {"configured": True, "results": [{**item, "content": item["snippet"]} for item in results], "message": " ".join(notes)}
