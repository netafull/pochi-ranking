import unittest
from datetime import datetime, timedelta, timezone

from ranking import JST, RankingService, aggregate, normalize_path, report_period

RX = r"^/items/[^/?#]+(\.html)?(/|[?#].*)?$"


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def make(rows, clock=None, sites=None):
    calls = []

    def fetcher(pid, rx):
        calls.append((pid, rx))
        if isinstance(rows, Exception):
            raise rows
        return rows

    sites = sites or {"conbini": {"property_id": "1", "path_regex": RX, "size": 2}}
    svc = RankingService(sites, fetcher, clock or Clock(datetime(2026, 12, 9, 10, 0, tzinfo=JST)))
    return svc, calls


class NormalizeTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_path("/items/a-1.html?x=1"), "/items/a-1.html")
        self.assertEqual(normalize_path("/items/a-1.html#top"), "/items/a-1.html")
        self.assertEqual(normalize_path("/items/a-1/"), "/items/a-1.html")
        self.assertEqual(normalize_path("/items/a-1"), "/items/a-1.html")

    def test_aggregate_merges_and_orders(self):
        rows = [
            ("/items/b-2.html", 5), ("/items/a-1.html?utm=x", 3), ("/items/a-1.html", 2),
            ("/items/a-1/", 1), ("/items/c-3.html", 6), ("/", 100), ("/chains/x.html", 50),
            ("/items/", 9),
        ]
        # a-1 = 6, c-3 = 6, b-2 = 5 。同数はパス昇順。
        self.assertEqual(aggregate(rows, RX), ["/items/a-1.html", "/items/c-3.html", "/items/b-2.html"])


class ServiceTest(unittest.TestCase):
    ROWS = [("/items/a-1.html", 9), ("/items/b-2.html", 5), ("/items/c-3.html", 1)]

    def test_ok_size_rank_period(self):
        svc, _ = make(self.ROWS)
        status, body, headers = svc.get("conbini")
        self.assertEqual(status, 200)
        self.assertEqual(body["version"], 1)
        self.assertEqual(body["site"], "conbini")
        self.assertEqual(body["period"], {"start": "2026-12-02", "end": "2026-12-08"})
        self.assertEqual(body["items"], [{"rank": 1, "path": "/items/a-1.html"}, {"rank": 2, "path": "/items/b-2.html"}])
        self.assertTrue(body["generated_at"].endswith("+09:00"))
        self.assertEqual(headers["Cache-Control"], "public, max-age=3600")

    def test_no_view_counts_in_response(self):
        svc, _ = make(self.ROWS)
        _, body, _ = svc.get("conbini")
        for item in body["items"]:
            self.assertEqual(set(item), {"rank", "path"})
        text = repr(body)
        for word in ("views", "count", "screenPageViews"):
            self.assertNotIn(word, text)

    def test_unknown_key_404(self):
        svc, calls = make(self.ROWS)
        self.assertEqual(svc.get("nope")[0], 404)
        self.assertEqual(calls, [])

    def test_ga4_failure_503_no_leak(self):
        svc, _ = make(RuntimeError("secret-credential-detail"))
        status, body, _ = svc.get("conbini")
        self.assertEqual(status, 503)
        self.assertNotIn("secret", repr(body))

    def test_failure_not_cached(self):
        svc, calls = make(RuntimeError("x"))
        svc.get("conbini")
        svc.get("conbini")
        self.assertEqual(len(calls), 2)

    def test_cache_until_date_changes(self):
        clock = Clock(datetime(2026, 12, 9, 0, 5, tzinfo=JST))
        svc, calls = make(self.ROWS, clock)
        svc.get("conbini")
        clock.t = datetime(2026, 12, 9, 23, 59, tzinfo=JST)
        svc.get("conbini")
        self.assertEqual(len(calls), 1)
        clock.t = datetime(2026, 12, 10, 0, 1, tzinfo=JST)
        _, body, _ = svc.get("conbini")
        self.assertEqual(len(calls), 2)
        self.assertEqual(body["period"]["end"], "2026-12-09")

    def test_jst_date_boundary_from_utc(self):
        # UTC 12/9 15:30 は JST 12/10 00:30
        p = report_period(datetime(2026, 12, 9, 15, 30, tzinfo=timezone.utc))
        self.assertEqual(p, {"start": "2026-12-03", "end": "2026-12-09"})


class SitesFileTest(unittest.TestCase):
    def test_sites_json_valid(self):
        import json, os
        path = os.path.join(os.path.dirname(__file__), "..", "sites.json")
        with open(path, encoding="utf-8") as f:
            sites = json.load(f)
        self.assertEqual(set(sites), {"conbini", "fastfood", "cafe", "sushi", "cupmen", "famires"})
        for s in sites.values():
            self.assertTrue(s["property_id"].isdigit())
            self.assertEqual(s["size"], 20)
            import re
            re.compile(s["path_regex"])


try:
    import flask  # noqa: F401
except ImportError:
    flask = None


@unittest.skipIf(flask is None, "Flask 未インストール")
class HttpTest(unittest.TestCase):
    def setUp(self):
        from app import create_app
        svc, _ = make([("/items/a-1.html", 3)])
        self.client = create_app(svc).test_client()

    def test_routes(self):
        r = self.client.get("/ranking/conbini.json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["Cache-Control"], "public, max-age=3600")
        self.assertEqual(r.get_json()["items"][0]["path"], "/items/a-1.html")
        self.assertEqual(self.client.get("/ranking/zzz.json").status_code, 404)
        self.assertEqual(self.client.get("/healthz").get_data(as_text=True), "ok")


if __name__ == "__main__":
    unittest.main()
