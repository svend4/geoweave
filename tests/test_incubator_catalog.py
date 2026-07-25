"""Structural checks for the future-project incubator catalogue."""

from __future__ import annotations

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "incubator" / "catalog.json"


class IncubatorCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        cls.projects = cls.catalog["projects"]

    def test_catalog_has_unique_projects_and_known_statuses(self) -> None:
        self.assertEqual(15, len(self.projects))
        ids = [project["id"] for project in self.projects]
        self.assertEqual(len(ids), len(set(ids)))
        known_statuses = set(self.catalog["status_definition"])
        for project in self.projects:
            self.assertIn(project["status"], known_statuses)

    def test_each_project_has_a_matching_local_card(self) -> None:
        incubator = (ROOT / "incubator").resolve()
        for project in self.projects:
            project_path = (ROOT / project["path"]).resolve()
            self.assertTrue(project_path.is_relative_to(incubator))
            readme = project_path / "README.md"
            self.assertTrue(readme.is_file(), project["id"])
            text = readme.read_text(encoding="utf-8")
            self.assertIn(f"# {project['name']}", text)
            self.assertIn(project["planned_repository"], text)
            self.assertIn(f"- Status: {project['status']}", text)
            self.assertIn(
                f"- Extraction wave: {project['wave']}".casefold(),
                text.casefold(),
            )
            subprojects_path = project.get("subprojects_path")
            if subprojects_path is not None:
                details = (ROOT / subprojects_path).resolve()
                self.assertTrue(details.is_relative_to(incubator))
                self.assertTrue(details.is_file(), project["id"])

    def test_human_catalog_links_to_every_card(self) -> None:
        text = (ROOT / "incubator" / "README.md").read_text(encoding="utf-8")
        for project in self.projects:
            expected_link = f"[{project['name']}]({project['id']}/README.md)"
            self.assertIn(expected_link, text)
            row = next(
                line for line in text.splitlines() if expected_link in line
            )
            expected_metadata = (
                f"| {project['planned_repository']} | {project['wave']} |"
            )
            self.assertIn(expected_metadata.casefold(), row.casefold())


if __name__ == "__main__":
    unittest.main()
