"""アクセスランキングの集計ロジック（Flask にも GA4 ライブラリにも依存しない）。

表示回数は GA4 から受け取って順位付けに使うだけで、返す JSON には含めない。
"""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, List, Optional, Tuple

JST = timezone(timedelta(hours=9))
GA4_FETCH_LIMIT = 100
log = logging.getLogger("pochi-ranking")

# fetcher(property_id, path_regex) -> [(pagePath, views), ...]
Fetcher = Callable[[str, str], List[Tuple[str, int]]]


def normalize_path(page_path: str) -> str:
    """クエリ・#・末尾スラッシュを落とし、拡張子なしのページは .html を補う。"""
    path = re.split(r"[?#]", page_path, maxsplit=1)[0]
    path = re.sub(r"/+$", "", path)
    if path and not path.endswith(".html"):
        path += ".html"
    return path


def aggregate(rows: List[Tuple[str, int]], path_regex: str) -> List[str]:
    """行を正規化して合算し、閲覧数の降順（同数はパス昇順）のパス一覧を返す。"""
    pattern = re.compile(path_regex)
    totals: Dict[str, int] = {}
    for page_path, views in rows:
        if not pattern.fullmatch(page_path):
            continue
        norm = normalize_path(page_path)
        if not norm.startswith("/"):
            continue
        totals[norm] = totals.get(norm, 0) + int(views)
    ordered = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    return [p for p, _ in ordered]


def report_period(now: datetime) -> Dict[str, str]:
    today = now.astimezone(JST).date()
    return {
        "start": (today - timedelta(days=7)).isoformat(),
        "end": (today - timedelta(days=1)).isoformat(),
    }


def load_sites(path: str) -> Dict[str, dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class RankingService:
    def __init__(
        self,
        sites: Dict[str, dict],
        fetcher: Fetcher,
        clock: Optional[Callable[[], datetime]] = None,
    ):
        self.sites = sites
        self.fetcher = fetcher
        self.clock = clock or (lambda: datetime.now(JST))
        self._cache: Dict[str, Tuple[str, dict]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Tuple[int, dict, Dict[str, str]]:
        """(HTTPステータス, JSON本文, 追加ヘッダ) を返す。"""
        site = self.sites.get(key)
        if site is None:
            return 404, {"error": "not found"}, {}
        now = self.clock().astimezone(JST)
        today = now.date().isoformat()
        # ロック内で取得まで行い、同時リクエストの二重取得を防ぐ（max-instances=1 前提）。
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] == today:
                return 200, cached[1], {"Cache-Control": "public, max-age=3600"}
            try:
                rows = self.fetcher(str(site["property_id"]), site["path_regex"])
                paths = aggregate(rows, site["path_regex"])[: int(site.get("size", 20))]
            except Exception:
                log.exception("GA4 の取得に失敗しました: site=%s", key)
                return 503, {"error": "upstream unavailable"}, {"Cache-Control": "no-store"}
            body = {
                "version": 1,
                "site": key,
                "generated_at": now.isoformat(timespec="seconds"),
                "period": report_period(now),
                "items": [{"rank": i, "path": p} for i, p in enumerate(paths, 1)],
            }
            self._cache[key] = (today, body)
            return 200, body, {"Cache-Control": "public, max-age=3600"}
