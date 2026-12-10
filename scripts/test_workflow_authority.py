"""Check the owner-approved release/announcement authority in shared workflows."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'playbook'


class WorkflowAuthorityTest(unittest.TestCase):
    def test_shared_workflows_defer_to_one_authority(self):
        rules = (ROOT / 'rules/standing-rules.md').read_text().lower()
        self.assertIn('ask before discord posts', rules)
        self.assertIn('untitled anime card game', rules)
        for name in ('04-weekly-update-and-liveops.md', '06-discord.md', '10-update-cadence.md', '11-release-packaging.md'):
            workflow = (ROOT / 'workflows' / name).read_text().lower()
            self.assertIn('rules/standing-rules.md', workflow, name)
            self.assertNotIn('standing yes to publish tested updates;', workflow, name)
            self.assertNotIn('no exception: a patch that shipped without a post is unfinished', workflow, name)
        discord = (ROOT / 'workflows/06-discord.md').read_text().lower()
        self.assertIn('approval before posting', discord)

    def test_research_follows_owner_references(self):
        skill = (ROOT.parent / 'skills/openro-quality/watch-and-map/SKILL.md').read_text().lower()
        self.assertIn("owner's game-specific reference", skill)
        self.assertNotIn('never copy peer game names', skill)

    def test_openro_integration_is_current_and_parked_history_is_labeled(self):
        guide = (ROOT / 'PLAYBOOK.md').read_text().lower()
        history = (ROOT / 'PARKED.md').read_text().lower()
        self.assertNotIn('those belong to the parked open-ro app', guide)
        self.assertIn('historical', history)
        self.assertIn('2026-12-10', history)

if __name__ == '__main__':
    unittest.main()
