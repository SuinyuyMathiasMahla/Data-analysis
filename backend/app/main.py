from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (register tables)
from .config import CORS_ORIGINS
from .db import Base, engine
from .routers import analysis, auth, charts, cleaning, dataset, export, projects


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="StatLab API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, projects.router, dataset.router, cleaning.router, analysis.router, charts.router, export.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"status": "ok"}
