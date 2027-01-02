import unittest
from urllib.parse import parse_qs, urlsplit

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
        self.seen, self.history = seen, []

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
        if path.startswith("/issues?"):
            self.query = {k: v[0] for k, v in parse_qs(urlsplit(path).query).items()}
            return self.history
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


class Window(unittest.TestCase):
    """Reviews show up only on PRs that changed, unless a sweep reads the history page by page."""

    def setUp(self):
        self.github = GitHub(reviews=[review(13, OPERATOR)])

    def test_review_of_a_changed_pr_is_found(self):
        self.assertEqual(self.github.scan(), ([], []))
        self.github.feeds["/issues"] = [self.github.issue]
        self.assertEqual(self.github.scan(), ([("review", 13)], []))

    def test_changed_issue_or_foreign_pr_is_not_read(self):
        issue = {k: v for k, v in self.github.issue.items() if k != "pull_request"}
        for found in (issue, dict(self.github.issue, user=STRANGER)):
            with self.subTest(found=found):
                self.github.feeds["/issues"] = self.github.history = [found]
                self.assertEqual(self.github.scan(sweep=1), ([], []))

    def test_sweep_reads_one_page_of_the_history(self):
        self.github.history = [self.github.issue]
        self.assertEqual(self.github.scan(sweep=2), ([("review", 13)], []))
        # Ascending creation order keeps the pages stable between two scans.
        self.assertEqual({k: self.github.query[k] for k in ("state", "sort", "direction", "page")},
                         dict(state="all", sort="created", direction="asc", page="2"))

    def test_sweep_continues_until_a_page_is_not_full(self):
        for size, following in ((100, 3), (99, None)):
            with self.subTest(size=size):
                self.github.history = [dict(self.github.issue, user=STRANGER)] * size
                self.assertEqual(monitor.scan(self.github, SINCE, UNTIL, sweep=2)["next_sweep_page"], following)

    def test_invalid_window_or_page_is_refused(self):
        for since, until, sweep in ((UNTIL, SINCE, False), (SINCE, "2999-01-01T00:00:00Z", False), (SINCE, UNTIL, 0),
                                    (SINCE, UNTIL, -1)):
            with self.subTest(since=since, until=until, sweep=sweep), self.assertRaises(ValueError):
                monitor.scan(self.github, since, until, sweep=sweep)

    def test_items_up_to_the_end_of_the_window_count(self):
        later = dict(updated_at="2026-01-01T02:00:01Z")
        github = GitHub(comments=[comment(11, OPERATOR, updated_at=UNTIL), comment(12, OPERATOR, **later)],
                        reviews=[review(13, OPERATOR, submitted_at=UNTIL), review(14, OPERATOR, **later)])
        self.assertEqual(github.scan(), ([("comment", 11), ("review", 13)], []))

    def test_item_read_twice_is_reported_once(self):
        # A page can shift while it is read.
        self.assertEqual(GitHub(comments=[comment(11, OPERATOR)] * 2).scan(), ([("comment", 11)], []))

    def test_imitated_helper_record_is_held(self):
        github = GitHub(comments=[comment(11, STRANGER, body="<!-- pr-factory seen x -->")])
        self.assertEqual(github.scan(), ([], [("comment", 11)]))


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

    def test_answer_with_another_id_or_without_a_time_is_refused(self):
        for changed in (dict(id=99), dict(updated_at=None)):
            with self.subTest(changed=changed):
                github = GitHub(inlines=[inline(12, OPERATOR)])
                data = inline(12, OPERATOR, **changed)
                github.api = lambda path: data
                with self.assertRaisesRegex(ValueError, "outside the approved scope"):
                    monitor.feedback(github, 3, "inline", 12, monitor.event_key(3, "inline", data, data["updated_at"]))

    def test_unsubmitted_review_is_refused(self):
        self.refused("review", review(13, OPERATOR, submitted_at=None, updated_at=STAMP))
