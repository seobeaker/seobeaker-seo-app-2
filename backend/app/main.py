"""FastAPI app: JSON API under /api. DataForSEO credentials stay on the server."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import analysis
from .config import Settings, get_settings
from .dataforseo import DataForSEOClient, DataForSEOError
from .db import Database
from pydantic import BaseModel, Field

from .services import SPACELESS_LANGUAGES, KeywordRequest, MarketService, MentionsRequest, MentionsService

logging.basicConfig(level=logging.INFO)


class SearchPatch(BaseModel):
    """Rename or pin a saved check."""
    label: str | None = Field(default=None, max_length=120)
    pinned: bool | None = None


def create_app(settings: Settings | None = None, client: DataForSEOClient | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(settings.database_path)
        c = client or DataForSEOClient(settings, db)
        c.db = db
        app.state.db = db
        app.state.client = c
        app.state.markets = MarketService(settings, db, c)
        app.state.mentions = MentionsService(settings, db, c, app.state.markets)
        yield
        await c.aclose()

    app = FastAPI(title="AI Brand Visibility Tracker", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DataForSEOError)
    async def dfs_error(_: Request, exc: DataForSEOError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    @app.get("/api/health")
    async def health():
        return {
            "ok": True,
            "mock": settings.dataforseo_mock,
            "credentials_set": bool(settings.dataforseo_login and settings.dataforseo_password),
            "prompts_limit": settings.prompts_limit,
            "long_tail_min_words": settings.long_tail_min_words,
            "long_tail_min_chars": settings.long_tail_min_chars,
            "spaceless_languages": sorted(SPACELESS_LANGUAGES),
            "cache_ttl_days": settings.cache_ttl_days,
        }

    @app.get("/api/usage")
    async def usage(request: Request):
        db: Database = request.app.state.db
        return {"spent_today_usd": round(db.spend_today(), 4), "spent_total_usd": round(db.spend_total(), 4),
                "cap_usd": settings.daily_spend_cap_usd}

    @app.get("/api/markets")
    async def markets(request: Request, refresh: bool = False):
        svc: MarketService = request.app.state.markets
        if refresh:
            await svc.ensure(force=True)
        return await svc.list()

    @app.get("/api/brand-profile")
    async def brand_profile(request: Request, domain: str, language_code: str = "en"):
        d = analysis.clean_domain(domain)
        p = request.app.state.db.brand_profile(d, language_code)
        return p or {"domain": d, "brand": analysis.guess_brand(d), "aliases": [], "category_words": [], "guessed": True}

    @app.post("/api/estimate")
    async def estimate(req: MentionsRequest, request: Request):
        return await request.app.state.mentions.estimate(req)

    @app.post("/api/mentions")
    async def mentions(req: MentionsRequest, request: Request):
        return await request.app.state.mentions.run(req)

    @app.post("/api/history")
    async def history(req: MentionsRequest, request: Request):
        return await request.app.state.mentions.history(req)

    @app.post("/api/keyword-estimate")
    async def keyword_estimate(req: KeywordRequest, request: Request):
        return await request.app.state.mentions.keyword_estimate(req)

    @app.post("/api/keyword-visibility")
    async def keyword_visibility(req: KeywordRequest, request: Request):
        return await request.app.state.mentions.keyword_run(req)

    @app.get("/api/searches")
    async def searches(request: Request, q: str = "", location_code: int | None = None, kind: str = "",
                       pinned: bool = False):
        return request.app.state.db.list_searches(q.strip(), location_code, kind=kind, pinned_only=pinned)

    @app.patch("/api/searches/{search_id}")
    async def patch_search(search_id: int, body: SearchPatch, request: Request):
        db: Database = request.app.state.db
        if not db.get_search(search_id):
            raise HTTPException(404, "Saved search not found.")
        label = body.label.strip() if body.label is not None else None
        db.update_search(search_id, label=label or None, pinned=body.pinned)
        return {"ok": True}

    @app.get("/api/searches/{search_id}")
    async def get_search(search_id: int, request: Request):
        s = request.app.state.db.get_search(search_id)
        if not s:
            raise HTTPException(404, "Saved search not found.")
        return {"id": s["id"], "kind": s["kind"], "label": s["label"], "pinned": s["pinned"],
                "created_at": s["created_at"], "params": s["params"], **s["result"], "cost": 0.0,
                "cached": True, "saved_cost": s["result"].get("cost", 0)}

    @app.delete("/api/searches/{search_id}")
    async def delete_search(search_id: int, request: Request):
        request.app.state.db.delete_search(search_id)
        return {"ok": True}

    @app.get("/api/searches/{search_id}/compare/{other_id}")
    async def compare(search_id: int, other_id: int, request: Request):
        return request.app.state.mentions.compare(search_id, other_id)

    return app


app = create_app()
