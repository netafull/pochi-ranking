"""GA4 Data API クライアント。認証は Application Default Credentials のみ。"""
from __future__ import annotations

from typing import List, Tuple


def fetch_rows(property_id: str, path_regex: str) -> List[Tuple[str, int]]:
    # ライブラリが無い環境でもテストが走るよう、import は呼び出し時まで遅らせる。
    from google.analytics.data_v1beta import BetaAnalyticsDataClient
    from google.analytics.data_v1beta.types import (
        DateRange, Dimension, Filter, FilterExpression, Metric, OrderBy, RunReportRequest,
    )

    client = BetaAnalyticsDataClient()
    response = client.run_report(
        RunReportRequest(
            property=f"properties/{property_id}",
            date_ranges=[DateRange(start_date="7daysAgo", end_date="yesterday")],
            dimensions=[Dimension(name="pagePath")],
            metrics=[Metric(name="screenPageViews")],
            dimension_filter=FilterExpression(
                filter=Filter(
                    field_name="pagePath",
                    string_filter=Filter.StringFilter(
                        match_type=Filter.StringFilter.MatchType.FULL_REGEXP,
                        value=path_regex,
                    ),
                )
            ),
            order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name="screenPageViews"), desc=True)],
            limit=100,
        )
    )
    return [(r.dimension_values[0].value, int(float(r.metric_values[0].value))) for r in response.rows]
