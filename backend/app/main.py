import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.expenses import router as expenses_router
from app.api.groups import router as groups_router
from app.api.settlements import router as settlements_router

DEFAULT_ALLOWED_ORIGINS = ["http://localhost:5173", "http://localhost:3000"]

app = FastAPI(
    title="Smart Expense Splitter API",
    version="0.1.0",
    description="API-first shared expense tracker and deterministic debt simplifier",
)

# CORS configuration: Never use wildcard ["*"] with allow_credentials=True
allowed_origins_raw = os.getenv("ALLOWED_ORIGINS", "")
parsed_origins = [origin.strip() for origin in allowed_origins_raw.split(",") if origin.strip()]
origins = parsed_origins if parsed_origins else DEFAULT_ALLOWED_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(groups_router, prefix="/api/v1")
app.include_router(expenses_router, prefix="/api/v1")
app.include_router(settlements_router, prefix="/api/v1")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
