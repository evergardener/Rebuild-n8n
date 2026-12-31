"""Validate a local 'docker buildx bake --print n8n runners' plan for CI."""
import json
import os
import re
import sys
import uuid
from pathlib import Path

REQUIRED = {
    "n8n": ("BUILDER_IMAGE", "RUNTIME_IMAGE"),
    "runners": ("NODE_IMAGE", "PYTHON_IMAGE", "ALPINE_IMAGE"),
}


def resolve(plan):
    """Return the build arguments and Dockerfile stages of the two targets.

    The workflow still owns its image tags, platforms, push and cache settings.
    Reject anything that would require a different build context or Dockerfile.
    """
    outputs = {}
    if not isinstance(plan, dict) or not isinstance(plan.get("target"), dict):
        raise ValueError("Bake plan has no target map")
    targets = plan["target"]
    for name, required in REQUIRED.items():
        target = targets.get(name)
        if not isinstance(target, dict):
            raise ValueError(f"Missing Bake target: {name}")
        if target.get("context", ".") != ".":
            raise ValueError(f"{name}: unsupported build context")
        if target.get("dockerfile") != f"docker/images/{name}/Dockerfile":
            raise ValueError(f"{name}: unexpected Dockerfile")
        if target.get("contexts"):
            raise ValueError(f"{name}: named build contexts are not supported")
        args = target.get("args")
        if not isinstance(args, dict):
            raise ValueError(f"{name}: missing build args")
        # Required base image values must be explicit image refs, not local
        # target aliases such as "runtime-base" or blank values.
        for key in required:
            value = args.get(key)
            if not isinstance(value, str) or not re.fullmatch(r"[^\s]+(?::[^\s]+|@sha256:[0-9a-f]{64})", value) or value.startswith("target:"):
                raise ValueError(f"{name}: invalid or missing {key}")
        # Newer n8n uses upstream patched Node, not the stock runner builder.
        # Do not replace or infer the builder pin here.
        if name == "n8n" and args.get("ENABLE_POINTER_COMPRESSION", "false") not in ("true", "false"):
            raise ValueError("n8n: invalid ENABLE_POINTER_COMPRESSION")
        for key, value in args.items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or not isinstance(value, str) or "\n" in value or "\r" in value:
                raise ValueError(f"{name}: invalid build arg {key}")
        stage = target.get("target", "")
        if not isinstance(stage, str) or (stage and not re.fullmatch(r"[A-Za-z0-9_.-]+", stage)):
            raise ValueError(f"{name}: invalid Dockerfile target")
        outputs[f"{name}_target"] = stage
        # Forward all resolved args, including inherited values and new args
        # such as UV_VERSION/PYTHON_ALPINE_UPGRADES.
        outputs[f"{name}_build_args"] = "\n".join(f"{key}={value}" for key, value in sorted(args.items()))
    return outputs


def write_outputs(outputs, stream):
    for key, value in outputs.items():
        delimiter = f"bake_{uuid.uuid4().hex}"
        stream.write(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")


def main():
    try:
        outputs = resolve(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    except (IndexError, OSError, ValueError) as exc:
        sys.exit(f"Invalid upstream Bake plan: {exc}")
    # Do not write partial outputs if either target is invalid.
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        write_outputs(outputs, stream)
    print("Resolved n8n and runners build args and Dockerfile targets.")


if __name__ == "__main__":
    main()
