"""Builds API_DOCUMENTATION.md from the OpenAPI schema plus responses captured by the tests."""
import json
from pathlib import Path
from app.main import app

root = Path(__file__).resolve().parent.parent
spec = app.openapi()
examples = json.loads((root / "tests" / "_examples.json").read_text())
schemas = spec["components"]["schemas"]
PUBLIC = {"/", "/api/v1/health"}


def kind(s):
    if "$ref" in s:
        return s["$ref"].rsplit("/", 1)[1]
    if "enum" in s:
        return " \\| ".join(map(str, s["enum"]))
    if "const" in s:
        return str(s["const"])
    if "anyOf" in s:
        return " \\| ".join(kind(x) for x in s["anyOf"] if x.get("type") != "null")
    if s.get("type") == "array":
        return kind(s["items"]) + "[]"
    return s.get("format") or s.get("type", "any")


def fields(name):
    s = schemas[name]
    req = set(s.get("required", []))
    return ", ".join(f"`{k}{'*' if k in req else ''}`: {kind(v)}" for k, v in s.get("properties", {}).items())


def shrink(v, depth=0):
    if isinstance(v, list):
        return [shrink(v[0], depth + 1)] if v else []
    if isinstance(v, dict):
        return {k: shrink(x, depth + 1) for k, x in list(v.items())[:14]} if depth < 3 else "{…}"
    if isinstance(v, str) and len(v) > 60:
        return v[:40] + "…"
    return v


out = [(root / "scripts" / "docs_intro.md").read_text(encoding="utf-8"), "\n## Endpoint reference\n",
       "`*` = required. Errors listed per endpoint use the error envelope above.\n"]
tag = None
for path, ops in sorted(spec["paths"].items(), key=lambda kv: next(iter(kv[1].values())).get("tags", [""])[0]):
    for method, op in ops.items():
        if op.get("tags", [""])[0] != tag:
            tag = op["tags"][0]
            out.append(f"\n## {tag}\n")
        M = method.upper()
        secured = bool(op.get("security"))
        out.append(f"\n### {M} `{path}`")
        out.append(f"\n{(op.get('description') or op.get('summary', '')).strip()}")
        admin = "/admin" in path
        auth = "Admin token" if admin else ("Bearer token (optional on public-capable reads)" if secured else "Public")
        out.append(f"\n- Auth: {auth}" + ("; header `Authorization: Bearer <access_token>`" if secured else ""))
        params = [f"`{p['name']}{'*' if p.get('required') else ''}` ({p['in']}): {kind(p['schema'])}" for p in op.get("parameters", [])]
        if params:
            out.append(f"- Parameters: {', '.join(params)}")
        for ctype, c in op.get("requestBody", {}).get("content", {}).items():
            s = c["schema"]
            if "$ref" in s:
                out.append(f"- Body ({ctype}): {fields(kind(s))}")
            else:
                out.append(f"- Body ({ctype}): array of {{ {fields(kind(s['items']))} }}")
        errors = ["500"]
        if secured:
            errors = ["401", "403"] + errors
        if "{" in path:
            errors.append("404")
        if method != "get":
            errors += ["400", "409"]
        if params or op.get("requestBody"):
            errors.append("422")
        if path.startswith("/api/v1/auth") or "/files" in path or "/support" in path:
            errors.append("429")
        out.append(f"- Possible errors: {', '.join(sorted(set(errors)))}")
        ex = examples.get(f"{M} {path}")
        if ex:
            out.append(f"\n```json\n{json.dumps(shrink(ex), ensure_ascii=False)}\n```")
(root / "API_DOCUMENTATION.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print("examples", len(examples), "of", sum(len(v) for v in spec["paths"].values()))
