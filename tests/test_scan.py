import unittest

import monitor

REPO = "example/project"
URL = f"https://api.github.com/repos/{REPO}"
STAMP = "2026-01-01T01:00:00Z"
SINCE, UNTIL = "2026-01-01T00:00:00Z", "2026-01-01T02:00:00Z"
OPERATOR = dict(login="operator", id=1, type="User")
STRANGER = dict(login="stranger", id=2, type="User")
BOT = dict(login="reviewer[bot]", id=42, type="Bot")


def comment(item, user, **fields):
    return dict(dict(id=item, body="text", user=user, updated_at=STAMP, issue_url=f"{URL}/issues/3"), **fields)


def inline(item, user, **fields):
    return dict(dict(id=item, body="text", user=user, updated_at=STAMP, pull_request_url=f"{URL}/pulls/3"), **fields)


def review(item, user, **fields):
    return dict(dict(id=item, body="text", state="COMMENTED", user=user, submitted_at=STAMP,
                     pull_request_url=f"{URL}/pulls/3"), **fields)


class GitHub:
    """One managed PR with comments, inline comments and reviews."""

    repo, me, base = REPO, "operator", "main"

    def __init__(self, comments=(), inlines=(), reviews=(), seen=(), author=OPERATOR, label="pr-factory"):
        self.issue = dict(number=3, pull_request={}, user=author, labels=[dict(name=label)])
        self.feeds = {"/issues": [], "/issues/comments": comments, "/pulls/comments": inlines,
                      "/pulls/3/reviews": reviews}
        self.seen = seen

    def get(self, n):
        return dict(number=n)

    def pages(self, path, **filters):
        return iter(self.feeds[path])

    def page(self, path):
        return path

    def ahead(self, suffixes):
        pass

    def notes(self, n):
        return [dict(body=f"<!-- pr-factory seen {key} -->\nDone") for key in self.seen]

    def api(self, path):
        if path == "/issues/3":
            return self.issue
        if path.startswith("/actions/runs?"):
            return dict(total_count=0, workflow_runs=[])
        feed, _, item = path.rpartition("/")
        return next(x for x in self.feeds[feed] if x["id"] == int(item))

    def scan(self, **options):
        found = monitor.scan(self, SINCE, UNTIL, **options)
        return tuple([(x["kind"], x["id"]) for x in found[name]] for name in ("events", "held"))


class Scan(unittest.TestCase):
    def feeds(self, user):
        return dict(comments=[comment(11, user)], inlines=[inline(12, user)], reviews=[review(13, user)])

    ALL = [("comment", 11), ("inline", 12), ("review", 13)]

    def reviewed(self, user, **options):
        return GitHub(**self.feeds(user)).scan(**options)

    def test_operator_reports_are_events(self):
        self.assertEqual(self.reviewed(OPERATOR), (self.ALL, []))

    def test_other_authors_are_held_without_their_text(self):
        for user in (STRANGER, BOT, None):
            with self.subTest(user=user):
                self.assertEqual(self.reviewed(user), ([], self.ALL))
        held = monitor.scan(GitHub(**self.feeds(STRANGER)), SINCE, UNTIL)["held"]
        self.assertEqual([set(x) for x in held], [{"pr", "kind", "id", "key"}] * 3)

    def test_only_the_approved_bot_becomes_an_event(self):
        self.assertEqual(self.reviewed(BOT, bot_ids=(42,)), (self.ALL, []))
        self.assertEqual(self.reviewed(STRANGER, bot_ids=(2,)), ([], self.ALL))

    def test_unmanaged_pr_is_ignored(self):
        for fields in (dict(author=STRANGER), dict(label="other")):
            with self.subTest(fields=fields):
                self.assertEqual(GitHub(**self.feeds(OPERATOR), **fields).scan(), ([], []))

    def test_helper_records_later_items_and_pending_reviews_are_ignored(self):
        github = GitHub(comments=[comment(11, OPERATOR, body="<!-- pr-factory seen x -->"),
                                  comment(12, OPERATOR, updated_at="2026-01-01T03:00:00Z"), comment(13, OPERATOR)],
                        reviews=[review(14, OPERATOR, submitted_at=None)])
        self.assertEqual(github.scan(), ([("comment", 13)], []))

    def test_handled_item_returns_only_after_an_edit(self):
        key = monitor.event_key(3, "comment", comment(11, OPERATOR), STAMP)
        self.assertEqual(GitHub(comments=[comment(11, OPERATOR)], seen=[key]).scan(), ([], []))
        self.assertEqual(GitHub(comments=[comment(11, OPERATOR, body="edited")], seen=[key]).scan(),
                         ([("comment", 11)], []))


class FeedbackKinds(unittest.TestCase):
    def read(self, kind, data):
        github = GitHub(**{dict(inline="inlines", review="reviews")[kind]: [data]})
        key = monitor.event_key(3, kind, data, data.get("updated_at") or data.get("submitted_at"))
        return monitor.feedback(github, 3, kind, data["id"], key)["untrusted_text"]

    def refused(self, kind, data):
        with self.assertRaisesRegex(ValueError, "outside the approved scope"):
            self.read(kind, data)

    def test_operator_inline_comment_and_review_are_returned(self):
        self.assertEqual(self.read("inline", inline(12, OPERATOR)), "text")
        self.assertEqual(self.read("review", review(13, OPERATOR)), "text")

    def test_strangers_are_refused(self):
        self.refused("inline", inline(12, STRANGER))
        self.refused("review", review(13, STRANGER))

    def test_item_of_another_pr_or_repository_is_refused(self):
        for url in (f"{URL}/pulls/4", f"{URL}/issues/3", "https://api.github.com/repos/other/project/pulls/3"):
            with self.subTest(url=url):
                self.refused("inline", inline(12, OPERATOR, pull_request_url=url))
                self.refused("review", review(13, OPERATOR, pull_request_url=url))

    def test_unsubmitted_review_is_refused(self):
        self.refused("review", review(13, OPERATOR, submitted_at=None, updated_at=STAMP))
