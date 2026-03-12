"""FastAPI entry point. n8n calls these endpoints to orchestrate the IPO-Watcher analysis."""
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from api.routes import ipo_discovery, rhp_analysis, youtube_analysis, market_risk, report
from config import config

app = FastAPI(title="IPO-Watcher Analysis API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def verify_api_key(request: Request, call_next):
    # Skip auth for health check
    if request.url.path in ("/health", "/docs", "/openapi.json"):
        return await call_next(request)
    api_key = request.headers.get("X-API-Key")
    if api_key != config.API_SECRET_KEY:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return await call_next(request)


@app.get("/health")
def health():
    return {"status": "ok", "ai_provider": config.AI_PROVIDER}


app.include_router(ipo_discovery.router)
app.include_router(rhp_analysis.router)
app.include_router(youtube_analysis.router)
app.include_router(market_risk.router)
app.include_router(report.router)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.server:app", host=config.API_HOST, port=config.API_PORT, reload=True)
