import os
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from .exports import csv_document
from .geometry import PRESETS, DesignError, build_manifest, fit_workbench
from .http_limits import BodyLimit, ExportRateLimit
from .materials import build_materials
from .pdf import plan_pdf
from .schema import Config, Manifest

app = FastAPI(title="Racksmith API", version="1.0")
app.add_middleware(BodyLimit, max_bytes=32768)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv(
        "RACKSMITH_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",") if origin.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

rate_limit = ExportRateLimit(max(1, int(os.getenv("RACKSMITH_CAD_RATE", "5"))))


def design(config: Config) -> Manifest:
    try:
        return build_manifest(config)
    except DesignError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/v1/presets")
def presets():
    return PRESETS


@app.post("/v1/design", response_model=Manifest)
def plan(config: Config):
    return design(config)


@app.post("/v1/workbench-fit", response_model=Manifest)
def workbench_fit(config: Config, lower: bool = False):
    try:
        return fit_workbench(config, lower=lower)
    except DesignError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/v1/materials")
def materials(config: Config):
    return build_materials(design(config))


def attachment(data, filename, content_type):
    return Response(data, media_type=content_type, headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    })


@app.post("/v1/export/{kind}")
def export(kind: Literal["cut-list", "shopping", "lumber", "plywood", "plans"], config: Config):
    manifest = design(config)
    materials = build_materials(manifest)
    if kind == "plans":
        return attachment(plan_pdf(manifest, materials), "racksmith-construction-plans.pdf", "application/pdf")
    return attachment("\ufeff" + csv_document(kind, materials), f"racksmith-{kind}.csv", "text/csv")


@app.post("/v1/cad/{format_name}")
async def cad(format_name: Literal["fcstd", "step"], config: Config, request: Request):
    hostport = os.getenv("RACKSMITH_CAD_HOSTPORT")
    worker = os.getenv("RACKSMITH_CAD_URL") or (f"http://{hostport}" if hostport else None)
    token = os.getenv("RACKSMITH_CAD_TOKEN")
    if not worker or not token:
        raise HTTPException(503, "CAD export is unavailable. The preview and other build plans are available.")
    manifest = design(config)
    if not rate_limit.allow(request.client.host if request.client else "unknown"):
        raise HTTPException(429, "Too many CAD requests. Wait a minute before trying again.", headers={"Retry-After": "60"})
    try:
        async with httpx.AsyncClient(timeout=float(os.getenv("RACKSMITH_CAD_REQUEST_TIMEOUT", "60")), trust_env=False) as client:
            result = await client.post(f"{worker.rstrip('/')}/v1/build/{format_name}",
                                       json=manifest.model_dump(mode="json"),
                                       headers={"Authorization": f"Bearer {token}"})
    except httpx.TimeoutException as error:
        raise HTTPException(504, "The CAD export timed out. Try again shortly.") from error
    except httpx.RequestError as error:
        raise HTTPException(503, "The CAD export worker is offline. Try again later.") from error
    if result.status_code != 200:
        messages = {503: "The CAD worker is unavailable or busy. Try again shortly.",
                    504: "The CAD export timed out. Try again shortly."}
        raise HTTPException(result.status_code if result.status_code in messages else 502,
                            messages.get(result.status_code, "The CAD worker could not export this design."))
    extension = "FCStd" if format_name == "fcstd" else "step"
    return attachment(result.content, f"racksmith.{extension}", "application/octet-stream")
