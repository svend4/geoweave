"""Command-line entry point for GeoWeave."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from .manifest import load_fragment_manifest
from .project import EvidenceAtlas


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def command_demo(args: argparse.Namespace) -> int:
    atlas = EvidenceAtlas.demo()
    output = Path(args.output).resolve()
    _write_json(output / "scene.json", atlas.scene_payload())
    _write_json(output / "assembly.json", atlas.assembly_payload())
    _write_json(output / "history.json", atlas.history_payload())
    print(f"GeoWeave demo written to {output}")
    print(
        f"revision={atlas.scene_payload()['revision']} "
        f"features={len(atlas.scene_payload()['features'])} "
        f"hypotheses={len(atlas.hypotheses)}"
    )
    return 0


def command_assemble(args: argparse.Namespace) -> int:
    scene_id, crs, fragments = load_fragment_manifest(args.input)
    atlas = EvidenceAtlas(fragments, scene_id=scene_id, crs=crs)
    output = Path(args.output).resolve()
    _write_json(output / "scene.json", atlas.scene_payload())
    _write_json(output / "assembly.json", atlas.assembly_payload())
    _write_json(output / "history.json", atlas.history_payload())
    print(f"GeoWeave assembly written to {output}")
    return 0


def command_verify(_args: argparse.Namespace) -> int:
    atlas = EvidenceAtlas.demo()
    history = atlas.history_payload()
    assembly = atlas.assembly_payload()
    print(
        json.dumps(
            {
                "replay_verified": history["replay_verified"],
                "revision": history["current_revision"],
                "verification": assembly["verification"],
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if history["replay_verified"] else 1


def command_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit(
            "The HTTP server requires uvicorn. Install the project with "
            "`python -m pip install -e .`."
        ) from exc
    uvicorn.run(
        "geoweave.api:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="geoweave",
        description="Build and inspect a versioned map of evidence.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo = subparsers.add_parser(
        "demo", help="assemble the deterministic demo dataset"
    )
    demo.add_argument(
        "--output",
        default="examples/demo-output",
        help="directory for scene, assembly, and history JSON",
    )
    demo.set_defaults(handler=command_demo)

    assemble = subparsers.add_parser(
        "assemble", help="assemble fragments from a JSON manifest"
    )
    assemble.add_argument("input", help="path to a fragment manifest")
    assemble.add_argument(
        "--output",
        default="geoweave-output",
        help="directory for scene, assembly, and history JSON",
    )
    assemble.set_defaults(handler=command_assemble)

    verify = subparsers.add_parser(
        "verify", help="verify assembly and exact delta replay"
    )
    verify.set_defaults(handler=command_verify)

    serve = subparsers.add_parser(
        "serve", help="serve the API and evidence-map viewer"
    )
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.set_defaults(handler=command_serve)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.handler(args))


__all__ = ["build_parser", "main"]

