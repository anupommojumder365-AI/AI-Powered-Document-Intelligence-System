"""Vercel service rewrites retain /api; mount the existing API rather than duplicating it."""
from fastapi import FastAPI
from .api import app as api,lifespan
app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.mount('/api',api)
