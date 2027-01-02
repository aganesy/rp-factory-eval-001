import unittest

import monitor

REPO = "example/project"
STAMP = "2026-01-01T00:00:00Z"
URL = f"https://api.github.com/repos/{REPO}"


class GitHub:
    """Serve one comment the way the REST API does."""

    repo, me = REPO, "operator"

    def __init__(self, login, uid=1, kind="User", **fields):
        self.comment = dict(id=7, body="text", updated_at=STAMP, issue_url=f"{URL}/issues/3",
                            user=dict(login=login, id=uid, type=kind), **fields)

    def get(self, number):
        return dict(number=number)

    def api(self, path):
        assert path == "/issues/comments/7", path
        return self.comment

    def read(self, number=3, key=None, bots=()):
        key = key or monitor.event_key(number, "comment", self.comment, STAMP)
        return monitor.feedback(self, number, "comment", 7, key, bots)


class FeedbackFilter(unittest.TestCase):
    def refused(self, github, **options):
        with self.assertRaisesRegex(ValueError, "outside the approved scope"):
            github.read(**options)

    def test_operator_comment_is_returned(self):
        self.assertEqual(GitHub("operator").read()["untrusted_text"], "text")

    def test_other_people_are_refused(self):
        self.refused(GitHub("stranger"))
        # An approved ID belongs to a bot. It must not admit a person.
        self.refused(GitHub("stranger", uid=42), bots=(42,))

    def test_only_approved_bots_are_returned(self):
        bot = GitHub("reviewer[bot]", uid=42, kind="Bot")
        self.refused(bot)
        self.refused(bot, bots=(41,))
        self.assertEqual(bot.read(bots=(42,))["untrusted_text"], "text")

    def test_deleted_account_is_refused(self):
        github = GitHub("gone")
        github.comment["user"] = None
        self.refused(github)

    def test_comment_edited_after_the_scan_is_refused(self):
        github = GitHub("operator")
        key = monitor.event_key(3, "comment", github.comment, STAMP)
        github.comment["body"] = "changed"
        self.refused(github, key=key)

    def test_comment_of_another_pr_is_refused(self):
        self.refused(GitHub("operator"), number=4)
