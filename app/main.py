"""FastAPI app. Full audit endpoint is implemented in milestone 4."""

from fastapi import FastAPI

from app.models import HealthResponse

app = FastAPI(title="AI Marketing Intelligence Assistant")


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", service="seo-auditor", llm_configured=False)
