import hmac
import logging
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Response

from racksmith.geometry import DesignError, build_manifest
from racksmith.http_limits import BodyLimit
from racksmith.schema import Manifest


LOGGER = logging.getLogger("racksmith.cad")
app = FastAPI(title="Racksmith private CAD worker", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(BodyLimit, max_bytes=1_048_576)
builder = Path(__file__).with_name("build.py").resolve()
python = os.environ.get("RACKSMITH_FREECAD_PYTHON", "/usr/bin/python3")
timeout = float(os.getenv("RACKSMITH_CAD_TIMEOUT", "50"))
concurrency = BoundedSemaphore(max(1, int(os.getenv("RACKSMITH_CAD_CONCURRENCY", "1"))))
token = os.environ.get("RACKSMITH_CAD_TOKEN", "")
names = {"fcstd": "racksmith.FCStd", "step": "racksmith.step"}


@app.get("/healthz")
def health():
    if not token or not Path(python).is_file():
        raise HTTPException(503, "CAD worker configuration is incomplete.")
    return {"status": "ok"}


@app.post("/v1/build/{format_name}")
def build(format_name: Literal["fcstd", "step"], manifest: Manifest, authorization: str = Header(default="")):
    if not token or not hmac.compare_digest(authorization, f"Bearer {token}"):
        raise HTTPException(403, "Export worker authorization failed.")
    try:
        canonical = build_manifest(manifest.config)
    except DesignError as error:
        raise HTTPException(422, str(error)) from error
    if canonical != manifest:
        raise HTTPException(422, "The parts do not match the validated configuration.")
    if not concurrency.acquire(blocking=False):
        raise HTTPException(503, "The CAD worker is busy. Try again shortly.")
    try:
        with TemporaryDirectory(prefix="racksmith-") as temporary:
            directory = Path(temporary)
            (directory / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
            environment = dict(os.environ)
            environment.pop("RACKSMITH_CAD_TOKEN", None)
            for variable in ("TEMP", "TMP", "TMPDIR"):
                environment[variable] = temporary
            environment["XDG_CONFIG_HOME"] = str(directory / "config")
            environment["XDG_CACHE_HOME"] = str(directory / "cache")
            result = subprocess.run([python, "-P", str(builder), str(directory), format_name], cwd=directory,
                                    env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                    timeout=timeout, check=False)
            artifact = directory / names[format_name]
            if result.returncode or not artifact.is_file() or not artifact.stat().st_size:
                LOGGER.error("CAD builder failed (%s): %s", result.returncode, result.stderr[-2000:].decode(errors="replace"))
                raise HTTPException(502, "FreeCAD could not generate this model.")
            return Response(artifact.read_bytes(), media_type="application/octet-stream")
    except subprocess.TimeoutExpired as error:
        raise HTTPException(504, "FreeCAD took too long to generate this model.") from error
    except OSError as error:
        LOGGER.exception("Could not start the CAD builder.")
        raise HTTPException(503, "The CAD worker cannot start FreeCAD.") from error
    finally:
        concurrency.release()
