import io
import unittest

from scripts.resolve_bake import resolve, write_outputs


def plan():
    return {"target": {
        "n8n": {"context": ".", "dockerfile": "docker/images/n8n/Dockerfile",
                "args": {"BUILDER_IMAGE": "n8nio/node-patched:26-dev",
                         "RUNTIME_IMAGE": "n8nio/base:26",
                         "ENABLE_POINTER_COMPRESSION": "false"}},
        "runners": {"context": ".", "dockerfile": "docker/images/runners/Dockerfile",
                    "target": "alpine",
                    "args": {"NODE_IMAGE": "node:26-alpine", "PYTHON_IMAGE": "python:3.15-alpine",
                             "ALPINE_IMAGE": "alpine:3.25", "UV_VERSION": "0.13.15",
                             "PYTHON_ALPINE_UPGRADES": "pkg>=1 pkg2>=2"}},
    }}


class ResolveBakeTests(unittest.TestCase):
    def test_all_args_and_stages(self):
        outputs = resolve(plan())
        self.assertEqual(outputs["runners_target"], "alpine")
        self.assertEqual(outputs["n8n_target"], "")
        self.assertIn("BUILDER_IMAGE=n8nio/node-patched:26-dev", outputs["n8n_build_args"])
        self.assertIn("RUNTIME_IMAGE=n8nio/base:26", outputs["n8n_build_args"])
        self.assertIn("UV_VERSION=0.13.15", outputs["runners_build_args"])
        self.assertIn("PYTHON_ALPINE_UPGRADES=pkg>=1 pkg2>=2", outputs["runners_build_args"])

    def test_legacy_no_stage_or_optional_args(self):
        data = plan()
        del data["target"]["runners"]["target"]
        del data["target"]["runners"]["args"]["UV_VERSION"]
        del data["target"]["runners"]["args"]["PYTHON_ALPINE_UPGRADES"]
        self.assertEqual(resolve(data)["runners_target"], "")

    def test_missing_or_local_base(self):
        for invalid in (None, "", "runtime-base", "target:base"):
            with self.subTest(invalid=invalid):
                data = plan()
                data["target"]["n8n"]["args"]["RUNTIME_IMAGE"] = invalid
                with self.assertRaises(ValueError):
                    resolve(data)

    def test_missing_target(self):
        data = plan()
        del data["target"]["runners"]
        with self.assertRaises(ValueError):
            resolve(data)

    def test_invalid_context_file_and_stage(self):
        for field, value in (("contexts", {"runtime-base": "target:base"}),
                             ("context", ".."), ("dockerfile", "Otherfile"),
                             ("target", "invalid\noutput")):
            with self.subTest(field=field):
                data = plan()
                data["target"]["runners"][field] = value
                with self.assertRaises(ValueError):
                    resolve(data)

    def test_invalid_arg(self):
        data = plan()
        data["target"]["runners"]["args"]["BAD"] = "bad\nline"
        with self.assertRaises(ValueError):
            resolve(data)

    def test_output_roundtrip(self):
        outputs = resolve(plan())
        stream = io.StringIO()
        write_outputs(outputs, stream)
        lines = iter(stream.getvalue().splitlines())
        parsed = {}
        for line in lines:
            key, delimiter = line.split("<<", 1)
            values = []
            for value in lines:
                if value == delimiter:
                    break
                values.append(value)
            parsed[key] = "\n".join(values)
        self.assertEqual(parsed, outputs)


if __name__ == "__main__":
    unittest.main()
