"""POST /scan, POST /redact and GET /health.

There is no login. Run it on a private network or behind something that adds one.
"""

import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from veilo import __version__
from veilo.api.limits import BodyLimit, RateLimit
from veilo.engine import VeiloEngine
from veilo.models import Entity, Level
from veilo.redact import MissingSaltError, RedactMode, Redactor
from veilo.redact.files import redact_lines
from veilo.scanners.lines import scan_line


class ScanRequest(BaseModel):
    text: str
    threshold: Annotated[float | None, Field(ge=0, le=1)] = None


class ApiFinding(BaseModel):
    entity: Entity
    level: Level
    score: float
    line: int
    column: int
    end_column: int
    masked: str


class ScanResponse(BaseModel):
    findings: list[ApiFinding]
    suppressed: int


class RedactRequest(BaseModel):
    text: str
    mode: RedactMode = RedactMode.MASK


class RedactResponse(BaseModel):
    text: str
    replaced: int


def create_app(requests_per_minute: int = 60) -> FastAPI:
    app = FastAPI(
        title="Veilo",
        version=__version__,
        description="Finds and redacts Indian personal data. Not legal advice.",
    )
    app.add_middleware(BodyLimit)
    app.add_middleware(RateLimit, per_minute=requests_per_minute)
    engine = VeiloEngine()

    @app.exception_handler(RequestValidationError)
    async def explain(request: Request, error: RequestValidationError) -> JSONResponse:
        """FastAPI normally repeats the submitted input, which here may be personal data."""
        problems = [
            {"field": ".".join(map(str, e["loc"])), "type": e["type"]} for e in error.errors()
        ]
        return JSONResponse({"detail": problems}, status_code=422)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.post("/scan")
    def scan(body: ScanRequest) -> ScanResponse:
        chosen = engine
        if body.threshold is not None:
            chosen = VeiloEngine(engine.config.model_copy(update={"threshold": body.threshold}))
        findings: list[ApiFinding] = []
        suppressed = 0
        for number, line in enumerate(body.text.split("\n"), start=1):
            found, hidden = scan_line(chosen, line, "", number)
            findings += [ApiFinding(**f.model_dump(exclude={"path"}), level=f.level) for f in found]
            suppressed += hidden
        return ScanResponse(findings=findings, suppressed=suppressed)

    @app.post("/redact")
    def redact(body: RedactRequest) -> RedactResponse:
        try:
            redactor = Redactor(engine, body.mode)
        except MissingSaltError as error:
            raise HTTPException(
                503, "This server has no VEILO_SALT, so only mask works."
            ) from error
        text, replaced = redact_lines(redactor, body.text)
        return RedactResponse(text=text, replaced=replaced)

    return app


app = create_app(int(os.environ.get("VEILO_REQUESTS_PER_MINUTE", "60")))
