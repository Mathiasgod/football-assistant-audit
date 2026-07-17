from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from football_assistant_clean.daily_summary import summarize_journal
from football_assistant_clean.backups import create_project_backup
from football_assistant_clean.data_audit import build_data_audit_report
from football_assistant_clean.data_store import (
    build_prematch_stats_from_history,
    import_flexible_prematch_stats_csv,
    load_matches,
    preview_odds_for_matches,
    refresh_odds_for_matches,
)
from football_assistant_clean.diagnostics import build_diagnostics_report
from football_assistant_clean.daily_check import run_daily_check
from football_assistant_clean.api_football_daily import ApiFootballDailyService, apply_daily_fixture_filters
from football_assistant_clean.api_football_history import (
    ApiFootballHistoryService,
    IncrementalHistoryStore,
    build_backfill_plan,
    load_api_plan_capabilities,
    run_incremental_backfill,
    update_completed_results_for_date,
)
from football_assistant_clean.flexible_stats_importer import build_import_preview, import_external_stats_csv
from football_assistant_clean.free_data_hub.service import FreeDataHubService
from football_assistant_clean.history_analyzer import generate_history_report_files, load_history
from football_assistant_clean.local_history_scanner import (
    build_local_history_coverage_report,
    build_local_history_status,
    import_local_history,
    scan_local_history,
    validate_local_history,
)
from football_assistant_clean.provider_benchmark.service import FreeProviderBenchmarkService
from football_assistant_clean.reliability_report import generate_reliability_report_files
from football_assistant_clean.the_odds_api_provider import TheOddsApiProvider, build_market_summary, match_the_odds_event_to_fixture


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True)
    parser.add_argument("--date")
    parser.add_argument("--date-from")
    parser.add_argument("--date-to")
    parser.add_argument("--journal", default="work/journal.jsonl")
    parser.add_argument("--output-dir", default="data/reports")
    parser.add_argument("--file")
    parser.add_argument("--path", default="")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--format", default="json")
    parser.add_argument("--matches", default="work/matches_today.json")
    parser.add_argument("--replace-existing", action="store_true")
    parser.add_argument("--fill-empty-only", action="store_true")
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--provider", default="mock")
    parser.add_argument("--sport-key")
    parser.add_argument("--markets", default="h2h,totals")
    parser.add_argument("--regions", default="eu")
    parser.add_argument("--bookmaker-scope", default="france")
    parser.add_argument("--country")
    parser.add_argument("--competition")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--cache-only", action="store_true")
    parser.add_argument("--global-window", type=int, default=10)
    parser.add_argument("--home-away-window", type=int, default=5)
    parser.add_argument("--benchmark-mode", default="quick")
    parser.add_argument("--max-requests", type=int, default=10)
    parser.add_argument("--max-odds-requests", type=int, default=5)
    parser.add_argument("--import-selected-ids", default="")
    parser.add_argument("--historical-csv", default="")
    parser.add_argument("--fixture-id")
    parser.add_argument("--team-id")
    parser.add_argument("--league-id")
    parser.add_argument("--season")
    parser.add_argument("--last", type=int, default=10)
    parser.add_argument("--home-last", type=int, default=5)
    parser.add_argument("--away-last", type=int, default=5)
    parser.add_argument("--history-strategy", default="league-season")
    parser.add_argument("--exclude-friendlies", action="store_true")
    parser.add_argument("--exclude-youth", action="store_true")
    parser.add_argument("--exclude-reserves", action="store_true")
    parser.add_argument("--exclude-women", action="store_true")
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()

    if args.mode == "summary":
        print(json.dumps(summarize_journal(args.journal), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "diagnostics":
        print(json.dumps(build_diagnostics_report(ROOT), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "free-data-status":
        service = FreeDataHubService()
        print(json.dumps({"providers": service.get_provider_status(), "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "free-data-competitions":
        service = FreeDataHubService()
        rows = service.list_competitions()
        if args.country:
            rows = [row for row in rows if str(row.get("country", "")).casefold() == args.country.casefold()]
        print(json.dumps({"competitions": rows, "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "free-data-fixtures":
        if not args.date:
            parser.error("--date is required for free-data-fixtures")
        service = FreeDataHubService()
        rows = service.fetch_fixtures(args.date, country=args.country, competition=args.competition)
        print(json.dumps({"date": args.date, "fixtures": rows, "count": len(rows), "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "free-data-prepare-day":
        if not args.date:
            parser.error("--date is required for free-data-prepare-day")
        service = FreeDataHubService()
        result = service.prepare_daily_data(args.date, selected_competitions=[args.competition] if args.competition else None, country=args.country)
        result["preview_only"] = bool(args.preview_only)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "local-history-scan":
        result = scan_local_history(args.path or "data/football_data_history/raw", write_manifest=not args.dry_run)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "local-history-import":
        result = import_local_history(
            args.path or "data/football_data_history/raw",
            force=args.refresh,
            dry_run=args.dry_run,
        )
        result.pop("manifest", None)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "local-history-status":
        print(json.dumps(build_local_history_status(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "local-history-coverage":
        fixtures = load_matches(args.matches)
        if args.date:
            fixtures = [fixture for fixture in fixtures if (fixture.get("date") or fixture.get("match_date")) == args.date]
        if args.country:
            fixtures = [fixture for fixture in fixtures if str(fixture.get("country", "")).casefold() == args.country.casefold()]
        if args.competition:
            fixtures = [fixture for fixture in fixtures if str(fixture.get("competition") or fixture.get("competition_name") or "").casefold() == args.competition.casefold()]
        result = build_local_history_coverage_report(fixtures)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "local-history-validate":
        print(json.dumps(validate_local_history(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "provider-benchmark-status":
        service = FreeProviderBenchmarkService()
        print(
            json.dumps(
                {
                    "providers": service.get_provider_configuration_status(),
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "provider-benchmark-run":
        service = FreeProviderBenchmarkService()
        provider = args.provider or "all"
        if provider == "all":
            results = service.run_all_providers_benchmark(
                benchmark_mode=args.benchmark_mode,
                fixture_date=args.date or "",
                country=args.country or "",
                competition=args.competition or "",
                max_requests=args.max_requests,
                refresh=args.refresh,
                cache_only=args.cache_only,
                confirm_full=args.benchmark_mode.lower() == "full",
            )
        else:
            results = [
                service.run_provider_benchmark(
                    provider,
                    benchmark_mode=args.benchmark_mode,
                    fixture_date=args.date or "",
                    country=args.country or "",
                    competition=args.competition or "",
                    max_requests=args.max_requests,
                    refresh=args.refresh,
                    cache_only=args.cache_only,
                    confirm_full=args.benchmark_mode.lower() == "full",
                )
            ]
        payload = {
            "results": [result.to_dict() for result in results],
            "comparison": service.compare_providers(results),
            "software_approved": 0,
        }
        if args.export:
            payload["markdown"] = str(service.export_benchmark_report(results, mode=args.benchmark_mode))
            payload["csv"] = str(service.export_benchmark_csv(results))
            payload["recommendations"] = str(service.export_provider_recommendations(results))
        print(json.dumps(payload, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "provider-benchmark-compare":
        service = FreeProviderBenchmarkService()
        results = service.run_all_providers_benchmark(
            benchmark_mode="quick",
            fixture_date=args.date or "",
            country=args.country or "",
            competition=args.competition or "",
            max_requests=args.max_requests,
            cache_only=True,
        )
        print(json.dumps({"comparison": service.compare_providers(results), "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "provider-benchmark-report":
        service = FreeProviderBenchmarkService()
        results = service.run_all_providers_benchmark(
            benchmark_mode=args.benchmark_mode,
            fixture_date=args.date or "",
            country=args.country or "",
            competition=args.competition or "",
            max_requests=args.max_requests,
            refresh=args.refresh,
            cache_only=args.cache_only,
            confirm_full=args.benchmark_mode.lower() == "full",
        )
        print(
            json.dumps(
                {
                    "markdown": str(service.export_benchmark_report(results, mode=args.benchmark_mode)),
                    "csv": str(service.export_benchmark_csv(results)),
                    "recommendations": str(service.export_provider_recommendations(results)),
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "provider-benchmark-cache-purge":
        service = FreeProviderBenchmarkService()
        removed = service.purge_provider_cache(args.provider) if args.provider else service.purge_cache()
        print(json.dumps({"provider": args.provider or "all", "removed": removed, "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "the-odds-api-status":
        provider = TheOddsApiProvider(region=args.regions)
        print(json.dumps(provider.get_status(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "the-odds-api-sports":
        provider = TheOddsApiProvider(region=args.regions)
        print(json.dumps(provider.find_soccer_sports(refresh=args.refresh), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "the-odds-api-soccer-coverage":
        provider = TheOddsApiProvider(region=args.regions)
        print(json.dumps(provider.diagnose_coverage(refresh=args.refresh), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "the-odds-api-odds":
        if not args.sport_key:
            parser.error("--sport-key is required for the-odds-api-odds")
        provider = TheOddsApiProvider(region=args.regions)
        print(
            json.dumps(
                provider.fetch_odds(args.sport_key, regions=args.regions, markets=args.markets, refresh=args.refresh),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "the-odds-api-market-summary":
        if not args.sport_key:
            parser.error("--sport-key is required for the-odds-api-market-summary")
        provider = TheOddsApiProvider(region=args.regions)
        odds_payload = provider.fetch_odds(args.sport_key, regions=args.regions, markets=args.markets, refresh=args.refresh)
        events = odds_payload.get("data", []) if isinstance(odds_payload, dict) else []
        summaries = [build_market_summary(event, bookmaker_scope=args.bookmaker_scope) for event in events if isinstance(event, dict)]
        print(
            json.dumps(
                {
                    "sport_key": args.sport_key,
                    "bookmaker_scope": args.bookmaker_scope,
                    "event_count": len(events),
                    "summaries": summaries,
                    "quota": odds_payload.get("quota", {}),
                    "cache": odds_payload.get("cache", {}),
                    "warnings": odds_payload.get("warnings", []),
                    "errors": odds_payload.get("errors", []),
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "the-odds-api-match-fixtures":
        if not args.date:
            parser.error("--date is required for the-odds-api-match-fixtures")
        daily = ApiFootballDailyService(matches_path=args.matches)
        payload = (
            daily.fetch_cached_fixtures_for_date(args.date, args.country or "")
            if args.cache_only
            else (
                daily.fetch_fixtures_for_country(args.date, args.country, refresh=args.refresh)
                if args.country
                else daily.fetch_fixtures_for_date(args.date, refresh=args.refresh)
            )
        )
        fixtures, diagnostics, filter_warnings = apply_daily_fixture_filters(
            payload.get("fixtures", []),
            country=args.country or None,
            competition=args.competition or None,
            hide_friendlies=args.exclude_friendlies,
            hide_youth=args.exclude_youth,
            hide_reserves=args.exclude_reserves,
            hide_women=args.exclude_women,
        )
        provider = TheOddsApiProvider(region=args.regions)
        coverage = provider.diagnose_coverage(refresh=args.refresh)
        coverage_rows = coverage.get("coverage", [])
        if args.country:
            coverage_rows = [row for row in coverage_rows if str(row.get("country", "")).casefold() == args.country.casefold()]
        candidate_sports = [
            row.get("sport_key")
            for row in coverage_rows
            if row.get("sport_key") and row.get("matching_confidence", 0) >= 0.6
        ]
        matches: list[dict[str, object]] = []
        events_checked = 0
        for sport_key in list(dict.fromkeys(candidate_sports))[:3]:
            odds_payload = provider.fetch_odds(str(sport_key), regions=args.regions, markets=args.markets, refresh=args.refresh)
            events = odds_payload.get("data", []) if isinstance(odds_payload, dict) else []
            events_checked += len(events)
            for event in events:
                for fixture in fixtures:
                    matched = match_the_odds_event_to_fixture(fixture, event)
                    if matched.get("matched"):
                        summary = build_market_summary(event, bookmaker_scope=args.bookmaker_scope)
                        matches.append(
                            {
                                "sport_key": sport_key,
                                "provider_event_id": event.get("provider_event_id"),
                                "fixture_id": fixture.get("api_fixture_id"),
                                "match": f"{fixture.get('home_team')} - {fixture.get('away_team')}",
                                "confidence": matched.get("confidence"),
                                "market_summary": summary,
                                "markets": [
                                    market.get("market_key")
                                    for bookmaker in event.get("bookmakers", [])
                                    for market in bookmaker.get("markets", [])
                                ],
                                "bookmakers": [bookmaker.get("bookmaker_title") for bookmaker in event.get("bookmakers", [])],
                            }
                        )
        print(
            json.dumps(
                {
                    "date": args.date,
                    "country": args.country or "",
                    "fixtures_filtered": len(fixtures),
                    "sports_tested": list(dict.fromkeys(candidate_sports))[:3],
                    "bookmaker_scope": args.bookmaker_scope,
                    "events_checked": events_checked,
                    "matches": matches,
                    "fixture_filter_diagnostics": diagnostics,
                    "warnings": filter_warnings + provider.last_warnings,
                    "errors": provider.last_errors,
                    "quota": provider.last_quota,
                    "preview_only": bool(args.preview_only),
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "the-odds-api-cache-status":
        provider = TheOddsApiProvider(region=args.regions)
        print(json.dumps({"cache": provider.get_cache_status(), "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-daily-status":
        service = ApiFootballDailyService(matches_path=args.matches)
        print(json.dumps(service.get_configuration_status(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-history-status":
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(json.dumps(service.get_history_status(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-history-cache-status":
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(json.dumps({"cache": service.cache.stats(), "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-history-plan-status":
        print(json.dumps(load_api_plan_capabilities(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-history-cache-repair":
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(json.dumps(service.cache.repair_false_empty_caches(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-history-cache-audit":
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(json.dumps(service.cache.audit(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-history-cache-purge":
        if not args.team_id:
            parser.error("--team-id is required for api-football-history-cache-purge")
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(
            json.dumps(
                {"team_id": args.team_id, "removed": service.cache.purge_team(args.team_id), "software_approved": 0},
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "api-football-history-debug-league":
        if not args.league_id or not args.season:
            parser.error("--league-id and --season are required for api-football-history-debug-league")
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(
            json.dumps(
                service.debug_league_history(args.league_id, args.season, before=args.date or None, refresh=args.refresh),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "api-football-history-debug-team-season":
        if not args.team_id or not args.season:
            parser.error("--team-id and --season are required for api-football-history-debug-team-season")
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(
            json.dumps(
                service.debug_team_season_history(args.team_id, args.season, before=args.date or None, refresh=args.refresh),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "incremental-history-status":
        print(json.dumps(IncrementalHistoryStore().get_coverage(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "incremental-history-backfill-plan":
        if not args.league_id or not args.date_from or not args.date_to:
            parser.error("--league-id, --date-from and --date-to are required for incremental-history-backfill-plan")
        print(
            json.dumps(
                build_backfill_plan(league_id=args.league_id, date_from=args.date_from, date_to=args.date_to, max_requests=args.max_requests),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "incremental-history-backfill":
        if not args.league_id or not args.date_from or not args.date_to:
            parser.error("--league-id, --date-from and --date-to are required for incremental-history-backfill")
        print(
            json.dumps(
                run_incremental_backfill(
                    league_id=args.league_id,
                    date_from=args.date_from,
                    date_to=args.date_to,
                    max_requests=args.max_requests,
                    preview_only=args.preview_only,
                    refresh=args.refresh,
                ),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "api-football-results-update":
        if args.date_from or args.date_to:
            if not args.date_from or not args.date_to:
                parser.error("--date-from and --date-to must be provided together")
            print(
                json.dumps(
                    run_incremental_backfill(
                        league_id=args.league_id or "",
                        date_from=args.date_from,
                        date_to=args.date_to,
                        max_requests=args.max_requests,
                        preview_only=args.preview_only,
                        refresh=args.refresh,
                    ),
                    ensure_ascii=True,
                    sort_keys=True,
                    indent=2,
                )
            )
            return 0
        if not args.date:
            parser.error("--date is required for api-football-results-update")
        if args.preview_only:
            print(
                json.dumps(
                    {
                        "preview_only": True,
                        "date": args.date,
                        "estimated_requests": 0 if IncrementalHistoryStore().has_date_cache(args.date) and not args.refresh else 1,
                        "software_approved": 0,
                    },
                    ensure_ascii=True,
                    sort_keys=True,
                    indent=2,
                )
            )
            return 0
        print(
            json.dumps(
                update_completed_results_for_date(args.date, league_id=args.league_id, refresh=args.refresh),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "api-football-history-estimate":
        fixtures = load_matches(args.matches)
        if args.date:
            fixtures = [fixture for fixture in fixtures if (fixture.get("date") or fixture.get("match_date")) == args.date]
        if args.fixture_id:
            fixtures = [
                fixture
                for fixture in fixtures
                if str(fixture.get("api_fixture_id") or "") == str(args.fixture_id)
                or str(fixture.get("match_id") or "") == str(args.fixture_id)
                or str(fixture.get("match_id") or "") == f"api-football-{args.fixture_id}"
            ]
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(json.dumps(service.estimate_history_requests(fixtures, max_requests=args.max_requests).to_dict(), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-history-fetch":
        service = ApiFootballHistoryService(matches_path=args.matches)
        if args.team_id:
            rows = service.fetch_team_recent_fixtures(args.team_id, count=args.last, refresh=args.refresh, cache_only=args.cache_only)
            print(json.dumps({"team_id": args.team_id, "matches": rows, "count": len(rows), "software_approved": 0}, ensure_ascii=True, sort_keys=True, indent=2))
            return 0
        if args.fixture_id:
            fixtures = [
                fixture
                for fixture in load_matches(args.matches)
                if str(fixture.get("api_fixture_id") or "") == str(args.fixture_id)
                or str(fixture.get("match_id") or "") == str(args.fixture_id)
                or str(fixture.get("match_id") or "") == f"api-football-{args.fixture_id}"
            ][:1]
            result = service.prepare_history_for_selected_fixtures(
                fixtures,
                {
                    "preview_only": True,
                    "max_requests": args.max_requests,
                    "cache_only": args.cache_only,
                    "refresh": args.refresh,
                    "history_strategy": args.history_strategy,
                },
            )
            print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
            return 0
        parser.error("--team-id or --fixture-id is required for api-football-history-fetch")

    if args.mode == "api-football-history-debug":
        if not args.team_id:
            parser.error("--team-id is required for api-football-history-debug")
        service = ApiFootballHistoryService(matches_path=args.matches)
        print(
            json.dumps(
                service.debug_team_history(args.team_id, count=args.last, before=args.date or None, refresh=args.refresh),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "api-football-history-prepare":
        if not args.date:
            parser.error("--date is required for api-football-history-prepare")
        daily = ApiFootballDailyService(matches_path=args.matches)
        payload = (
            daily.fetch_cached_fixtures_for_date(args.date, args.country or "")
            if args.cache_only
            else (
                daily.fetch_fixtures_for_country(args.date, args.country, refresh=args.refresh)
                if args.country
                else daily.fetch_fixtures_for_date(args.date, refresh=args.refresh)
            )
        )
        selected, diagnostics, filter_warnings = apply_daily_fixture_filters(
            payload.get("fixtures", []),
            country=args.country or None,
            competition=args.competition or None,
            hide_friendlies=args.exclude_friendlies,
            hide_youth=args.exclude_youth,
            hide_reserves=args.exclude_reserves,
            hide_women=args.exclude_women,
        )
        selected_ids = {part.strip() for part in args.import_selected_ids.split(",") if part.strip()}
        if selected_ids:
            selected = [fixture for fixture in selected if str(fixture.get("api_fixture_id")) in selected_ids]
        service = ApiFootballHistoryService(adapter=daily.adapter, matches_path=args.matches)
        result = service.prepare_history_for_selected_fixtures(
            selected,
            {
                "preview_only": args.preview_only,
                "cache_only": args.cache_only,
                "max_requests": args.max_requests,
                "global_recent_matches": args.last,
                "home_recent_matches": args.home_last,
                "away_recent_matches": args.away_last,
            },
        )
        result["source_payload"] = {"filtered_count": len(selected), "filter_diagnostics": diagnostics, "warnings": filter_warnings}
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-fixtures":
        if not args.date:
            parser.error("--date is required for api-football-fixtures")
        service = ApiFootballDailyService(matches_path=args.matches)
        payload = (
            service.fetch_cached_fixtures_for_date(args.date, args.country or "")
            if args.cache_only
            else (
                service.fetch_fixtures_for_country(args.date, args.country, refresh=args.refresh)
                if args.country
                else service.fetch_fixtures_for_date(args.date, refresh=args.refresh)
            )
        )
        filtered, diagnostics, filter_warnings = apply_daily_fixture_filters(
            payload.get("fixtures", []),
            country=args.country or None,
            competition=args.competition or None,
            hide_friendlies=args.exclude_friendlies,
            hide_youth=args.exclude_youth,
            hide_reserves=args.exclude_reserves,
            hide_women=args.exclude_women,
        )
        payload["filtered_fixtures"] = filtered
        payload["filtered_count"] = len(filtered)
        payload["filter_diagnostics"] = diagnostics
        payload["warnings"] = list(payload.get("warnings", [])) + filter_warnings
        print(json.dumps(payload, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "api-football-prepare-day":
        if not args.date:
            parser.error("--date is required for api-football-prepare-day")
        service = ApiFootballDailyService(matches_path=args.matches)
        payload = (
            service.fetch_cached_fixtures_for_date(args.date, args.country or "")
            if args.cache_only
            else (
                service.fetch_fixtures_for_country(args.date, args.country, refresh=args.refresh)
                if args.country
                else service.fetch_fixtures_for_date(args.date, refresh=args.refresh)
            )
        )
        selected, diagnostics, filter_warnings = apply_daily_fixture_filters(
            payload.get("fixtures", []),
            country=args.country or None,
            competition=args.competition or None,
            hide_friendlies=args.exclude_friendlies,
            hide_youth=args.exclude_youth,
            hide_reserves=args.exclude_reserves,
            hide_women=args.exclude_women,
        )
        selected_ids = {part.strip() for part in args.import_selected_ids.split(",") if part.strip()}
        if selected_ids:
            selected = [fixture for fixture in selected if str(fixture.get("api_fixture_id")) in selected_ids]
        result = service.prepare_selected_fixtures(
            selected,
            {
                "date": args.date,
                "country": args.country or "",
                "max_odds_requests": args.max_odds_requests,
                "preview_only": args.preview_only,
                "historical_csv": args.historical_csv or "",
            },
        )
        result["preview_only"] = bool(args.preview_only)
        result["warnings"] = list(result.get("warnings", [])) + list(payload.get("warnings", [])) + filter_warnings
        result["errors"] = list(result.get("errors", [])) + list(payload.get("errors", []))
        result["source_payload"] = {
            "global_count": payload.get("global_count", 0),
            "filtered_count": payload.get("filtered_count", 0),
            "filter_diagnostics": diagnostics,
            "catalog_coverage_by_country": payload.get("catalog_coverage_by_country", {}),
            "fixture_coverage_by_country": payload.get("fixture_coverage_by_country", {}),
            "cache": payload.get("cache", {}),
        }
        print(json.dumps(result, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "backup":
        print(json.dumps(create_project_backup(ROOT), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "data-audit":
        print(json.dumps(build_data_audit_report(ROOT, audit_date=args.date or ""), ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "daily-check":
        if not args.date:
            parser.error("--date is required for daily-check")
        print(
            json.dumps(
                run_daily_check(check_date=args.date, root=ROOT, journal_path=args.journal, matches_path=args.matches),
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "import-stats":
        if not args.file:
            parser.error("--file is required for --mode import-stats")
        if args.preview_only:
            result = import_external_stats_csv(args.file)
            preview = build_import_preview(result["rows"], result["mapping"])
            print(
                json.dumps(
                    {
                        "preview_only": True,
                        "headers": result["headers"],
                        "mapping": result["mapping"],
                        "preview": preview,
                        "errors": result["errors"],
                        "warnings": result["warnings"],
                        "software_approved": 0,
                    },
                    ensure_ascii=True,
                    sort_keys=True,
                    indent=2,
                )
            )
            return 0
        result = import_flexible_prematch_stats_csv(
            args.file,
            args.matches,
            fill_empty_only=not args.replace_existing,
            replace_existing=args.replace_existing,
            create_backup=True,
        )
        print(
            json.dumps(
                {
                    "rows_read": len(result["rows"]),
                    "rows_imported": result["rows_imported"],
                    "errors": result["errors"],
                    "warnings": result["warnings"],
                    "backup_path": result["backup_path"],
                    "report_path": result["report_path"],
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "build-stats-from-history":
        if not args.file:
            parser.error("--file is required for --mode build-stats-from-history")
        if not args.date:
            parser.error("--date is required for --mode build-stats-from-history")
        result = build_prematch_stats_from_history(
            args.file,
            args.date,
            args.matches,
            preview_only=args.preview_only,
            fill_empty_only=args.fill_empty_only or not args.replace_existing,
            replace_existing=args.replace_existing,
            global_window=args.global_window,
            home_away_window=args.home_away_window,
        )
        print(
            json.dumps(
                {
                    "preview_only": result["preview_only"],
                    "historical_rows": result["historical_rows"],
                    "fixtures_count": result["fixtures_count"],
                    "rows_generated": result["rows_generated"],
                    "rows_imported": result.get("rows_imported", 0),
                    "errors": result["errors"],
                    "warnings": result["warnings"],
                    "backup_path": result["backup_path"],
                    "report_path": result["report_path"],
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "odds-preview":
        preview = preview_odds_for_matches(provider=args.provider, path=args.matches)
        print(json.dumps(preview, ensure_ascii=True, sort_keys=True, indent=2))
        return 0

    if args.mode == "odds-refresh":
        result = refresh_odds_for_matches(provider=args.provider, path=args.matches, apply_to_matches=True)
        print(
            json.dumps(
                {
                    "provider": result["provider"],
                    "status": result["status"],
                    "odds_count": len(result["odds"]),
                    "applied_count": result["applied_count"],
                    "snapshot_path": result["snapshot_path"],
                    "log_path": result["log_path"],
                    "warnings": result["warnings"],
                    "errors": result["errors"],
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "odds-import-csv":
        if not args.file:
            parser.error("--file is required for --mode odds-import-csv")
        result = refresh_odds_for_matches(provider="csv", csv_path=args.file, path=args.matches, apply_to_matches=True)
        print(
            json.dumps(
                {
                    "provider": result["provider"],
                    "status": result["status"],
                    "odds_count": len(result["odds"]),
                    "applied_count": result["applied_count"],
                    "snapshot_path": result["snapshot_path"],
                    "log_path": result["log_path"],
                    "warnings": result["warnings"],
                    "errors": result["errors"],
                    "software_approved": 0,
                },
                ensure_ascii=True,
                sort_keys=True,
                indent=2,
            )
        )
        return 0

    if args.mode == "reliability-report":
        if not args.date:
            parser.error("--date is required for reliability-report")
        markdown_path, csv_path, report = generate_reliability_report_files(
            load_history(args.journal), report_date=args.date, output_dir=args.output_dir
        )
        print(
            json.dumps(
                {
                    "markdown": str(markdown_path),
                    "csv": str(csv_path),
                    "total_entries": report["global"]["total_entries"],
                    "safety_ok": report["global"]["safety_ok"],
                    "software_approved_values": report["global"]["software_approved_values"],
                },
                ensure_ascii=True,
                sort_keys=True,
            )
        )
        return 0

    if args.mode != "history-report":
        parser.error(
            "supported modes: history-report, reliability-report, summary, import-stats, "
            "build-stats-from-history, odds-preview, odds-refresh, odds-import-csv, "
            "diagnostics, backup, data-audit, daily-check, free-data-status, "
            "free-data-competitions, free-data-fixtures, free-data-prepare-day, "
            "local-history-scan, local-history-import, local-history-status, "
            "local-history-coverage, local-history-validate, "
            "provider-benchmark-status, provider-benchmark-run, provider-benchmark-compare, "
            "provider-benchmark-report, provider-benchmark-cache-purge, "
            "api-football-daily-status, api-football-fixtures, api-football-prepare-day, "
            "api-football-history-status, api-football-history-estimate, "
            "api-football-history-fetch, api-football-history-debug, api-football-history-debug-league, "
            "api-football-history-debug-team-season, "
            "api-football-history-prepare, api-football-history-cache-status, api-football-history-cache-purge, "
            "api-football-history-cache-repair, api-football-history-cache-audit, api-football-history-plan-status, "
            "api-football-results-update, incremental-history-status, incremental-history-backfill-plan, "
            "incremental-history-backfill, the-odds-api-status, the-odds-api-sports, "
            "the-odds-api-soccer-coverage, the-odds-api-odds, the-odds-api-market-summary, "
            "the-odds-api-match-fixtures, the-odds-api-cache-status"
        )
    if not args.date:
        parser.error("--date is required for history-report")

    markdown_path, csv_path, report = generate_history_report_files(
        load_history(args.journal), report_date=args.date, output_dir=args.output_dir
    )
    print(
        json.dumps(
            {
                "markdown": str(markdown_path),
                "csv": str(csv_path),
                "total_entries": report["global"]["total_entries"],
                "safety_ok": report["global"]["safety_ok"],
                "software_approved_values": report["global"]["software_approved_values"],
            },
            ensure_ascii=True,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
