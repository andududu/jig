"""Run the exact example from Jig's help page with python -m unittest engine.test_own_brain."""
import html
import json
import os
import re
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from .brains import remote
from .run import run

HERE = Path(__file__).parent


class OwnBrainTest(unittest.TestCase):
    # Watch both JSON bodies without replacing the HTTP connection or the simulator.
    @patch.object(remote, "post", wraps=remote.post)
    @patch.object(remote, "command", wraps=remote.command)
    def test_tray_from_page(self, commands, posts):
        page = (HERE / "web" / remote.Remote.HELP).read_text()
        guide = (HERE / "OWN-BRAIN.md").read_text()
        blocks = re.findall(r'<pre><code class="language-(\w+)">(.*?)</code></pre>', page, re.S)
        examples = [(lang, html.unescape(code)) for lang, code in blocks]
        self.assertEqual(examples, re.findall(r"```(\w+)\n(.*?)```", guide, re.S))
        self.assertEqual([lang for lang, _ in examples], ["json", "json", "python"])
        (_, request), (_, reply), (_, script) = examples

        # No project directory, PYTHONPATH or installed packages available to the example.
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile("w+") as log:
            file = Path(folder) / "brain.py"
            file.write_text(script)
            args = [sys.executable, "-IS", str(file)]
            if port := os.getenv("JIG_TEST_PORT"):
                args.append(port)
            with subprocess.Popen(args, cwd=folder, stdout=subprocess.PIPE, stderr=log, text=True) as brain:
                try:
                    self.assertTrue(select.select([brain.stdout], [], [], 5)[0], "No address printed")
                    address = brain.stdout.readline().strip()
                    if not address:
                        log.seek(0)
                        self.fail(log.read() or "No address printed")
                    result = run(dict(body="panda", task="tray", brain="remote", told=dict(address=address)), False)
                finally:
                    brain.terminate()

        self.assertTrue(result["passed"], result["why"])
        self.assertEqual(posts.call_count, 66)
        self.assertEqual(commands.call_args_list[0].args[0], json.loads(reply))
        first = json.loads(posts.call_args_list[0].args[1])
        shown = json.loads(request)
        # The arm solver can differ slightly across machines.
        for field in ("hand", "joints", "yaw"):
            np.testing.assert_allclose(first.pop(field), shown.pop(field), atol=1e-9)
        self.assertEqual(first, shown)
