from datetime import datetime, timedelta, timezone

from nexus.operations.media_factory.trend_radar import import_document, ranking


START = datetime(2026, 11, 1, tzinfo=timezone.utc)


def video(index, views, published=START, age=2, **changes):
    return dict({
        "url": f"https://www.youtube.com/shorts/Video{index:06}",
        "source_url": f"https://www.youtube.com/watch?v=Video{index:06}",
        "channel_id": "same-channel",
        "format": "short",
        "published_at": published.isoformat(),
        "observed_at": (published + timedelta(days=age)).isoformat(),
        "views": views,
        "quality": "native",
    }, **changes)


def get(report, index):
    return next(item for item in report["items"] if item["candidate"]["content_id"] == f"Video{index:06}")


def test_baseline_minimum_outlier_and_filters(app):
    target = video(0, 300, START + timedelta(days=12))
    peers = [video(i, 100, START + timedelta(days=i)) for i in range(1, 11)]
    excluded = [video(11, 1, age=3), video(12, 1, format="long"), video(13, 1, channel_id="other"),
                video(14, 1, START + timedelta(days=30))]
    import_document(app.store, "muse", {"items": [target, *peers[:9], *excluded]})
    item = get(ranking(app.store), 0)
    assert item["baseline"]["count"] == 9 and item["outlier_ratio"] is None
    import_document(app.store, "muse", {"items": peers[9:]})
    item = get(ranking(app.store), 0)
    assert item["outlier_ratio"] == 3 and item["classification"] == "VERIFIED_OUTLIER"
    import_document(app.store, "grok", {"items": [target | {"quality": "reported",
                    "observed_at": "2026-11-15T01:00:00+00:00"}]})
    assert get(ranking(app.store), 0)["classification"] == "OUTLIER_CANDIDATE"


def test_growth_deduplication_fixtures_and_missing_metrics(app):
    first = video(0, 100)
    duplicate = first | {"url": "https://youtu.be/Video000000"}
    batches = [first, duplicate, video(0, 120, age=4), video(0, 150, age=5), video(1, None)]
    assert import_document(app.store, "vidiq", {"items": batches})["unique_candidates"] == 2
    assert import_document(app.store, "vidiq", {"items": batches})["inserted"] == 0
    import_document(app.store, "youtube-fixture", {"fixture": True, "items": [video(2, 400)]})
    report = ranking(app.store)
    assert len(report["items"]) == 2
    item = get(report, 0)
    assert item["growth"] == {"views_delta": 30, "interval_days": 1,
                              "recent_views_per_day": 30, "historical_views_per_day": 10}
    assert item["classification"] == "TREND_CANDIDATE"
    assert get(report, 1)["candidate"]["views"] is None
    assert get(report, 1)["ranking_mode"] == "unscored"
    assert len(ranking(app.store, fixtures=True)["items"]) == 1
    assert ranking(app.store) == report
