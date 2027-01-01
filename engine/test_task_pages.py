"""The committed task reference must match the current jobs, including drafts."""
import subprocess
import sys
import unittest
from pathlib import Path

from .task_pages import FOLDER
from .tasks import TASKS


class TaskPages(unittest.TestCase):
    def test_every_task_has_a_page(self):
        self.assertEqual([key for key in TASKS if not (FOLDER / f"{key}.md").is_file()], [])

    def test_pages_are_current(self):
        # Load draft tasks in a fresh interpreter without changing the menu for other tests.
        subprocess.run([sys.executable, "-B", "-m", "engine.task_pages", "--check"],
                       cwd=Path(__file__).resolve().parents[1], check=True)


if __name__ == "__main__":
    unittest.main()
