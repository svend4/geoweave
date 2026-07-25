"""FastAPI adapter for the GeoWeave evidence atlas."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .delta import DeltaError, scene_hash
from .models import DeltaOperation, MapDelta, ModelValidationError
from .project import EvidenceAtlas
from .serialization import to_jsonable
from .store import SceneStoreError


def _web_directory() -> Path:
    root_web = Path(__file__).resolve().parents[2] / "web"
    if not root_web.is_dir():
        raise RuntimeError(f"GeoWeave web directory was not found: {root_web}")
    return root_web


def _parse_delta(payload: dict[str, Any]) -> MapDelta:
    try:
        operations = tuple(
            DeltaOperation(
                op=item["op"],
                feature_id=item["feature_id"],
                value=item.get("value"),
            )
            for item in payload["operations"]
        )
        return MapDelta(
            delta_id=payload["delta_id"],
            base_revision=payload["base_revision"],
            new_revision=payload["new_revision"],
            author=payload.get("author", "api-user"),
            operations=operations,
            created_at=payload.get("created_at", datetime.now(timezone.utc)),
            base_hash=payload.get("base_hash"),
            new_hash=payload.get("new_hash"),
        )
    except (KeyError, TypeError) as exc:
        raise ModelValidationError(f"invalid delta payload: {exc}") from exc


def create_app(atlas: EvidenceAtlas | None = None) -> FastAPI:
    application = FastAPI(
        title="GeoWeave Evidence Atlas",
        version="0.1.0",
        description=(
            "Evidence-aware map-fragment assembly with semantic scene deltas."
        ),
    )
    application.state.atlas = atlas or EvidenceAtlas.demo()
    application.state.delta_created_at = {}

    @application.get("/api/health")
    def health() -> dict[str, Any]:
        active: EvidenceAtlas = application.state.atlas
        scene = active.store.get(active.scene_id)
        return {
            "status": "ok",
            "scene_id": scene.scene_id,
            "revision": scene.revision,
            "hash": scene_hash(scene),
            "replay_verified": active.store.verify_history(scene.scene_id).valid,
        }

    @application.get("/api/scene")
    def get_scene() -> dict[str, Any]:
        return application.state.atlas.scene_payload()

    @application.get("/api/assembly")
    def get_assembly() -> dict[str, Any]:
        return application.state.atlas.assembly_payload()

    @application.get("/api/history")
    def get_history(
        after_revision: int | None = Query(default=None, ge=0),
    ) -> dict[str, Any]:
        active: EvidenceAtlas = application.state.atlas
        payload = active.history_payload()
        if after_revision is not None:
            payload["deltas"] = [
                delta
                for delta in payload["deltas"]
                if delta["new_revision"] > after_revision
            ]
        return payload

    @application.post("/api/demo/rebuild")
    def rebuild_demo(
        payload: dict[str, Any] | None = Body(default=None),
    ) -> dict[str, Any]:
        active: EvidenceAtlas = application.state.atlas
        try:
            scene = active.rebuild(
                author=str((payload or {}).get("author", "viewer-user"))
            )
        except (DeltaError, SceneStoreError, ModelValidationError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "status": "rebuilt",
            "scene_id": scene.scene_id,
            "revision": scene.revision,
            "hash": scene_hash(scene),
            "replay_verified": active.store.verify_history(scene.scene_id).valid,
        }

    @application.post("/api/deltas")
    def post_delta(payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
        active: EvidenceAtlas = application.state.atlas
        try:
            stable_payload = dict(payload)
            delta_id = str(stable_payload.get("delta_id", ""))
            if "created_at" not in stable_payload:
                stable_payload["created_at"] = (
                    application.state.delta_created_at.setdefault(
                        delta_id, datetime.now(timezone.utc)
                    )
                )
            delta = _parse_delta(stable_payload)
            scene = active.store.apply_delta(active.scene_id, delta)
        except ModelValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except (DeltaError, SceneStoreError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {
            "status": "applied",
            "scene_id": scene.scene_id,
            "revision": scene.revision,
            "hash": scene_hash(scene),
            "delta": to_jsonable(delta),
        }

    web_directory = _web_directory()
    application.mount(
        "/assets",
        StaticFiles(directory=web_directory),
        name="assets",
    )

    @application.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(web_directory / "index.html")

    return application


app = create_app()

