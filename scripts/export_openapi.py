"""导出 4 个接口的 OpenAPI 片段到 docs/openapi_snippet.json（交付物 D4）。

用法：python -m scripts.export_openapi
"""
import json
import pathlib

from app.main import app

PREFIX = "/api/admin/enterprise-change-requests"


def main() -> None:
    spec = app.openapi()
    paths = {k: v for k, v in spec["paths"].items() if k.startswith(PREFIX)}
    if len(paths) != 4:
        raise SystemExit(f"expected 4 admin paths, got {len(paths)}: {sorted(paths)}")

    referenced: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "$ref" and isinstance(value, str):
                    referenced.add(value.rsplit("/", 1)[-1])
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(paths)
    schemas = spec.get("components", {}).get("schemas", {})
    snippet = {
        "openapi": spec["openapi"],
        "info": spec["info"],
        "servers": [{"url": "/", "description": "部署后由网关提供真实地址"}],
        "paths": paths,
        "components": {"schemas": {k: v for k, v in schemas.items() if k in referenced}},
    }
    out = pathlib.Path(__file__).resolve().parent.parent / "docs" / "openapi_snippet.json"
    out.write_text(json.dumps(snippet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"OPENAPI SNIPPET OK: {len(paths)} paths, "
        f"{len(snippet['components']['schemas'])} schemas -> {out.name}"
    )


if __name__ == "__main__":
    main()
