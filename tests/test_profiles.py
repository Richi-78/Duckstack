import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import settings
from src.project_manager import ProjectManager


class ProfileTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(home), XDG_DATA_HOME=str(home / "other")))
        self.profile = home / ".local/share/duckstack"
        self.legacy = home / ".local/share/localstack"

    def test_new_user_has_no_projects_or_preferences(self):
        self.assertEqual(Path(settings.data_dir()), self.profile)
        self.assertEqual(settings.load(), {})
        self.assertEqual(ProjectManager.list_projects(), [])
        self.assertTrue(self.profile.is_dir())
        self.assertFalse(self.legacy.exists())

    def test_other_profiles_are_neither_imported_nor_updated(self):
        self.legacy.mkdir(parents=True)
        old = {"projects.json": '{"old": {"name": "old"}}',
               "settings.json": '{"auto_start_services": false}'}
        for name, contents in old.items():
            (self.legacy / name).write_text(contents)

        self.assertEqual(settings.load(), {})
        self.assertEqual(ProjectManager.list_projects(), [])
        self.assertEqual(list(self.profile.iterdir()), [])
        settings.save({"theme": "dark"})
        ProjectManager._save_projects({"new": {"name": "new"}})
        self.assertEqual(settings.load(), {"theme": "dark"})
        self.assertEqual(ProjectManager.list_projects(), [{"name": "new"}])
        self.assertEqual((self.profile / "projects.json").stat().st_mode & 0o777, 0o600)
        ProjectManager.delete_project("new")
        self.assertEqual(ProjectManager.list_projects(), [])
        for name, contents in old.items():
            self.assertEqual((self.legacy / name).read_text(), contents)

    def test_manual_registry_is_read_without_importing_settings(self):
        self.profile.mkdir(parents=True)
        (self.profile / "projects.json").write_text(json.dumps({"demo": {"name": "demo"}}))
        self.assertEqual(ProjectManager.list_projects(), [{"name": "demo"}])
        self.assertEqual(settings.load(), {})
