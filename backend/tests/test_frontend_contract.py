"""Run the production JS search controller and the FastAPI routes in separate runtimes."""

import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.services import cocktail_service as provider


class SearchContractTests(unittest.TestCase):
    def test_vue_search_module_and_fastapi_contract(self):
        node = os.environ.get("SIPWISE_NODE") or shutil.which("node")
        if not node:
            self.skipTest("Node.js required for the JS/Python integration test")
        script = (
            Path(__file__).resolve().parents[2] / "frontend/tests/search-contract.mjs"
        )

        def answer(url, timeout):
            params = parse_qs(urlparse(url).query)
            if params.get("i") == ["Failure"]:
                raise TimeoutError()
            drinks = (
                None
                if "s" in params
                else [
                    {
                        "idDrink": "11003",
                        "strDrink": "Negroni",
                        "strDrinkThumb": "https://example.test/gin.jpg",
                    }
                ]
            )
            if "a" in params:
                drinks = [{"idDrink": "200", "strDrink": "Lime water"}]
            return io.BytesIO(json.dumps({"drinks": drinks}).encode())

        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(database, "DATABASE_PATH", Path(temp) / "contract.db"),
            patch.object(provider, "urlopen", side_effect=answer),
            TestClient(app) as client,
            subprocess.Popen(
                [node, str(script)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            ) as frontend,
        ):
            try:
                for line in frontend.stdout:
                    request = json.loads(line)
                    r = client.get(
                        "/api/v1" + request["path"], params=request["params"]
                    )
                    frontend.stdin.write(
                        json.dumps({"status": r.status_code, "data": r.json()}) + "\n"
                    )
                    frontend.stdin.flush()
                self.assertEqual(frontend.wait(timeout=5), 0, frontend.stderr.read())
            finally:
                if frontend.poll() is None:
                    frontend.kill()
