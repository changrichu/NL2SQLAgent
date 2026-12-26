"""NL2SQLAgent FastAPI entry point."""
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel

from . import __version__
from .agent.nl2sql_agent import NL2SQLAgent
from .audit import AuditLogger
from .config import settings
from .llm_client import LLMClient
from .memory.query_history import QueryHistory

app = FastAPI(
    title="NL2SQLAgent API",
    version=__version__,
    description="Natural-language data analysis over enterprise data sources.",
)

# Per-datasource agent cache (single-process demo; use a pool in production).
_agents: dict[str, NL2SQLAgent] = {}
_history = QueryHistory()
_audit = AuditLogger.from_settings()


def _get_agent(datasource: str) -> NL2SQLAgent:
    if datasource not in _agents:
        llm = LLMClient()
        _agents[datasource] = NL2SQLAgent(llm=llm, datasource=datasource)
    return _agents[datasource]


def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    """Optional shared-secret auth: enforced only when API_KEY is configured."""
    if settings.api_key and x_api_key != settings.api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


class QueryRequest(BaseModel):
    query: str
    datasource: str = "postgres"
    user_id: str = "default"


class QueryResponse(BaseModel):
    sql: str
    results: list
    row_count: int
    explanation: str
    chart: Optional[dict] = None


class ErrorResponse(BaseModel):
    error: str
    sql: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.post(
    "/query",
    response_model=QueryResponse,
    responses={400: {"model": ErrorResponse}},
    dependencies=[Depends(require_api_key)],
)
def query(req: QueryRequest):
    # Sync def: FastAPI runs it in a threadpool, so the blocking LLM/DB
    # calls in agent.run don't stall the event loop.
    try:
        agent = _get_agent(req.datasource)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    result = agent.run(query=req.query, user_id=req.user_id)
    _history.add(req.query, result, user_id=req.user_id)

    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])

    return QueryResponse(**result)


@app.get("/history", dependencies=[Depends(require_api_key)])
def history(
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: Optional[str] = None,
) -> List[dict]:
    if not settings.history_enabled:
        raise HTTPException(status_code=404, detail="History is disabled")
    return _history.recent(limit, offset=offset, user_id=user_id)


@app.get("/audit", dependencies=[Depends(require_api_key)])
def audit(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user_id: Optional[str] = None,
) -> List[dict]:
    """Most recent audit records (newest first); no result rows are stored."""
    return _audit.recent(limit=limit, offset=offset, user_id=user_id)
