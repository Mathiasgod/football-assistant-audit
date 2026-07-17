from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from datetime import date
from typing import Any

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st

from football_assistant_clean.backups import create_project_backup
from football_assistant_clean.constants import SOFTWARE_APPROVED
from football_assistant_clean.daily_summary import summarize_journal
from football_assistant_clean.data_audit import build_data_audit_report
from football_assistant_clean.api_football_daily import (
    ApiFootballDailyService,
    apply_daily_fixture_filters,
    available_competitions_from_fixtures,
    available_countries_from_fixtures,
    extract_selected_fixture_ids,
    prune_selected_fixture_ids,
    sanitize_competition_selection,
    selected_fixtures_from_ids,
)
from football_assistant_clean.data_store import (
    DEFAULT_MATCHES_PATH,
    build_prematch_stats_from_history,
    clear_fixtures_for_date,
    clear_manual_live,
    clear_manual_market,
    delete_fixture,
    get_fixtures_by_date,
    import_fixtures_csv,
    import_flexible_prematch_stats_csv,
    import_prematch_stats_csv,
    latest_odds_snapshot,
    load_matches,
    odds_fetch_logs,
    preview_odds_for_matches,
    refresh_odds_for_matches,
    save_matches,
    upsert_fixture,
    upsert_manual_live,
    upsert_manual_market,
    upsert_prematch_stats,
)
from football_assistant_clean.daily_assistant import (
    CHAMPIONSHIP_PRESETS,
    championship_details,
    export_prepared_day,
    prepare_assistant_day,
    reset_assistant_day,
)
from football_assistant_clean.config import ODDS_PROVIDER_ALLOWED, load_odds_config
from football_assistant_clean.diagnostics import build_diagnostics_report
from football_assistant_clean.decision_cockpit import (
    STATUS_INSUFFICIENT_DATA,
    build_decision_cockpit,
    cockpit_card_view,
    cockpit_day_conclusion,
    cockpit_detail_rows,
    cockpit_main_rows,
    cockpit_quality_counts,
    cockpit_summary,
    translate_code,
    translate_history_source,
)
from football_assistant_clean.display_helpers import (
    ACTIONABLE_DECISIONS,
    build_next_check_hint,
    choose_top_watch_strategy,
    decision_color,
    humanize_decision,
    humanize_reliability_label,
    humanize_strategy,
    reliability_color,
    strategy_short_label,
    summarize_import_result,
    summarize_reliability_warning,
    summarize_missing_conditions,
    summarize_risks,
)
from football_assistant_clean.fixtures import FixtureError, detect_duplicate_fixtures, fixture_priority
from football_assistant_clean.flexible_stats_importer import build_import_preview, import_external_stats_csv
from football_assistant_clean.free_data_hub.service import FreeDataHubService
from football_assistant_clean.history_analyzer import (
    analyze_by_strategy,
    build_history_report,
    detect_false_positives,
    detect_good_no_bets,
    detect_watch_only_candidates,
    generate_history_report_files,
)
from football_assistant_clean.journal import append_decision, append_human_decision, read_journal
from football_assistant_clean.local_history_scanner import (
    build_local_history_coverage_report,
    build_local_history_status,
    coverage_for_fixture,
    import_local_history,
    load_normalized_history,
    scan_local_history,
)
from football_assistant_clean.manual_inputs import InputValidationError, normalize_optional_float, normalize_optional_odds
from football_assistant_clean.pipeline import analyze_day
from football_assistant_clean.prematch_stats import (
    PREMATCH_STATS_FIELDS,
    PrematchStatsError,
    prematch_profiles,
    prematch_reasons,
)
from football_assistant_clean.provider_benchmark.service import FreeProviderBenchmarkService
from football_assistant_clean.shortlist_export import export_compact_shortlist_for_date, export_shortlist_for_date
from football_assistant_clean.statuses import Status
from football_assistant_clean.streamlit_dataframe import prepare_streamlit_data
from football_assistant_clean.strategies import StrategyDecision, analyze_strategies
from football_assistant_clean.reliability import build_reliability_report, get_reliability_for_match
from football_assistant_clean.reliability_report import generate_reliability_report_files
from football_assistant_clean.the_odds_api_provider import TheOddsApiProvider, build_market_summary, match_the_odds_event_to_fixture


JOURNAL_PATH = ROOT / "work" / "journal.jsonl"
MATCHES_PATH = ROOT / DEFAULT_MATCHES_PATH
ASSISTANT_WORKFLOW_VERSION = "V2.6.5.1"

STATUS_COLORS = {
    Status.NO_BET.value: "#c62828",
    Status.WATCH_ONLY.value: "#6b7280",
    Status.WAIT_FOR_MARKET.value: "#f97316",
    Status.WAIT_FOR_LIVE.value: "#2563eb",
    Status.FINAL_CHECK_REQUIRED.value: "#7e22ce",
    Status.BET_POSSIBLE_HUMAN_DECISION.value: "#15803d",
}


def _safe_dataframe(data: Any, *args: Any, **kwargs: Any) -> Any:
    return st.dataframe(prepare_streamlit_data(data), *args, **kwargs)


def _safe_data_editor(data: Any, *args: Any, **kwargs: Any) -> Any:
    return st.data_editor(prepare_streamlit_data(data), *args, **kwargs)


def main() -> None:
    st.set_page_config(page_title="football_assistant_clean", layout="wide")
    st.title("football_assistant_clean")
    st.caption("Assistant prudent football. Aucune validation automatique. SOFTWARE_APPROVED = 0.")

    _bootstrap_state()

    with st.sidebar.expander("Import manuel JSON", expanded=False):
        uploaded = st.file_uploader("Charger un JSON de matchs", type=["json"])
        if uploaded is not None and st.button("Utiliser ce fichier"):
            import json

            payload = json.loads(uploaded.getvalue().decode("utf-8"))
            matches = payload.get("matches", payload) if isinstance(payload, dict) else payload
            if isinstance(matches, list):
                save_matches(matches, MATCHES_PATH)
                st.session_state["matches"] = matches
                st.session_state["decisions"] = _analyze_and_journal(matches, journal=False)
                st.success("Matchs charges localement.")
            else:
                st.error("Le fichier doit contenir une liste ou une cle matches.")

    tabs = st.tabs(
        [
            "Assistant journ\u00e9e",
            "Preparation",
            "Stats pre-match",
            "Cotes auto",
            "Matchs du jour",
            "Saisie marche",
            "Saisie live",
            "Decision",
            "Journal",
            "Historique",
            "Fiabilite",
            "Bilan",
            "Benchmark fournisseurs",
            "Diagnostics",
            "Sources gratuites",
        ]
    )
    with tabs[0]:
        assistant_day_tab()
    with tabs[1]:
        preparation_tab()
    with tabs[2]:
        prematch_stats_tab()
    with tabs[3]:
        odds_tab()
    with tabs[4]:
        today_matches_tab()
    with tabs[5]:
        market_tab()
    with tabs[6]:
        live_tab()
    with tabs[7]:
        decision_tab()
    with tabs[8]:
        journal_tab()
    with tabs[9]:
        history_tab()
    with tabs[10]:
        reliability_tab()
    with tabs[11]:
        summary_tab()
    with tabs[12]:
        provider_benchmark_tab()
    with tabs[13]:
        diagnostics_tab()
    with tabs[14]:
        free_data_tab()


def _bootstrap_state() -> None:
    if "matches" not in st.session_state:
        st.session_state["matches"] = load_matches(MATCHES_PATH)
    if "decisions" not in st.session_state:
        st.session_state["decisions"] = _analyze_and_journal(st.session_state["matches"], journal=False)
    if "selected_date" not in st.session_state:
        st.session_state["selected_date"] = date.today().isoformat()


def _analyze_and_journal(matches: list[dict[str, Any]], *, journal: bool) -> dict[str, Any]:
    decisions = {decision.match_id: decision for decision in analyze_day(matches)}
    if journal:
        for decision in decisions.values():
            append_decision(JOURNAL_PATH, decision)
    return decisions


def free_data_tab() -> None:
    st.subheader("Sources gratuites")
    st.caption("Lecture seule. Aucune source payante obligatoire, aucun ordre, SOFTWARE_APPROVED = 0.")
    service = FreeDataHubService()
    if st.button("Actualiser le statut des providers"):
        st.session_state["free_data_provider_status"] = service.get_provider_status()
    status = st.session_state.get("free_data_provider_status") or service.get_provider_status()
    _safe_dataframe(status, width="stretch", hide_index=True)

    filters = st.columns(4)
    fixture_date = filters[0].date_input("Date", value=date.fromisoformat(st.session_state["selected_date"]), key="free_sources_date")
    country = filters[1].text_input("Pays", key="free_sources_country")
    competition = filters[2].text_input("Competition", key="free_sources_competition")
    if filters[3].button("Mesurer couverture"):
        st.session_state["free_sources_report"] = service.prepare_daily_data(
            fixture_date.isoformat(),
            selected_competitions=[competition] if competition else None,
            country=country or None,
        )
    report = st.session_state.get("free_sources_report")
    if isinstance(report, dict):
        metrics = st.columns(3)
        metrics[0].metric("Fixtures", report.get("fixture_count", 0))
        metrics[1].metric("Warnings", len(report.get("warnings", [])))
        metrics[2].metric("SOFTWARE_APPROVED", report.get("software_approved", 0))
        _safe_dataframe(report.get("coverage_reports", []), width="stretch", hide_index=True)
        with st.expander("Details avances"):
            st.write(report)


def provider_benchmark_tab() -> None:
    st.subheader("Benchmark fournisseurs")
    st.caption("Lecture seule. Comparaison objective des providers gratuits. SOFTWARE_APPROVED = 0.")
    service = FreeProviderBenchmarkService()

    st.markdown("#### Configuration")
    status = service.get_provider_configuration_status()
    display_status = []
    for row in status:
        display_status.append(
            {
                "provider": row.get("provider"),
                "configure": row.get("configured"),
                "cle presente": bool(row.get("key_present")),
                "capabilities annoncees": ", ".join(row.get("capabilities", [])[:8]),
                "warnings": "; ".join(row.get("warnings", [])),
            }
        )
    _safe_dataframe(display_status, width="stretch", hide_index=True)

    st.markdown("#### Perimetre")
    cols = st.columns(5)
    benchmark_date = cols[0].date_input("Date", value=date.fromisoformat(st.session_state["selected_date"]), key="provider_benchmark_date")
    country = cols[1].text_input("Pays", value="Norway", key="provider_benchmark_country")
    competition = cols[2].text_input("Competition", key="provider_benchmark_competition")
    mode = cols[3].selectbox("Mode", ["quick", "standard", "full"], key="provider_benchmark_mode")
    max_requests = cols[4].number_input("Max requetes", min_value=1, max_value=50, value=10 if mode == "quick" else 25, step=1)
    provider_options = ["all"] + service.list_benchmark_providers()
    provider = st.selectbox("Provider", provider_options, key="provider_benchmark_provider")
    option_cols = st.columns(3)
    cache_only = option_cols[0].checkbox("Cache only", value=False, key="provider_benchmark_cache_only")
    refresh = option_cols[1].checkbox("Refresh", value=False, key="provider_benchmark_refresh")
    confirm_full = option_cols[2].checkbox("Je confirme le mode FULL", value=False, key="provider_benchmark_confirm_full")

    st.markdown("#### Execution")
    run_one, run_all, load_report, purge_cache = st.columns(4)
    if run_one.button("Tester un fournisseur", disabled=(mode == "full" and not confirm_full)):
        try:
            selected = provider if provider != "all" else service.list_benchmark_providers()[0]
            result = service.run_provider_benchmark(
                selected,
                benchmark_mode=mode,
                fixture_date=benchmark_date.isoformat(),
                country=country,
                competition=competition,
                max_requests=int(max_requests),
                refresh=refresh,
                cache_only=cache_only,
                confirm_full=confirm_full,
            )
            st.session_state["provider_benchmark_results"] = [result]
        except Exception as exc:
            st.error(f"Benchmark impossible : {exc}")
    if run_all.button("Tester tous les fournisseurs configures", disabled=(mode == "full" and not confirm_full)):
        try:
            results = service.run_all_providers_benchmark(
                benchmark_mode=mode,
                fixture_date=benchmark_date.isoformat(),
                country=country,
                competition=competition,
                max_requests=int(max_requests),
                refresh=refresh,
                cache_only=cache_only,
                confirm_full=confirm_full,
            )
            st.session_state["provider_benchmark_results"] = results
        except Exception as exc:
            st.error(f"Benchmark impossible : {exc}")
    if load_report.button("Charger le dernier rapport"):
        reports = sorted((ROOT / "data" / "reports").glob("provider_benchmark_*.md"))
        if reports:
            st.session_state["provider_benchmark_last_report"] = reports[-1].read_text(encoding="utf-8")
        else:
            st.info("Aucun rapport benchmark trouve.")
    if purge_cache.button("Purger le cache benchmark"):
        st.success(f"Cache purge : {service.purge_cache()} fichiers")

    results = st.session_state.get("provider_benchmark_results", [])
    if results:
        comparison = service.compare_providers(results)
        st.markdown("#### Resultats")
        metric_cols = st.columns(4)
        best = comparison[0] if comparison else {}
        metric_cols[0].metric("Providers testes", len(results))
        metric_cols[1].metric("Meilleur score", best.get("score", 0))
        metric_cols[2].metric("Meilleur provider", best.get("provider", ""))
        metric_cols[3].metric("SOFTWARE_APPROVED", 0)
        _safe_dataframe(comparison, width="stretch", hide_index=True)
        report_cols = st.columns(3)
        if report_cols[0].button("Exporter rapport benchmark"):
            st.success(str(service.export_benchmark_report(results, mode=mode)))
        if report_cols[1].button("Exporter CSV benchmark"):
            st.success(str(service.export_benchmark_csv(results)))
        if report_cols[2].button("Exporter recommandations observation"):
            st.success(str(service.export_provider_recommendations(results)))
        with st.expander("Details avances"):
            st.write([result.to_dict() for result in results])

    last_report = st.session_state.get("provider_benchmark_last_report")
    if last_report:
        with st.expander("Dernier rapport charge"):
            st.markdown(last_report)


def assistant_day_tab() -> None:
    st.subheader("Assistant journ\u00e9e")
    st.caption("Parcours quotidien local-first. Aucune strategie ni aucun scoring n'est modifie.")
    st.info(
        "Sources : matchs du jour = API-Football | historique principal = base locale | "
        "resultats/statuts = API-Football ou cache | cotes actuelles = The Odds API ou saisie manuelle | "
        "cotes historiques = base locale | paris automatiques = desactives."
    )
    st.caption(f"Version active : {ASSISTANT_WORKFLOW_VERSION} | SOFTWARE_APPROVED = 0")

    api_service = ApiFootballDailyService(matches_path=MATCHES_PATH)
    api_status = api_service.get_configuration_status()
    source_options = ["API-Football automatique", "Saisie manuelle", "Fichier local"]
    default_source = 0 if api_status.get("configured") else 1
    st.markdown("### Etape 1 - Journee")
    mode = st.radio("Source des matchs", source_options, index=default_source, horizontal=True, key="assistant_source_mode")
    previous_date = st.session_state.get("selected_date")
    selected = st.date_input(
        "Date de la journ\u00e9e",
        value=date.fromisoformat(st.session_state["selected_date"]),
        key="api_daily_date",
    )
    st.session_state["selected_date"] = selected.isoformat()
    if previous_date and previous_date != selected.isoformat():
        _invalidate_assistant_daily_state("DATE_CHANGED")

    api_selected_fixtures: list[dict[str, Any]] = []
    if mode == "API-Football automatique":
        st.markdown("#### Matchs de la journee")
        st.caption("Calendrier fourni par API-Football - historique fourni en priorite par la base locale.")
        if api_status.get("configured"):
            st.success("API-Football configuree. Lecture seule.")
        else:
            st.warning("API-Football non configuree : ajoutez la cle dans l'environnement pour recuperer les matchs.")
        _init_api_daily_state()

        raw_fixtures = st.session_state.get("api_daily_raw_fixtures", [])
        available_countries = available_countries_from_fixtures(raw_fixtures) if isinstance(raw_fixtures, list) else []
        country_choices = ["Tous", *available_countries]
        for fallback in ["Norway", "Sweden", "Finland", "Iceland", "Denmark", "Ireland", "France", "England", "Brazil", "USA", "Custom"]:
            if fallback not in country_choices:
                country_choices.append(fallback)
        if st.session_state.get("api_daily_country", "Tous") not in country_choices:
            st.session_state["api_daily_country"] = "Tous"

        api_cols = st.columns([1, 1, 1, 1])
        api_country_choice = api_cols[0].selectbox("Pays API", country_choices, key="api_daily_country")
        api_custom_country = api_cols[1].text_input("Pays custom", key="api_daily_custom_country") if api_country_choice == "Custom" else ""
        api_country = "" if api_country_choice == "Tous" else (api_custom_country or api_country_choice)
        api_refresh = api_cols[2].checkbox("Forcer actualisation", value=False, key="api_daily_refresh")
        api_cache_only = api_cols[3].checkbox("Cache only", value=False, key="api_daily_cache_only")

        competition_options = ["Toutes", *available_competitions_from_fixtures(raw_fixtures, country=api_country)]
        st.session_state["api_daily_competition"] = sanitize_competition_selection(
            st.session_state.get("api_daily_competition", "Toutes"),
            competition_options[1:],
        )

        filter_cols = st.columns(5)
        hide_friendlies = filter_cols[0].checkbox("Masquer amicaux", key="api_daily_hide_friendlies")
        hide_youth = filter_cols[1].checkbox("Masquer U20/jeunes", key="api_daily_hide_youth")
        hide_reserves = filter_cols[2].checkbox("Masquer reserves", key="api_daily_hide_reserves")
        hide_women = filter_cols[3].checkbox("Masquer feminines", key="api_daily_hide_women")
        competition_filter = filter_cols[4].selectbox("Comp\u00e9tition API", competition_options, key="api_daily_competition")

        if st.button("Actualiser les matchs", type="secondary", width="stretch"):
            try:
                if api_cache_only:
                    payload = api_service.fetch_cached_fixtures_for_date(selected.isoformat(), api_country)
                else:
                    payload = (
                        api_service.fetch_fixtures_for_country(selected.isoformat(), api_country, refresh=api_refresh)
                        if api_country
                        else api_service.fetch_fixtures_for_date(selected.isoformat(), refresh=api_refresh)
                    )
                st.session_state["assistant_api_payload"] = payload
                st.session_state["api_daily_raw_fixtures"] = payload.get("fixtures", [])
                st.session_state["api_daily_selected_fixture_ids"] = []
                st.session_state["api_daily_last_fetch_signature"] = f"{selected.isoformat()}:{api_country or 'Tous'}:{payload.get('global_count', 0)}"
                _invalidate_assistant_daily_state("FIXTURES_REFRESHED", keep_raw=True)
            except Exception as exc:
                st.error(f"R\u00e9cup\u00e9ration impossible : {exc}")

        payload = st.session_state.get("assistant_api_payload")
        if isinstance(payload, dict) and payload.get("date") == selected.isoformat():
            st.markdown("### Etape 2 - Selection")
            fixtures, filter_diagnostics, filter_warnings = apply_daily_fixture_filters(
                payload.get("fixtures", []),
                country=api_country,
                competition=competition_filter,
                hide_friendlies=hide_friendlies,
                hide_youth=hide_youth,
                hide_reserves=hide_reserves,
                hide_women=hide_women,
            )
            st.session_state["api_daily_filtered_fixtures"] = fixtures
            before_prune = list(st.session_state.get("api_daily_selected_fixture_ids", []))
            pruned = prune_selected_fixture_ids(before_prune, fixtures)
            if pruned != before_prune:
                st.session_state["api_daily_selected_fixture_ids"] = pruned
                _invalidate_assistant_daily_state("SELECTION_PRUNED", keep_raw=True, clear_selection_editor=False)
            metric_cols = st.columns(5)
            metric_cols[0].metric("Fixtures mondiales", payload.get("global_count", 0))
            metric_cols[1].metric("Fixtures filtrees", len(fixtures))
            metric_cols[2].metric("Pays trouves", len(payload.get("fixture_coverage_by_country", {})))
            metric_cols[3].metric("Competitions", len(payload.get("fixture_coverage_by_competition", {})))
            metric_cols[4].metric("SOFTWARE_APPROVED", payload.get("software_approved", 0))
            st.write(_format_api_quota(payload.get("quota", {})))
            if api_country and not fixtures:
                catalog_count = payload.get("catalog_coverage_by_country", {}).get(api_country, 0)
                st.warning(
                    f"Aucun match trouve pour {api_country} le {selected.isoformat()}. "
                    f"Catalogue API : {catalog_count} competition(s) connue(s)."
                )
            for warning in payload.get("warnings", []) + filter_warnings:
                st.warning(warning)
            display_rows = _selection_rows(fixtures, st.session_state.get("api_daily_selected_fixture_ids", []))
            if display_rows:
                visible_ids = [
                    str(fixture.get("api_fixture_id") or "")
                    for fixture in fixtures
                    if fixture.get("api_fixture_id") and _is_prematch_selectable(fixture)
                ]
                current_selection = prune_selected_fixture_ids(
                    list(st.session_state.get("api_daily_selected_fixture_ids", [])),
                    fixtures,
                )
                st.session_state["api_daily_selected_fixture_ids"] = current_selection
                edited = _safe_data_editor(display_rows, width="stretch", hide_index=True, key="assistant_api_selection_table")
                edited_rows = edited.to_dict("records") if hasattr(edited, "to_dict") else list(edited)
                selected_ids, selection_changed = _sync_selected_fixture_ids_from_editor(
                    edited_rows,
                    fixtures,
                    current_selection,
                    visible_ids,
                )
                st.session_state["api_daily_selected_fixture_ids"] = selected_ids
                if selection_changed:
                    _invalidate_assistant_daily_state("SELECTION_CHANGED", keep_raw=True, clear_selection_editor=False)
                api_selected_fixtures = selected_fixtures_from_ids(fixtures, selected_ids)
                select_cols = st.columns(3)
                if select_cols[0].button("Tout selectionner"):
                    st.session_state["api_daily_selected_fixture_ids"] = visible_ids
                    st.session_state.pop("assistant_api_selection_table", None)
                    st.rerun()
                if select_cols[1].button("Tout deselectionner"):
                    st.session_state["api_daily_selected_fixture_ids"] = []
                    st.session_state.pop("assistant_api_selection_table", None)
                    st.rerun()
                if len(selected_ids) != sum(1 for row in edited_rows if row.get("Selection")):
                    st.warning("Diagnostic interne: compteur de selection incoherent avec le tableau.")
                select_cols[2].metric("Matchs selectionnes", len(st.session_state["api_daily_selected_fixture_ids"]))
                _render_selected_fixture_summary(fixtures, st.session_state["api_daily_selected_fixture_ids"])
            else:
                st.session_state["api_daily_selected_fixture_ids"] = []
                st.info("Aucune fixture dans ce perimetre. Essayez Tous pays, une autre date ou retirez des filtres.")

            with st.expander("D\u00e9tails avanc\u00e9s API-Football"):
                st.json(filter_diagnostics)
                _safe_dataframe(_api_fixture_preview(payload.get("fixtures", [])), width="stretch", hide_index=True)
                st.write("Catalogue API par pays", payload.get("catalog_coverage_by_country", {}))
                st.write("Fixtures du jour par pays", payload.get("fixture_coverage_by_country", {}))
                st.write("Cache", payload.get("cache", {}))
                st.write("Erreurs", payload.get("errors", []))

        reset_cols = st.columns(2)
        if reset_cols[0].button("R\u00e9initialiser les filtres API"):
            _reset_api_daily_filters()
            st.session_state.pop("assistant_api_selection_table", None)
            st.rerun()

    historical_file = None
    historical_path_text = ""
    if mode == "API-Football automatique":
        suggested_history = _suggest_history_file(api_country)
        if suggested_history:
            st.caption(f"Historique suggere pour les stats pre-match : {suggested_history}")
            historical_path_text = str(suggested_history)
        else:
            st.caption("Aucun historique local suggere pour ce pays. HISTORICAL_DATA_MISSING si rien n'est fourni.")
        historical_file = st.file_uploader("Fichier historique CSV", type=["csv"], key="assistant_history_csv")
        historical_path_text = st.text_input("Ou chemin du fichier", value=historical_path_text, placeholder="SWE.csv", key="assistant_history_path")
        st.markdown("### Etape 3 - Couverture historique")
        history_mode_label = st.radio(
            "Mode historique",
            ["Base locale prioritaire", "CSV local", "Cache uniquement", "Aucun historique"],
            horizontal=True,
            key="assistant_history_mode",
        )
    elif mode == "Fichier local":
        historical_file = st.file_uploader("Fichier historique CSV", type=["csv"], key="assistant_history_csv")
        historical_path_text = st.text_input("Ou chemin du fichier", placeholder="NOR.csv", key="assistant_history_path")
        history_mode_label = "CSV local"
    else:
        history_mode_label = "Aucun historique"

    match_lines = ""
    country = ""
    competition = ""
    if mode == "Saisie manuelle":
        setup_cols = st.columns(2)
        championship = setup_cols[0].selectbox("Championnat", list(CHAMPIONSHIP_PRESETS), key="assistant_championship")
        custom_country = ""
        custom_competition = ""
        if championship == "Custom":
            custom_cols = st.columns(2)
            custom_country = custom_cols[0].text_input("Pays", key="assistant_custom_country")
            custom_competition = custom_cols[1].text_input("Comp\u00e9tition", key="assistant_custom_competition")
        country, competition = championship_details(championship, custom_country, custom_competition)
        input_mode = st.radio("Ajouter les matchs", ["Coller une liste", "Un match"], horizontal=True)
        if input_mode == "Coller une liste":
            match_lines = st.text_area(
                "Matchs du jour",
                placeholder="18:00 Bodo/Glimt - Molde\n19:00 Brann - Viking",
                height=130,
                key="assistant_match_lines",
            )
        else:
            match_cols = st.columns([1, 2, 2])
            manual_time = match_cols[0].text_input("Heure", placeholder="18:00", key="assistant_match_time")
            manual_home = match_cols[1].text_input("Domicile", key="assistant_home_team")
            manual_away = match_cols[2].text_input("Ext\u00e9rieur", key="assistant_away_team")
            if manual_time or manual_home or manual_away:
                match_lines = f"{manual_time} {manual_home} - {manual_away}"
    elif mode == "Fichier local":
        championship = st.selectbox("Championnat", list(CHAMPIONSHIP_PRESETS), key="assistant_championship_file")
        country, competition = championship_details(championship, "", "")
        st.info("Mode fichier local : utilisez le fichier historique et les donnees locales existantes.")

    with st.expander("D\u00e9tails avanc\u00e9s"):
        advanced_cols = st.columns(3)
        global_window = advanced_cols[0].selectbox("Fen\u00eatre globale", [5, 10, 15], index=1, key="assistant_global_window")
        home_away_window = advanced_cols[1].selectbox(
            "Fen\u00eatre domicile/ext\u00e9rieur", [3, 5, 10], index=1, key="assistant_home_away_window"
        )
        run_odds_preview = advanced_cols[2].checkbox("Lancer l'aper\u00e7u des cotes", value=True, key="assistant_odds_preview")
        odds_source = st.selectbox(
            "Source de cotes",
            ["Automatique prudente", "The Odds API", "API-Football", "Saisie manuelle", "Aucune cote"],
            key="assistant_odds_source",
        )
        bookmaker_scope = st.selectbox("Bookmakers affiches", ["France uniquement", "Europe", "Tous"], key="assistant_bookmaker_scope")
        show_foreign_refs = st.checkbox("Afficher aussi les references etrangeres", value=False, key="assistant_show_foreign_refs")
        if odds_source == "The Odds API":
            the_odds_status = TheOddsApiProvider().get_status()
            if the_odds_status.get("configured"):
                st.info("The Odds API configuree : benchmark et matching prudent disponibles. La cle n'est jamais affichee.")
            else:
                st.warning("The Odds API non configuree : variable THE_ODDS_API_KEY absente.")
        max_odds_requests = st.number_input("Max cotes automatiques a recuperer", min_value=0, max_value=20, value=5, step=1)
        allow_api_history_fallback = st.checkbox("Autoriser le fallback historique API-Football", value=False, key="assistant_allow_api_history_fallback")
        max_history_requests = st.number_input(
            "Max appels historique API-Football", min_value=0, max_value=30, value=0 if not allow_api_history_fallback else 5, step=1
        )

    selected_count = 0
    over_selection_confirmed = True
    if mode == "API-Football automatique":
        visible = st.session_state.get("api_daily_filtered_fixtures", [])
        selected_ids_for_action = prune_selected_fixture_ids(list(st.session_state.get("api_daily_selected_fixture_ids", [])), visible)
        if selected_ids_for_action != list(st.session_state.get("api_daily_selected_fixture_ids", [])):
            st.session_state["api_daily_selected_fixture_ids"] = selected_ids_for_action
            _invalidate_assistant_daily_state("SELECTION_PRUNED_FOR_ACTION", keep_raw=True, clear_selection_editor=False)
        api_selected_fixtures = selected_fixtures_from_ids(visible, selected_ids_for_action)
        selected_count = len(selected_ids_for_action)
        estimate = api_service.estimate_requests(
            api_selected_fixtures,
            fixtures_cached=bool((st.session_state.get("assistant_api_payload") or {}).get("cache", {}).get("cache_hit")),
            max_odds_requests=int(max_odds_requests),
        )
        history_estimate_total = int(max_history_requests) if allow_api_history_fallback else 0
        local_coverage_preview = _build_local_history_preview(api_selected_fixtures)
        next_active_signature = _assistant_preparation_signature(
            selected.isoformat(),
            selected_ids_for_action,
            {
                "history_mode": history_mode_label,
                "allow_api_history_fallback": allow_api_history_fallback,
                "max_history_requests": int(max_history_requests),
                "odds_source": odds_source,
                "max_odds_requests": int(max_odds_requests),
                "bookmaker_scope": bookmaker_scope,
                "show_foreign_refs": show_foreign_refs,
                "api_refresh": api_refresh,
                "api_cache_only": api_cache_only,
            },
        )
        if (
            st.session_state.get("assistant_active_signature")
            and st.session_state.get("assistant_active_signature") != next_active_signature
        ):
            _invalidate_assistant_daily_state("ANALYSIS_INPUT_CHANGED", keep_raw=True, clear_selection_editor=False)
        st.session_state["assistant_active_signature"] = next_active_signature
        st.info(
            f"Fixtures selectionnees : {selected_count} | "
            f"Requetes fixtures : {estimate.get('fixtures_requests', 0)} | "
            f"Requetes de cotes prevues : {estimate.get('odds_requests', 0)} | "
            f"Requetes historique local : traitement local, 0 quota reseau | "
            f"Requetes historique API prevues : {history_estimate_total} | "
            f"Total estime : {estimate.get('total_estimated', 0) + history_estimate_total}"
        )
        _render_selected_fixture_summary(visible, selected_ids_for_action)
        st.markdown("### Etape 4 - Cotes actuelles")
        st.caption("Affichage informatif uniquement. Les cotes ne valident jamais une decision.")
        if st.button("Previsualiser cotes The Odds API", disabled=selected_count == 0, width="stretch"):
            st.session_state["assistant_the_odds_preview"] = _preview_the_odds_for_fixtures(
                api_selected_fixtures,
                country=api_country,
                bookmaker_scope=_bookmaker_scope_code(bookmaker_scope),
                include_foreign=show_foreign_refs,
            )
        the_odds_preview = st.session_state.get("assistant_the_odds_preview")
        if isinstance(the_odds_preview, dict):
            if the_odds_preview.get("errors"):
                st.warning("; ".join(the_odds_preview.get("errors", [])))
            if the_odds_preview.get("warnings"):
                st.info("; ".join(the_odds_preview.get("warnings", [])))
            st.write(
                {
                    "events_checked": the_odds_preview.get("events_checked", 0),
                    "matches": len(the_odds_preview.get("matches", [])),
                    "quota": the_odds_preview.get("quota", {}),
                }
            )
            for row in the_odds_preview.get("matches", []):
                st.markdown(f"**{row.get('match', '')}** - matching {row.get('confidence', '')}")
                summary = row.get("market_summary", {})
                _safe_dataframe(_h2h_summary_rows(summary), width="stretch", hide_index=True)
                totals_rows = _totals_summary_rows(summary)
                if totals_rows:
                    _safe_dataframe(totals_rows, width="stretch", hide_index=True)
        if st.button("Verifier les donnees disponibles", disabled=selected_count == 0, width="stretch"):
            st.session_state["assistant_history_preview"] = {
                "signature": st.session_state.get("assistant_active_signature"),
                "source": "football_data_uk_local",
                "coverage": local_coverage_preview,
                "api_history_fallback_allowed": allow_api_history_fallback,
                "api_history_requests": 0,
                "software_approved": SOFTWARE_APPROVED,
            }
        history_preview = st.session_state.get("assistant_history_preview")
        if (
            isinstance(history_preview, dict)
            and history_preview.get("signature") == st.session_state.get("assistant_active_signature")
            and selected_count
        ):
            _safe_dataframe(_local_history_preview_rows(history_preview.get("coverage", [])), width="stretch", hide_index=True)
        st.markdown("### Etape 5 - Preparation")
        if selected_count == 0:
            st.warning("Selectionnez au moins un match avant de preparer la journee.")
        if selected_count > 10:
            st.warning(f"{selected_count} matchs selectionnes. Recommandation pratique : 3 a 5 matchs.")
            over_selection_confirmed = st.checkbox("Je confirme preparer plus de 10 matchs", key="api_daily_confirm_many")

    prepare_disabled = mode == "API-Football automatique" and (selected_count == 0 or not over_selection_confirmed)
    if st.button("Analyser les matchs selectionnes", type="primary", width="stretch", disabled=prepare_disabled):
        historical_path: Path | None = None
        if historical_file is not None:
            historical_path = ROOT / "work" / "assistant_historical.csv"
            historical_path.parent.mkdir(parents=True, exist_ok=True)
            historical_path.write_bytes(historical_file.getvalue())
        elif historical_path_text.strip():
            candidate = Path(historical_path_text.strip())
            historical_path = candidate if candidate.is_absolute() else ROOT / candidate
        if mode == "API-Football automatique":
            if not api_selected_fixtures:
                st.warning("Selectionnez au moins un match API-Football avant de preparer la journee.")
                return
            result = api_service.prepare_selected_fixtures(
                api_selected_fixtures,
                {
                    "date": selected.isoformat(),
                    "country": api_country,
                    "historical_csv": str(historical_path) if historical_path else "",
                    "history_mode": _history_mode_code(history_mode_label),
                    "allow_api_history_fallback": allow_api_history_fallback,
                    "odds_source": _odds_source_code(odds_source),
                    "max_history_requests": int(max_history_requests),
                    "max_odds_requests": int(max_odds_requests),
                    "preview_only": False,
                },
            )
            result["fixture_date"] = selected.isoformat()
            result["signature"] = st.session_state.get("assistant_active_signature")
            result["fixtures_created"] = result.get("fixtures_imported", 0)
            result["matches_recognized"] = None
            result["signals"] = []
        else:
            result = prepare_assistant_day(
                fixture_date=selected.isoformat(),
                country=country,
                competition=competition,
                match_list=match_lines,
                historical_csv=historical_path,
                matches_path=MATCHES_PATH,
                shortlist_dir=ROOT / "data" / "shortlists",
                prematch_csv_path=ROOT / "data" / "prematch_stats.csv",
                global_window=int(global_window),
                home_away_window=int(home_away_window),
                run_odds_preview=run_odds_preview,
            )
        st.session_state["assistant_day_result"] = result
        _refresh_matches()

    result = st.session_state.get("assistant_day_result")
    st.markdown("### Etape 6 - Resultat")
    if (
        isinstance(result, dict)
        and result.get("fixture_date") == selected.isoformat()
        and result.get("signature", st.session_state.get("assistant_active_signature")) == st.session_state.get("assistant_active_signature")
    ):
        if result.get("errors"):
            st.error("Certaines lignes n'ont pas pu etre traitees.")
            for error in result["errors"]:
                st.write(f"- {error}")
        elif result.get("fixtures_created"):
            if result.get("preparation_status") == "PREPARED_LOW_DATA":
                st.warning("Fixtures importees, mais aucune statistique historique fiable n'a ete generee. Verification humaine obligatoire.")
            else:
                st.success("Journee preparee. Les verifications marche et live restent humaines.")

        metrics = st.columns(6)
        metrics[0].metric("Fixtures API selectionnees", result.get("selected", result.get("matches_recognized", 0)))
        metrics[1].metric("Fixtures importees", result.get("fixtures_created", result.get("fixtures_imported", 0)))
        metrics[2].metric("Equipes appariees historique", _metric_value(result.get("historical_teams_matched")))
        metrics[3].metric("Equipes historiques non reconnues", _metric_value(result.get("historical_teams_unrecognized")))
        metrics[4].metric("Stats pre-match generees", result.get("stats_generated", 0))
        metrics[5].metric("Fixtures sans historique", result.get("fixtures_without_history", 0))
        st.write(f"Statut preparation : {result.get('preparation_status', 'PREPARED_PARTIAL')}")

        cockpit_matches = _cockpit_matches_for_result(
            selected.isoformat(),
            st.session_state.get("api_daily_selected_fixture_ids", []) if mode == "API-Football automatique" else [],
        )
        cockpit = build_decision_cockpit(
            cockpit_matches,
            stale_odds=result.get("stale_odds", []),
            warnings=result.get("warnings", []),
        )
        if cockpit:
            summary = cockpit_summary(cockpit)
            st.markdown("#### Synthese decision")
            summary_cols = st.columns(6)
            summary_cols[0].metric("Matchs selectionnes", summary["selected"])
            summary_cols[1].metric("Analysables", summary["analyzable"])
            summary_cols[2].metric("Priorites statistiques", summary["statistical_priorities"])
            summary_cols[3].metric("Prets a verifier", summary["ready_to_check"])
            summary_cols[4].metric("En attente de cote", summary["waiting_for_odds"])
            summary_cols[5].metric("Donnees insuffisantes", summary["insufficient_data"])
            st.caption("Priorite statistique = signal a verifier humainement. Aucune decision de pari automatique.")
            quality = cockpit_quality_counts(cockpit)
            st.write(
                "Qualite des donnees : "
                + " | ".join(f"{label}: {quality.get(label, 0)}" for label in ["GOOD", "MEDIUM", "LOW", "INCOMPLETE"])
            )
            _render_decision_cockpit_cards(cockpit)
            compact_rows = cockpit_main_rows(cockpit)
            with st.expander("Tableau resume compact", expanded=False):
                _safe_dataframe(compact_rows, width="stretch", hide_index=True)

        quality = cockpit_quality_counts(cockpit) if cockpit else result.get("quality_counts", {})
        if quality and not cockpit:
            st.write("Qualite des donnees : " + " | ".join(f"{label}: {quality.get(label, 0)}" for label in ["GOOD", "MEDIUM", "LOW", "INCOMPLETE"]))
        signals = result.get("signals", [])
        if signals and not cockpit:
            simple_columns = ["Heure", "Match", "Qualite", "Signal principal", "Score", "Decision", "Action restante"]
            _safe_dataframe([{key: row.get(key, "") for key in simple_columns} for row in signals], width="stretch", hide_index=True)
        if result.get("unrecognized_teams"):
            st.warning("\u00c9quipes non reconnues : " + "; ".join(result["unrecognized_teams"]))
        stale_rows = result.get("stale_odds", [])
        if stale_rows:
            with st.expander("Détails techniques des cotes", expanded=False):
                st.warning("Certaines cotes automatiques sont trop anciennes.")
                _safe_dataframe(stale_rows, width="stretch", hide_index=True)
        for warning in [warning for warning in result.get("warnings", []) if not str(warning).startswith("ODDS_STALE:")]:
            st.warning(humanize_assistant_warning(str(warning)))

        with st.expander("D\u00e9tails avanc\u00e9s du r\u00e9sultat"):
            if cockpit:
                st.write("Cockpit technique")
                _safe_dataframe(cockpit_detail_rows(cockpit), width="stretch", hide_index=True)
            st.write("Prochaines v\u00e9rifications")
            _safe_dataframe(signals, width="stretch", hide_index=True)
            st.write({"odds_preview": result.get("odds_preview"), "report": result.get("report_path")})
            st.write({"signature": result.get("signature"), "version": ASSISTANT_WORKFLOW_VERSION})
            st.write(f"Shortlist : {result.get('shortlist_path') or 'non generee'}")
            st.write("SOFTWARE_APPROVED = 0")
        if cockpit:
            st.markdown("#### Bilan de la journée")
            st.info(cockpit_day_conclusion(cockpit))
    action_cols = st.columns(2)
    if action_cols[0].button("Exporter la journ\u00e9e pr\u00e9par\u00e9e", width="stretch"):
        target = export_prepared_day(selected.isoformat(), MATCHES_PATH, ROOT / "data" / "shortlists")
        st.success(f"Export cr\u00e9\u00e9 : {target}")
    with action_cols[1]:
        confirm_reset = st.checkbox("Confirmer la r\u00e9initialisation", key="assistant_reset_confirm")
        if st.button("R\u00e9initialiser la journ\u00e9e", width="stretch"):
            if not confirm_reset:
                st.warning("Confirmez la r\u00e9initialisation avant de continuer.")
            else:
                removed = reset_assistant_day(selected.isoformat(), MATCHES_PATH)
                st.session_state.pop("assistant_day_result", None)
                _refresh_matches()
                st.success(f"{removed} fixture(s) retir\u00e9e(s). Le journal historique est conserv\u00e9.")

    st.info("Aucune mise automatique. D\u00e9cision humaine obligatoire. SOFTWARE_APPROVED = 0.")


def _init_api_daily_state() -> None:
    defaults = {
        "api_daily_country": "Tous",
        "api_daily_competition": "Toutes",
        "api_daily_hide_friendlies": True,
        "api_daily_hide_youth": True,
        "api_daily_hide_reserves": True,
        "api_daily_hide_women": False,
        "api_daily_raw_fixtures": [],
        "api_daily_filtered_fixtures": [],
        "api_daily_selected_fixture_ids": [],
        "api_daily_last_fetch_signature": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def _reset_api_daily_filters() -> None:
    st.session_state["api_daily_country"] = "Tous"
    st.session_state["api_daily_competition"] = "Toutes"
    st.session_state["api_daily_hide_friendlies"] = True
    st.session_state["api_daily_hide_youth"] = True
    st.session_state["api_daily_hide_reserves"] = True
    st.session_state["api_daily_hide_women"] = False
    st.session_state["api_daily_selected_fixture_ids"] = []


def _invalidate_assistant_daily_state(reason: str, *, keep_raw: bool = False, clear_selection_editor: bool = True) -> None:
    for key in [
        "assistant_history_preview",
        "assistant_day_result",
        "assistant_the_odds_preview",
    ]:
        st.session_state.pop(key, None)
    if clear_selection_editor:
        st.session_state.pop("assistant_api_selection_table", None)
    if not keep_raw:
        for key in ["api_daily_raw_fixtures", "api_daily_filtered_fixtures", "assistant_api_payload"]:
            st.session_state.pop(key, None)
    st.session_state["assistant_last_invalidation_reason"] = reason


def _assistant_preparation_signature(fixture_date: str, selected_fixture_ids: list[str], options: dict[str, Any]) -> str:
    payload = {
        "version": ASSISTANT_WORKFLOW_VERSION,
        "date": fixture_date,
        "selected_fixture_ids": sorted(str(item) for item in selected_fixture_ids),
        "manifest_checksum": _file_digest(ROOT / "data" / "football_data_history" / "manifests" / "local_history_manifest.json"),
        "alias_checksum": _file_digest(ROOT / "data" / "football_data_history" / "team_aliases.csv"),
        "options": options,
    }
    return hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()[:16]


def _file_digest(path: Path) -> str:
    if not path.exists():
        return ""
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12]


def _api_fixture_preview(fixtures: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    rows = []
    for fixture in fixtures[:limit]:
        rows.append(
            {
                "API ID": fixture.get("api_fixture_id", ""),
                "Heure": fixture.get("match_time", ""),
                "Pays": fixture.get("country", ""),
                "Competition": fixture.get("competition_name", ""),
                "Domicile": fixture.get("home_team", ""),
                "Exterieur": fixture.get("away_team", ""),
                "Type": fixture.get("competition_type", ""),
                "Statut": fixture.get("status_short", ""),
            }
        )
    return rows


def _selection_rows(fixtures: list[dict[str, Any]], selected_fixture_ids: list[str]) -> list[dict[str, Any]]:
    selected = {str(fixture_id) for fixture_id in selected_fixture_ids or []}
    rows = []
    for fixture in fixtures:
        fixture_id = str(fixture.get("api_fixture_id", ""))
        selectable = _is_prematch_selectable(fixture)
        rows.append(
            {
                "Selection": fixture_id in selected and selectable,
                "Heure": fixture.get("match_time", ""),
                "Pays": fixture.get("country", ""),
                "Competition": fixture.get("competition_name", ""),
                "Domicile": fixture.get("home_team", ""),
                "Exterieur": fixture.get("away_team", ""),
                "Statut": fixture.get("status_short", ""),
                "Selection possible": "Oui" if selectable else "Non - match non pre-match",
                "API ID": fixture_id,
                "Couverture": fixture.get("competition_type", "UNKNOWN"),
            }
        )
    return rows


def _sync_selected_fixture_ids_from_editor(
    edited_rows: list[dict[str, Any]],
    available_fixtures: list[dict[str, Any]],
    current_selected_fixture_ids: list[str],
    selectable_fixture_ids: list[str] | None = None,
) -> tuple[list[str], bool]:
    selected_ids = extract_selected_fixture_ids(edited_rows, available_fixtures)
    if selectable_fixture_ids is not None:
        selectable = {str(fixture_id) for fixture_id in selectable_fixture_ids}
        selected_ids = [fixture_id for fixture_id in selected_ids if fixture_id in selectable]
    current_ids = prune_selected_fixture_ids(list(current_selected_fixture_ids or []), available_fixtures)
    return selected_ids, selected_ids != current_ids


def _selected_fixture_summary_rows(fixtures: list[dict[str, Any]], selected_fixture_ids: list[str]) -> list[dict[str, Any]]:
    selected = selected_fixtures_from_ids(fixtures, selected_fixture_ids)
    rows: list[dict[str, Any]] = []
    for fixture in selected:
        rows.append(
            {
                "Heure": fixture.get("match_time", ""),
                "Match": _match_label(fixture),
                "Pays": fixture.get("country", ""),
                "Competition": fixture.get("competition_name", ""),
                "Statut": fixture.get("status_short", ""),
                "API ID": fixture.get("api_fixture_id", ""),
            }
        )
    return rows


def _render_selected_fixture_summary(fixtures: list[dict[str, Any]], selected_fixture_ids: list[str]) -> None:
    rows = _selected_fixture_summary_rows(fixtures, selected_fixture_ids)
    if not rows:
        st.caption("Aucun match selectionne")
        return
    suffix = "selectionne" if len(rows) == 1 else "selectionnes"
    st.caption(f"{len(rows)} match {suffix}")
    _safe_dataframe(rows, width="stretch", hide_index=True)


def _render_decision_cockpit_cards(cockpit: list[Any]) -> None:
    for item in cockpit:
        card = cockpit_card_view(item)
        with st.container(border=True):
            st.markdown(f"**{card['title']}**")
            st.caption(card["subtitle"])
            st.markdown(f"### {card['status']}")
            if item.actionable_status == STATUS_INSUFFICIENT_DATA:
                st.write(card["message"])
                st.write(card["secondary_message"])
            else:
                st.write(card["message"])
                card_cols = st.columns(2)
                card_cols[0].write(f"**Signal principal :** {card['signal']}")
                card_cols[0].write(f"**Score :** {card['score']}")
                card_cols[0].write(f"**Données :** {card['data']}")
                card_cols[0].write(f"**Historique :** {card['history']}")
                card_cols[1].write(f"**Marché :** {card['market']}")
                card_cols[1].write(f"**État du marché :** {card['market_state']}")
                card_cols[1].write(f"**{card['odds']}**")
                card_cols[1].write(f"**Live :** {card['live']}")
            st.markdown("**Ce qui bloque :**")
            st.write(card["blocking_reason"])
            st.markdown("**Action :**")
            st.write(card["action"])


def _cockpit_matches_for_result(fixture_date: str, selected_fixture_ids: list[str]) -> list[dict[str, Any]]:
    matches = get_fixtures_by_date(fixture_date, MATCHES_PATH)
    if not selected_fixture_ids:
        return matches
    selected = {str(item) for item in selected_fixture_ids}
    rows = [
        match
        for match in matches
        if str(match.get("api_fixture_id") or "") in selected or str(match.get("match_id") or "") in selected
    ]
    return rows or matches


def _is_prematch_selectable(fixture: dict[str, Any]) -> bool:
    status = str(fixture.get("status_short") or "").upper()
    elapsed = fixture.get("elapsed")
    return status in {"", "NS", "TBD"} and elapsed in ("", None, 0, "0")


def _build_local_history_preview(fixtures: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = load_normalized_history(ROOT / "data" / "football_data_history" / "normalized" / "football_data_matches_normalized.csv")
    return [coverage_for_fixture(fixture, rows) for fixture in fixtures]


def _local_history_preview_rows(coverage: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in coverage:
        home_diag = item.get("home_match_diagnostic", {}) if isinstance(item.get("home_match_diagnostic"), dict) else {}
        away_diag = item.get("away_match_diagnostic", {}) if isinstance(item.get("away_match_diagnostic"), dict) else {}
        rows.append(
            {
                "Match": item.get("match", ""),
                "Source": item.get("source_chosen", ""),
                "Domicile local": item.get("resolved_home_team", ""),
                "Alias domicile": home_diag.get("alias_used", ""),
                "Methode domicile": humanize_assistant_warning(str(home_diag.get("match_method", ""))),
                "Exterieur local": item.get("resolved_away_team", ""),
                "Alias exterieur": away_diag.get("alias_used", ""),
                "Methode exterieur": humanize_assistant_warning(str(away_diag.get("match_method", ""))),
                "Matchs domicile": item.get("home_recent_matches", 0),
                "Matchs exterieur": item.get("away_recent_matches", 0),
                "Derniere date": max(str(item.get("last_home_date", "")), str(item.get("last_away_date", ""))),
                "Qualite": item.get("quality", ""),
                "Statut": humanize_assistant_warning(str(item.get("warnings", ["OK"])[0] if item.get("warnings") else "OK")),
            }
        )
    return rows


def humanize_assistant_warning(code: str) -> str:
    translations = {
        "API_HISTORY_LAST_NOT_AVAILABLE_FREE_PLAN": "L'historique recent API-Football n'est pas compris dans l'offre gratuite. La base locale est utilisee lorsqu'elle couvre la rencontre.",
        "LOCAL_HISTORY_UNAVAILABLE": "Cette competition n'est pas encore couverte par l'historique local.",
        "COUNTRY_LEAGUE_ALIAS": "Equipe retrouvee grace au registre d'alias du pays et du championnat.",
        "ALIAS_EXACT": "Equipe retrouvee grace au registre d'alias.",
        "NORMALIZED_EXACT": "Equipe retrouvee par nom normalise.",
        "EXACT": "Equipe retrouvee par nom exact.",
        "UNMATCHED": "Equipe non retrouvee dans l'historique local.",
        "OK": "OK",
        "ODDS_SKIPPED": "Cotes non recuperees pour cette preparation.",
        "HISTORICAL_DATA_MISSING": "Historique local ou CSV absent pour cette rencontre.",
    }
    if code.startswith("LOCAL_HISTORY_COUNTRY_UNAVAILABLE:"):
        country = code.split(":", 1)[1]
        return f"Historique local indisponible pour {country}."
    return translations.get(code, code)


def _format_api_quota(quota: dict[str, Any]) -> str:
    remaining = quota.get("remaining")
    announced = quota.get("announced_quota", {}).get("requests_per_day", 100) if isinstance(quota.get("announced_quota"), dict) else 100
    if remaining in (None, ""):
        return f"Quota API-Football : restant non communique par cette reponse. Quota annonce : {announced}/jour."
    return f"Quota API-Football : restant {remaining}. Quota annonce : {announced}/jour."


def _metric_value(value: Any) -> str | int:
    return "N/A" if value is None else value


def _history_mode_code(label: str) -> str:
    return {
        "Base locale prioritaire": "API_CSV",
        "API + CSV local": "API_CSV",
        "Automatique via API-Football": "API_FOOTBALL",
        "CSV local": "CSV",
        "Cache uniquement": "CACHE_ONLY",
        "Aucun historique": "NONE",
    }.get(label, "NONE")


def _odds_source_code(label: str) -> str:
    return {
        "Automatique prudente": "AUTO_PRUDENT",
        "The Odds API": "THE_ODDS_API",
        "API-Football": "API_FOOTBALL",
        "Saisie manuelle": "MANUAL",
        "Aucune cote": "NONE",
    }.get(label, "AUTO_PRUDENT")


def _bookmaker_scope_code(label: str) -> str:
    return {
        "France uniquement": "france",
        "Europe": "europe",
        "Tous": "all",
    }.get(label, "france")


def _preview_the_odds_for_fixtures(
    fixtures: list[dict[str, Any]],
    *,
    country: str,
    bookmaker_scope: str,
    include_foreign: bool,
) -> dict[str, Any]:
    provider = TheOddsApiProvider()
    coverage = provider.diagnose_coverage()
    rows = coverage.get("coverage", [])
    if country:
        rows = [row for row in rows if str(row.get("country", "")).casefold() == country.casefold()]
    sport_keys = [
        str(row.get("sport_key"))
        for row in rows
        if row.get("sport_key") and float(row.get("matching_confidence", 0) or 0) >= 0.6
    ][:3]
    matches: list[dict[str, Any]] = []
    events_checked = 0
    warnings: list[str] = list(coverage.get("warnings", []))
    errors: list[str] = list(coverage.get("errors", []))
    for sport_key in list(dict.fromkeys(sport_keys)):
        payload = provider.fetch_odds(sport_key, markets="h2h,totals")
        errors.extend(payload.get("errors", []))
        warnings.extend(payload.get("warnings", []))
        events = payload.get("data", []) if isinstance(payload, dict) else []
        events_checked += len(events)
        for event in events:
            for fixture in fixtures:
                matched = match_the_odds_event_to_fixture(fixture, event)
                if not matched.get("matched"):
                    continue
                effective_scope = "all" if include_foreign else bookmaker_scope
                matches.append(
                    {
                        "match": f"{fixture.get('home_team', '')} - {fixture.get('away_team', '')}",
                        "fixture_id": fixture.get("api_fixture_id", ""),
                        "provider_event_id": event.get("provider_event_id", ""),
                        "confidence": matched.get("confidence", ""),
                        "market_summary": build_market_summary(event, bookmaker_scope=effective_scope),
                    }
                )
    if not sport_keys:
        warnings.append("THE_ODDS_SPORT_NOT_COVERED")
    return {
        "sports_tested": sport_keys,
        "events_checked": events_checked,
        "matches": matches,
        "quota": provider.last_quota,
        "warnings": list(dict.fromkeys(warnings)),
        "errors": list(dict.fromkeys(errors)),
        "software_approved": SOFTWARE_APPROVED,
    }


def _h2h_summary_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    h2h = summary.get("h2h", {}) if isinstance(summary, dict) else {}
    labels = [("Domicile", "home_best"), ("Nul", "draw_best"), ("Exterieur", "away_best")]
    return [
        {
            "Selection": label,
            "Meilleure cote": h2h.get(key, {}).get("best_price", ""),
            "Bookmaker": h2h.get(key, {}).get("bookmaker_title", ""),
            "Mise a jour": h2h.get(key, {}).get("last_update", ""),
            "Statut": h2h.get(key, {}).get("status", ""),
            "Bookmakers compares": h2h.get(key, {}).get("bookmakers_compared", 0),
        }
        for label, key in labels
    ]


def _totals_summary_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    totals = summary.get("totals", {}) if isinstance(summary, dict) else {}
    rows: list[dict[str, Any]] = []
    for point, data in totals.items():
        for label, key in [("Over", "over_best"), ("Under", "under_best")]:
            best = data.get(key, {}) if isinstance(data, dict) else {}
            rows.append(
                {
                    "Seuil": point,
                    "Selection": label,
                    "Meilleure cote": best.get("best_price", ""),
                    "Bookmaker": best.get("bookmaker_title", ""),
                    "Mise a jour": best.get("last_update", ""),
                    "Statut": best.get("status", ""),
                }
            )
    return rows


def _suggest_history_file(country: str) -> Path | None:
    mapping = {"Norway": "NOR.csv", "Sweden": "SWE.csv", "Finland": "FIN.csv", "Iceland": "ISL.csv"}
    filename = mapping.get(country)
    if not filename:
        return None
    candidate = ROOT / filename
    return candidate if candidate.exists() else None


def preparation_tab() -> None:
    st.subheader("Preparation")
    selected = st.date_input("Date", value=date.fromisoformat(st.session_state["selected_date"]))
    st.session_state["selected_date"] = selected.isoformat()

    uploaded = st.file_uploader("Importer fixtures CSV", type=["csv"], key="fixtures_csv")
    if uploaded is not None and st.button("Importer fixtures"):
        upload_path = ROOT / "work" / "uploaded_fixtures.csv"
        upload_path.parent.mkdir(parents=True, exist_ok=True)
        upload_path.write_bytes(uploaded.getvalue())
        fixtures, errors = import_fixtures_csv(upload_path, MATCHES_PATH)
        st.session_state["matches"] = fixtures
        st.session_state["decisions"] = _analyze_and_journal(fixtures, journal=False)
        if errors:
            st.warning("Import fixtures termine avec alertes.")
            st.write(errors)
        else:
            st.success("Fixtures importees.")

    matches = get_fixtures_by_date(st.session_state["selected_date"], MATCHES_PATH)
    duplicates = detect_duplicate_fixtures(matches)
    if duplicates:
        st.warning(f"Doublon possible detecte: {duplicates}")
    _safe_dataframe(_preparation_rows(matches), width="stretch", hide_index=True)

    with st.form("fixture_form"):
        st.write("Ajouter ou modifier un match")
        col1, col2, col3 = st.columns(3)
        match_id = col1.text_input("match_id")
        fixture_date = col2.text_input("date", value=st.session_state["selected_date"])
        match_time = col3.text_input("match_time", placeholder="18:00")
        col4, col5, col6 = st.columns(3)
        country = col4.text_input("country")
        competition = col5.text_input("competition")
        status = col6.selectbox("status", ["SCHEDULED", "LIVE", "FINISHED", "POSTPONED", "CANCELLED", "UNKNOWN"])
        col7, col8 = st.columns(2)
        home_team = col7.text_input("home_team")
        away_team = col8.text_input("away_team")
        source = st.text_input("source", value="manual")
        notes = st.text_area("notes")
        submitted = st.form_submit_button("Enregistrer fixture")
    if submitted:
        try:
            upsert_fixture(
                {
                    "match_id": match_id,
                    "date": fixture_date,
                    "match_time": match_time,
                    "country": country,
                    "competition": competition,
                    "home_team": home_team,
                    "away_team": away_team,
                    "status": status,
                    "source": source,
                    "notes": notes,
                },
                MATCHES_PATH,
            )
        except (FixtureError, KeyError, ValueError) as exc:
            st.error(str(exc))
        else:
            _refresh_matches()
            st.success("Fixture enregistree.")

    delete_col, clear_col = st.columns(2)
    with delete_col:
        delete_id = st.text_input("match_id a supprimer")
        confirm_delete = st.checkbox("Confirmer suppression fixture")
        if st.button("Supprimer match de la journee"):
            if not confirm_delete:
                st.warning("Cochez la confirmation avant suppression.")
            else:
                deleted = delete_fixture(delete_id, MATCHES_PATH)
                _refresh_matches()
                st.success("Fixture supprimee." if deleted else "Aucune fixture supprimee.")
    with clear_col:
        confirm_clear_day = st.checkbox("Confirmer vidage fixtures de la date")
        if st.button("Vider fixtures de la journee"):
            if not confirm_clear_day:
                st.warning("Cochez la confirmation avant vidage.")
            else:
                removed = clear_fixtures_for_date(st.session_state["selected_date"], MATCHES_PATH)
                _refresh_matches()
                st.success(f"{removed} fixture(s) supprimee(s) pour la date.")

    if st.button("Recalculer shortlist", type="primary"):
        st.session_state["decisions"] = _analyze_and_journal(get_fixtures_by_date(st.session_state["selected_date"], MATCHES_PATH), journal=True)
        st.success("Shortlist et scoring recalcules. Decisions journalisees.")


def prematch_stats_tab() -> None:
    st.subheader("Stats pre-match")
    matches = st.session_state["matches"]
    _safe_dataframe(_prematch_rows(matches), width="stretch", hide_index=True)

    uploaded = st.file_uploader("Importer prematch_stats.csv", type=["csv"], key="prematch_csv")
    if uploaded is not None and st.button("Importer CSV pre-match"):
        upload_path = ROOT / "work" / "uploaded_prematch_stats.csv"
        upload_path.parent.mkdir(parents=True, exist_ok=True)
        upload_path.write_bytes(uploaded.getvalue())
        merged, errors = import_prematch_stats_csv(upload_path, MATCHES_PATH)
        st.session_state["matches"] = merged
        st.session_state["decisions"] = _analyze_and_journal(merged, journal=False)
        if errors:
            st.warning("Import termine avec alertes.")
            st.write(errors)
        else:
            st.success("Stats pre-match importees.")

    st.markdown("### Import flexible CSV")
    flexible_file = st.file_uploader("Importer CSV externe heterogene", type=["csv"], key="flexible_stats_csv")
    flexible_path_text = st.text_input("Ou chemin local CSV externe", value="")
    import_mode = st.radio(
        "Mode import flexible",
        ["Mettre a jour les champs vides uniquement", "Remplacer les stats existantes"],
        horizontal=True,
    )
    create_backup = st.checkbox("Creer une copie de sauvegarde avant import", value=True)
    if flexible_file is not None or flexible_path_text:
        flexible_path = ROOT / "work" / "uploaded_external_stats.csv"
        if flexible_file is not None:
            flexible_path.parent.mkdir(parents=True, exist_ok=True)
            flexible_path.write_bytes(flexible_file.getvalue())
        else:
            flexible_path = Path(flexible_path_text)
        preview_result = import_external_stats_csv(flexible_path)
        st.write("Colonnes detectees")
        st.write(preview_result["headers"])
        st.write("Mapping suggere")
        st.json(preview_result["mapping"])
        st.write("Preview normalisee")
        st.json(build_import_preview(preview_result["rows"], preview_result["mapping"]))
        if preview_result["errors"]:
            st.error(preview_result["errors"])
        if preview_result["warnings"]:
            st.warning(preview_result["warnings"])
        if st.button("Importer les stats validees"):
            result = import_flexible_prematch_stats_csv(
                flexible_path,
                MATCHES_PATH,
                preview_only=False,
                fill_empty_only=import_mode.startswith("Mettre"),
                replace_existing=import_mode.startswith("Remplacer"),
                create_backup=create_backup,
            )
            _refresh_matches()
            st.success(summarize_import_result(result))
            if result.get("report_path"):
                st.success(f"Rapport import: {result['report_path']}")
        if st.button("Annuler import"):
            st.info("Import annule. Aucune donnee modifiee.")

    st.markdown("### Historiques locaux gratuits")
    st.caption("Football-Data.co.uk local : historiques uniquement. Les cotes historiques ne remplacent jamais les cotes actuelles.")
    local_status = build_local_history_status()
    local_cols = st.columns(5)
    local_cols[0].metric("Fichiers", local_status.get("files", 0))
    local_cols[1].metric("Matchs normalises", local_status.get("matches", 0))
    local_cols[2].metric("Pays", len(local_status.get("countries", [])))
    local_cols[3].metric("Competitions", local_status.get("leagues", 0))
    local_cols[4].metric("Cotes historiques", local_status.get("historical_odds", 0))
    action_cols = st.columns(3)
    if action_cols[0].button("Scanner les fichiers historiques", width="stretch"):
        scan = scan_local_history(ROOT / "data" / "football_data_history" / "raw", write_manifest=True)
        st.session_state["local_history_scan"] = scan
        st.success(f"{scan.get('files_detected', 0)} fichier(s) detecte(s).")
    if action_cols[1].button("Importer / actualiser les historiques", width="stretch"):
        result = import_local_history(ROOT / "data" / "football_data_history" / "raw")
        st.session_state["local_history_import"] = result
        st.success(f"{result.get('matches_normalized', 0)} match(s) normalise(s). SOFTWARE_APPROVED = 0.")
    if action_cols[2].button("Verifier la couverture de la journee", width="stretch"):
        day_fixtures = [
            match
            for match in load_matches(MATCHES_PATH)
            if (match.get("date") or match.get("match_date")) == st.session_state["selected_date"]
        ]
        coverage = build_local_history_coverage_report(day_fixtures)
        st.session_state["local_history_coverage"] = coverage
        st.success(f"Couverture verifiee : {coverage.get('report_path')}")
    if isinstance(st.session_state.get("local_history_scan"), dict):
        _safe_dataframe(
            [
                {
                    "fichier": entry.get("relative_path", ""),
                    "type": entry.get("workbook_type", ""),
                    "feuille": entry.get("sheet_name", ""),
                    "pays": entry.get("detected_country", ""),
                    "championnat": entry.get("detected_league", ""),
                    "lignes": entry.get("row_count", 0),
                    "statut": entry.get("import_status", ""),
                }
                for entry in st.session_state["local_history_scan"].get("manifest", [])[:300]
            ],
            width="stretch",
            hide_index=True,
        )
    if isinstance(st.session_state.get("local_history_coverage"), dict):
        st.write("Couverture des matchs selectionnes")
        _safe_dataframe(st.session_state["local_history_coverage"].get("coverage", []), width="stretch", hide_index=True)
    with st.expander("Details avances historiques locaux"):
        st.json(
            {
                "status": build_local_history_status(),
                "dernier_scan": st.session_state.get("local_history_scan", {}),
                "dernier_import": st.session_state.get("local_history_import", {}),
                "derniere_couverture": st.session_state.get("local_history_coverage", {}),
            }
        )

    st.markdown("### Generer stats depuis historique")
    historical_file = st.file_uploader("Importer CSV historique de championnat", type=["csv"], key="historical_stats_csv")
    historical_path_text = st.text_input("Ou chemin local CSV historique", value="")
    col_h1, col_h2, col_h3 = st.columns(3)
    global_window = col_h1.selectbox("Fenetre globale", [5, 10, 15], index=1)
    home_away_window = col_h2.selectbox("Fenetre domicile/exterieur", [3, 5, 10], index=1)
    historical_date = col_h3.text_input("Date fixtures", value=st.session_state["selected_date"])
    fill_empty_only = st.checkbox("Remplir seulement les champs vides", value=True, key="historical_fill_empty")
    replace_existing = st.checkbox("Remplacer stats existantes apres backup", value=False, key="historical_replace")
    if historical_file is not None or historical_path_text:
        historical_path = ROOT / "work" / "uploaded_historical_matches.csv"
        if historical_file is not None:
            historical_path.parent.mkdir(parents=True, exist_ok=True)
            historical_path.write_bytes(historical_file.getvalue())
        else:
            historical_path = Path(historical_path_text)
        if st.button("Previsualiser stats generees"):
            result = build_prematch_stats_from_history(
                historical_path,
                historical_date,
                MATCHES_PATH,
                preview_only=True,
                global_window=int(global_window),
                home_away_window=int(home_away_window),
            )
            st.write(
                {
                    "matchs_historiques_lus": result["historical_rows"],
                    "fixtures_traitees": result["fixtures_count"],
                    "stats_generees": result["rows_generated"],
                    "software_approved": 0,
                }
            )
            _safe_dataframe(result["generated_rows"], width="stretch", hide_index=True)
            if result["warnings"]:
                st.warning(result["warnings"])
            if result["errors"]:
                st.error(result["errors"])
        if st.button("Importer stats generees"):
            result = build_prematch_stats_from_history(
                historical_path,
                historical_date,
                MATCHES_PATH,
                preview_only=False,
                fill_empty_only=fill_empty_only,
                replace_existing=replace_existing,
                global_window=int(global_window),
                home_away_window=int(home_away_window),
            )
            _refresh_matches()
            st.success(f"{result.get('rows_imported', 0)} fixture(s) mises a jour. SOFTWARE_APPROVED = 0.")
            if result.get("report_path"):
                st.success(f"Rapport historique: {result['report_path']}")
            if result["warnings"]:
                st.warning(result["warnings"])
            if result["errors"]:
                st.error(result["errors"])

    match = _selected_match("prematch_match")
    if match is None:
        st.warning("Aucun match disponible.")
        return
    current = _prematch(match)
    profiles = prematch_profiles(current)
    profile_cols = st.columns(4)
    profile_cols[0].metric("Profil offensif", profiles["offensive_profile"])
    profile_cols[1].metric("Profil 0-0", profiles["zero_zero_profile"])
    profile_cols[2].metric("Profil nul", profiles["draw_profile"])
    profile_cols[3].metric("Qualite", profiles["data_quality"])

    with st.form("prematch_form"):
        source = st.text_input("source", value=_text(current.get("source")))
        data_quality = st.selectbox(
            "data_quality",
            ["GOOD", "MEDIUM", "LOW", "INCOMPLETE"],
            index=_quality_index(current.get("data_quality")),
        )
        values: dict[str, Any] = {"source": source, "data_quality": data_quality}
        numeric_fields = [field for field in PREMATCH_STATS_FIELDS if field not in {"match_id", "source", "data_quality", "notes"}]
        for start in range(0, len(numeric_fields), 3):
            cols = st.columns(3)
            for col, field in zip(cols, numeric_fields[start : start + 3]):
                values[field] = col.text_input(field, value=_text(current.get(field)))
        notes = st.text_area("notes", value=_text(current.get("notes")))
        values["notes"] = notes
        submitted = st.form_submit_button("Enregistrer stats pre-match")
    if submitted:
        try:
            upsert_prematch_stats(str(match["match_id"]), values, MATCHES_PATH)
        except (PrematchStatsError, KeyError, ValueError) as exc:
            st.error(str(exc))
        else:
            _refresh_matches()
            st.success("Stats pre-match enregistrees.")

    if st.button("Recalculer scores avec stats"):
        _refresh_matches()
        st.success("Scores recalcules avec les stats pre-match disponibles.")


def odds_tab() -> None:
    st.subheader("Cotes auto")
    config = load_odds_config()
    cols = st.columns(4)
    cols[0].metric("Provider configure", config.provider)
    cols[1].metric("Cle API", "presente" if config.api_key_present else "absente")
    cols[2].metric("Lecture seule", str(config.read_only))
    cols[3].metric("Mode", config.update_mode)
    st.info("Les cotes automatiques alimentent seulement le marche. La saisie manuelle reste prioritaire.")

    provider = st.selectbox("Provider", ODDS_PROVIDER_ALLOWED, index=ODDS_PROVIDER_ALLOWED.index(config.provider))
    if st.button("Previsualiser les cotes"):
        st.json(preview_odds_for_matches(provider=provider, path=MATCHES_PATH))
    if st.button("Rafraichir les cotes"):
        result = refresh_odds_for_matches(provider=provider, path=MATCHES_PATH, apply_to_matches=True)
        _refresh_matches()
        st.success(f"Snapshot: {result.get('snapshot_path', '')}")
        if result.get("warnings"):
            st.warning(result["warnings"])
        if result.get("errors"):
            st.error(result["errors"])

    uploaded = st.file_uploader("Importer cotes depuis CSV", type=["csv"], key="odds_csv")
    if uploaded is not None:
        upload_path = ROOT / "work" / "uploaded_odds_feed.csv"
        upload_path.parent.mkdir(parents=True, exist_ok=True)
        upload_path.write_bytes(uploaded.getbuffer())
        if st.button("Importer cotes CSV validees"):
            result = refresh_odds_for_matches(provider="csv", csv_path=upload_path, path=MATCHES_PATH, apply_to_matches=True)
            _refresh_matches()
            st.success(f"Cotes CSV appliquees: {result.get('applied_count', 0)}")
            st.json({key: result.get(key) for key in ["status", "snapshot_path", "log_path", "warnings", "errors", "software_approved"]})

    st.markdown("### Dernier snapshot")
    snapshot = latest_odds_snapshot()
    st.write(snapshot.get("path", ""))
    _safe_dataframe(snapshot.get("odds", [])[:50], width="stretch", hide_index=True)
    st.markdown("### Logs recuperation")
    _safe_dataframe(odds_fetch_logs(), width="stretch", hide_index=True)
    st.markdown("### Cotes appliquees aux matchs")
    _safe_dataframe(_auto_odds_rows(st.session_state["matches"]), width="stretch", hide_index=True)


def today_matches_tab() -> None:
    st.subheader("Matchs du jour")
    selected = st.date_input("Date matchs du jour", value=date.fromisoformat(st.session_state["selected_date"]), key="today_date")
    st.session_state["selected_date"] = selected.isoformat()
    matches = get_fixtures_by_date(st.session_state["selected_date"], MATCHES_PATH)
    reliability_index = _reliability_index()
    rows = _today_rows(matches, reliability_index)
    _today_summary_panel(rows, matches)
    display_mode = st.radio("Mode d'affichage", ["Compact", "Detaille"], horizontal=True)
    only_actionable = st.checkbox("Signaux a verifier humainement", value=False)
    filters = st.columns(6)
    country_filter = filters[0].selectbox("Pays", [""] + sorted({row["Pays"] for row in rows if row["Pays"]}))
    competition_filter = filters[1].selectbox("Competition", [""] + sorted({row["Competition"] for row in rows if row["Competition"]}))
    status_filter = filters[2].selectbox("Statut", [""] + sorted({row["Statut"] for row in rows if row["Statut"]}))
    priority_filter = filters[3].selectbox("Priorite", ["", "PRIORITY", "NORMAL", "LOW_INFO"])
    decision_filter = filters[4].selectbox("Decision", [""] + sorted({row["_decision_code"] for row in rows if row["_decision_code"]}))
    strategy_filter = filters[5].selectbox(
        "Strategie", ["Toutes strategies", "LAY_00", "LAY_DRAW", "UNDER_05_HT", "OVER_25", "UNDER_25", "BTTS_YES", "BTTS_NO"]
    )
    strategy_code = "" if strategy_filter == "Toutes strategies" else strategy_filter
    rows = [
        row
        for row in rows
        if (not country_filter or row["Pays"] == country_filter)
        and (not competition_filter or row["Competition"] == competition_filter)
        and (not status_filter or row["Statut"] == status_filter)
        and (not priority_filter or row["Priorite"] == priority_filter)
        and (not decision_filter or row["_decision_code"] == decision_filter)
        and (not strategy_code or _row_strategy_interesting(row, strategy_code))
        and (not only_actionable or _row_has_actionable_signal(row))
    ]
    sort_by = st.selectbox(
        "Tri",
        [
            "heure",
            "score Lay 0-0",
            "score LTD",
            "score U0.5 HT",
            "score O2.5",
            "score U2.5",
            "score BTTS Yes",
            "score BTTS No",
            "priorite",
            "decision",
        ],
    )
    rows = _sort_today_rows(rows, sort_by)
    if len(rows) > 30:
        st.warning("Beaucoup de matchs affiches : utilisez les filtres pour eviter les erreurs de lecture. Le mode Compact est conseille.")
    st.markdown(_status_legend(), unsafe_allow_html=True)
    visible_rows = _visible_today_rows(rows, display_mode, strategy_code)
    st.markdown(_html_table(visible_rows), unsafe_allow_html=True)
    if st.button("Exporter shortlist du jour"):
        target = export_shortlist_for_date(
            st.session_state["matches"], st.session_state["selected_date"], ROOT / "data" / "shortlists", reliability_index
        )
        compact_target = export_compact_shortlist_for_date(
            st.session_state["matches"], st.session_state["selected_date"], ROOT / "data" / "shortlists", reliability_index
        )
        st.success(f"Shortlist detaillee exportee: {target}")
        st.success(f"Shortlist compacte exportee: {compact_target}")
    st.info("Meme en vert : Decision humaine obligatoire - SOFTWARE_APPROVED = 0.")


def market_tab() -> None:
    st.subheader("Saisie marche")
    match = _selected_match("market_match")
    if match is None:
        st.warning("Aucun match disponible.")
        return
    current = _manual(match, "market")
    auto_rows = _auto_odds_rows([match])
    if auto_rows:
        st.markdown("### Cotes fournisseur disponibles")
        _safe_dataframe(auto_rows, width="stretch", hide_index=True)
        st.info("Valeur retenue: saisie manuelle si presente, sinon cote fournisseur appliquee au snapshot marche.")
    with st.form("market_form"):
        col1, col2, col3 = st.columns(3)
        minute = col1.text_input("minute", value=_text(current.get("minute")))
        score = col2.text_input("score actuel", value=_text(current.get("score")), placeholder="0-0")
        source = col3.text_input("source marche", value=_text(current.get("source")))
        col4, col5, col6 = st.columns(3)
        odds_00 = col4.text_input("cote 0-0", value=_text(current.get("odds_00")))
        draw_odds = col5.text_input("cote nul", value=_text(current.get("draw_odds")))
        over_25 = col6.text_input("cote over 2,5", value=_text(current.get("over_25_odds")))
        col7, col8, col9 = st.columns(3)
        under_25 = col7.text_input("cote under 2,5", value=_text(current.get("under_25_odds")))
        btts_yes = col8.text_input("cote BTTS oui", value=_text(current.get("btts_yes_odds")))
        btts_no = col9.text_input("cote BTTS non", value=_text(current.get("btts_no_odds")))
        col10, col11 = st.columns(2)
        under_05_ht = col10.text_input("cote under 0,5 HT", value=_text(current.get("under_05_ht_odds")))
        over_05_ht = col11.text_input("cote over 0,5 HT", value=_text(current.get("over_05_ht_odds")))
        notes = st.text_area("notes", value=_text(current.get("notes")))
        submitted = st.form_submit_button("Enregistrer marche")
    if submitted:
        try:
            upsert_manual_market(
                str(match["match_id"]),
                {
                    "minute": minute,
                    "score": score,
                    "odds_00": odds_00,
                    "draw_odds": draw_odds,
                    "over_25_odds": over_25,
                    "under_25_odds": under_25,
                    "btts_yes_odds": btts_yes,
                    "btts_no_odds": btts_no,
                    "under_05_ht_odds": under_05_ht,
                    "over_05_ht_odds": over_05_ht,
                    "source": source,
                    "notes": notes,
                },
                MATCHES_PATH,
            )
        except (InputValidationError, KeyError, ValueError) as exc:
            st.error(str(exc))
        else:
            _refresh_matches()
            st.success("Donnees marche enregistrees et normalisees.")
    confirm_clear = st.checkbox("Confirmer l'effacement du marche de ce match", key="clear_market_confirm")
    if st.button("Effacer marche du match"):
        if not confirm_clear:
            st.warning("Cochez la confirmation avant d'effacer le marche.")
        else:
            try:
                clear_manual_market(str(match["match_id"]), MATCHES_PATH)
            except KeyError as exc:
                st.error(str(exc))
            else:
                _refresh_matches()
                st.success("Marche du match efface.")


def live_tab() -> None:
    st.subheader("Saisie live")
    st.info("Under 0,5 HT et Over/Under 2,5 dependent fortement du rythme, du score et de la minute.")
    st.info("BTTS depend fortement de l'activite offensive des deux equipes, pas seulement du nombre total d'occasions.")
    match = _selected_match("live_match")
    if match is None:
        st.warning("Aucun match disponible.")
        return
    current = _manual(match, "live")
    with st.form("live_form"):
        col1, col2, col3 = st.columns(3)
        minute = col1.text_input("minute", value=_text(current.get("minute")))
        score = col2.text_input("score", value=_text(current.get("score")), placeholder="0-0")
        tempo = col3.selectbox("tempo", ["LOW", "MEDIUM", "HIGH"], index=_level_index(current.get("tempo")))
        col4, col5, col6 = st.columns(3)
        pressure = col4.selectbox("pressure", ["LOW", "MEDIUM", "HIGH"], index=_level_index(current.get("pressure")))
        home_shots = col5.text_input("tirs domicile", value=_text(current.get("home_shots")))
        away_shots = col6.text_input("tirs exterieur", value=_text(current.get("away_shots")))
        col7, col8, col9 = st.columns(3)
        home_sot = col7.text_input("tirs cadres domicile", value=_text(current.get("home_shots_on_target")))
        away_sot = col8.text_input("tirs cadres exterieur", value=_text(current.get("away_shots_on_target")))
        home_corners = col9.text_input("corners domicile", value=_text(current.get("home_corners")))
        col10, col11, col12 = st.columns(3)
        away_corners = col10.text_input("corners exterieur", value=_text(current.get("away_corners")))
        home_da = col11.text_input("attaques dangereuses domicile", value=_text(current.get("home_dangerous_attacks")))
        away_da = col12.text_input("attaques dangereuses exterieur", value=_text(current.get("away_dangerous_attacks")))
        col13, col14, col15 = st.columns(3)
        home_pos = col13.text_input("possession domicile", value=_text(current.get("home_possession")))
        away_pos = col14.text_input("possession exterieur", value=_text(current.get("away_possession")))
        home_yellow = col15.text_input("cartons jaunes domicile", value=_text(current.get("home_yellow_cards")))
        col16, col17, col18 = st.columns(3)
        away_yellow = col16.text_input("cartons jaunes exterieur", value=_text(current.get("away_yellow_cards")))
        home_red = col17.text_input("cartons rouges domicile", value=_text(current.get("home_red_cards")))
        away_red = col18.text_input("cartons rouges exterieur", value=_text(current.get("away_red_cards")))
        penalty_risk = st.checkbox("penalty risk / situation VAR dangereuse", value=bool(current.get("penalty_risk")))
        notes = st.text_area("notes live", value=_text(current.get("notes")))
        submitted = st.form_submit_button("Enregistrer live")
    if submitted:
        try:
            upsert_manual_live(
                str(match["match_id"]),
                {
                    "minute": minute,
                    "score": score,
                    "home_shots": home_shots,
                    "away_shots": away_shots,
                    "home_shots_on_target": home_sot,
                    "away_shots_on_target": away_sot,
                    "home_corners": home_corners,
                    "away_corners": away_corners,
                    "home_dangerous_attacks": home_da,
                    "away_dangerous_attacks": away_da,
                    "home_possession": home_pos,
                    "away_possession": away_pos,
                    "home_yellow_cards": home_yellow,
                    "away_yellow_cards": away_yellow,
                    "home_red_cards": home_red,
                    "away_red_cards": away_red,
                    "tempo": tempo,
                    "pressure": pressure,
                    "penalty_risk": penalty_risk,
                    "notes": notes,
                },
                MATCHES_PATH,
            )
        except (InputValidationError, KeyError, ValueError) as exc:
            st.error(str(exc))
        else:
            _refresh_matches()
            st.success("Donnees live enregistrees. Decision du match recalculee.")
    confirm_clear = st.checkbox("Confirmer l'effacement du live de ce match", key="clear_live_confirm")
    if st.button("Effacer live du match"):
        if not confirm_clear:
            st.warning("Cochez la confirmation avant d'effacer le live.")
        else:
            try:
                clear_manual_live(str(match["match_id"]), MATCHES_PATH)
            except KeyError as exc:
                st.error(str(exc))
            else:
                _refresh_matches()
                st.success("Live du match efface.")


def decision_tab() -> None:
    st.subheader("Decision")
    match = _selected_match("decision_match")
    if match is None:
        st.warning("Aucun match disponible.")
        return
    reliability_index = _reliability_index()
    strategies = analyze_strategies(match, reliability_index=reliability_index)
    _top_watch_decision_card(strategies)
    _reliability_context_block(match, strategies, reliability_index)
    st.markdown("### Bloc 1 - Contexte match")
    _safe_dataframe(
        [
            {
                "date": match.get("match_date", ""),
                "heure": match.get("kickoff_time", ""),
                "competition": match.get("competition", ""),
                "pays": match.get("country", ""),
                "domicile": match.get("home_team", ""),
                "exterieur": match.get("away_team", ""),
                "statut": match.get("status", ""),
                "minute live": _current_minute(match),
                "score live": _current_score(match),
            }
        ],
        width="stretch",
        hide_index=True,
    )
    st.markdown("### Bloc 2 - Statistiques pre-match")
    _prematch_decision_block(match)
    st.markdown("### Bloc 3 - Marche auto")
    auto_rows = _auto_odds_rows([match])
    if auto_rows:
        _safe_dataframe(auto_rows, width="stretch", hide_index=True)
    else:
        st.info("Aucune cote fournisseur appliquee a ce match.")
    st.markdown("### Bloc 4 - Lay 0-0")
    _strategy_block(strategies["LAY_0_0"])
    st.markdown("### Bloc 5 - Lay The Draw")
    _strategy_block(strategies["LAY_THE_DRAW"])
    st.markdown("### Bloc 6 - Strategie Under 0,5 HT")
    _strategy_block(strategies["UNDER_05_HT"])
    st.markdown("### Bloc 7 - Strategie Over 2,5")
    _strategy_block(strategies["OVER_25"])
    st.markdown("### Bloc 8 - Strategie Under 2,5")
    _strategy_block(strategies["UNDER_25"])
    st.markdown("### Bloc 9 - Strategie BTTS Yes")
    _strategy_block(strategies["BTTS_YES"])
    st.markdown("### Bloc 10 - Strategie BTTS No")
    _strategy_block(strategies["BTTS_NO"])
    st.markdown("### Bloc 11 - Securite")
    st.warning(
        f"SOFTWARE_APPROVED = {SOFTWARE_APPROVED} | aucune mise automatique | "
        "decision humaine obligatoire | verifier visuellement le match avant toute action"
    )
    _human_decision_form(match, strategies)


def journal_tab() -> None:
    st.subheader("Journal")
    rows = _journal_rows(read_journal(JOURNAL_PATH))
    filters = st.columns(4)
    date_filter = filters[0].text_input("date", placeholder="YYYY-MM-DD")
    strategy_filter = filters[1].selectbox(
        "strategie", ["", "LAY_00", "LAY_DRAW", "LAY_0_0", "LAY_THE_DRAW", "UNDER_05_HT", "OVER_25", "UNDER_25", "BTTS_YES", "BTTS_NO"]
    )
    human_filter = filters[2].selectbox("decision humaine", ["", "NOT_PLAYED", "PLAYED", "WATCHED_ONLY"])
    result_filter = filters[3].selectbox("resultat", ["", "PENDING", "RESULT_PENDING", "WON", "LOST", "VOID"])
    filtered = [
        row
        for row in rows
        if (not date_filter or str(row.get("date", "")).startswith(date_filter))
        and (not strategy_filter or row.get("strategie") == strategy_filter)
        and (not human_filter or row.get("decision humaine") == human_filter)
        and (not result_filter or row.get("resultat") == result_filter)
    ]
    _safe_dataframe(filtered, width="stretch", hide_index=True)


def history_tab() -> None:
    st.subheader("Historique")
    rows = read_journal(JOURNAL_PATH)
    filtered = _history_filters(rows, "history")
    report = build_history_report(filtered)
    _history_summary_panel(filtered, report)
    st.write("Bilan par strategie")
    _safe_dataframe(_group_rows(analyze_by_strategy(filtered)), width="stretch", hide_index=True)
    st.write("Faux positifs")
    _safe_dataframe(detect_false_positives(filtered), width="stretch", hide_index=True)
    st.write("Bons NO_BET observes")
    _safe_dataframe(detect_good_no_bets(filtered), width="stretch", hide_index=True)
    st.write("WATCH_ONLY a revoir")
    _safe_dataframe(detect_watch_only_candidates(filtered), width="stretch", hide_index=True)
    if st.button("Generer rapport historique"):
        markdown_path, csv_path, _ = generate_history_report_files(filtered, report_date=st.session_state["selected_date"], output_dir=ROOT / "data" / "reports")
        st.success(f"Rapport genere: {markdown_path}")
        st.success(f"CSV genere: {csv_path}")
    st.json(report["global"])


def reliability_tab() -> None:
    st.subheader("Fiabilite")
    rows = read_journal(JOURNAL_PATH)
    filtered = _history_filters(rows, "reliability")
    strategy_values = sorted({str(row.get("strategy", "")) for row in filtered if row.get("strategy")})
    country_values = sorted({str(row.get("country", "")) for row in filtered if row.get("country")})
    competition_values = sorted({str(row.get("competition", "")) for row in filtered if row.get("competition")})
    filters = st.columns(3)
    strategy_filter = filters[0].selectbox("strategie fiabilite", [""] + strategy_values)
    country_filter = filters[1].selectbox("pays fiabilite", [""] + country_values)
    competition_filter = filters[2].selectbox("competition fiabilite", [""] + competition_values)
    filtered = [
        row
        for row in filtered
        if (not strategy_filter or row.get("strategy") == strategy_filter)
        and (not country_filter or row.get("country") == country_filter)
        and (not competition_filter or row.get("competition") == competition_filter)
    ]
    report = build_reliability_report(filtered)
    st.write("Fiabilite par strategie")
    _safe_dataframe(_reliability_rows(report["by_strategy"]), width="stretch", hide_index=True)
    st.write("Fiabilite par pays")
    _safe_dataframe(_reliability_rows(report["by_country"]), width="stretch", hide_index=True)
    st.write("Fiabilite par competition")
    _safe_dataframe(_reliability_rows(report["by_competition"]), width="stretch", hide_index=True)
    st.write("Fiabilite pays + strategie")
    _safe_dataframe(_reliability_rows(report["by_country_strategy"]), width="stretch", hide_index=True)
    st.write("Fiabilite competition + strategie")
    _safe_dataframe(_reliability_rows(report["by_competition_strategy"]), width="stretch", hide_index=True)
    st.write("Contextes a eviter")
    _safe_dataframe(report["contexts_to_avoid"], width="stretch", hide_index=True)
    st.write("Contextes avec donnees insuffisantes")
    _safe_dataframe(report["insufficient_data_contexts"], width="stretch", hide_index=True)
    if st.button("Generer rapport de fiabilite"):
        markdown_path, csv_path, _ = generate_reliability_report_files(
            filtered, report_date=st.session_state["selected_date"], output_dir=ROOT / "data" / "reports"
        )
        st.success(f"Rapport fiabilite genere: {markdown_path}")
        st.success(f"CSV fiabilite genere: {csv_path}")
    st.warning("Fiabilite = indicateur de prudence. Ce n'est jamais une validation.")


def summary_tab() -> None:
    st.subheader("Bilan")
    fixtures_for_summary = get_fixtures_by_date(st.session_state["selected_date"], MATCHES_PATH)
    if st.button("Generer bilan du jour", type="primary"):
        st.session_state["summary"] = summarize_journal(str(JOURNAL_PATH), fixtures_for_summary)
    summary = st.session_state.get("summary") or summarize_journal(str(JOURNAL_PATH), fixtures_for_summary)
    cols = st.columns(4)
    cols[0].metric("Matchs analyses", summary["matches_analyzed"])
    cols[1].metric("Matchs shortlistes", summary["matches_shortlisted"])
    cols[2].metric("PLAYED", summary["played"])
    cols[3].metric("P/L total", summary["profit_loss_total"])
    cols = st.columns(4)
    cols[0].metric("WATCHED_ONLY", summary["watched_only"])
    cols[1].metric("NOT_PLAYED", summary["not_played"])
    cols[2].metric("Gagnants", summary["winners"])
    cols[3].metric("Perdants", summary["losers"])
    cols = st.columns(4)
    cols[0].metric("ROI", summary["roi"])
    cols[1].metric("NO_BET", summary["no_bet"])
    cols[2].metric("BET_POSSIBLE", summary["bet_possible_human_decision"])
    cols[3].metric("safety_ok", str(summary["safety_ok"]))
    fixture_cols = st.columns(4)
    fixture_cols[0].metric("Fixtures du jour", summary["fixtures_total"])
    fixture_cols[1].metric("Fixtures prioritaires", summary["fixtures_priority"])
    fixture_cols[2].metric("Avec stats", summary["fixtures_with_prematch_stats"])
    fixture_cols[3].metric("Sans stats", summary["fixtures_without_prematch_stats"])
    fixture_cols = st.columns(4)
    fixture_cols[0].metric("Marche saisi", summary["fixtures_with_market"])
    fixture_cols[1].metric("Live saisi", summary["fixtures_with_live"])
    fixture_cols[2].metric("Fixtures shortlistees", summary["fixtures_shortlisted"])
    st.write("Bilan par strategie")
    st.json(summary["by_strategy"])
    st.write("Under 0,5 HT")
    under_cols = st.columns(4)
    under_cols[0].metric("Signaux", summary["under_05_ht_signals"])
    under_cols[1].metric("WATCH_ONLY", summary["under_05_ht_watch_only"])
    under_cols[2].metric("FINAL_CHECK", summary["under_05_ht_final_check_required"])
    under_cols[3].metric("PLAYED", summary["under_05_ht_played"])
    under_cols = st.columns(2)
    under_cols[0].metric("P/L U0.5 HT", summary["under_05_ht_profit_loss"])
    under_cols[1].metric("ROI U0.5 HT", summary["under_05_ht_roi"])
    st.write("Over / Under 2,5")
    ou_cols = st.columns(4)
    ou_cols[0].metric("Signaux O2.5", summary["over_25_signals"])
    ou_cols[1].metric("PLAYED O2.5", summary["over_25_played"])
    ou_cols[2].metric("P/L O2.5", summary["over_25_profit_loss"])
    ou_cols[3].metric("ROI O2.5", summary["over_25_roi"])
    ou_cols = st.columns(4)
    ou_cols[0].metric("Signaux U2.5", summary["under_25_signals"])
    ou_cols[1].metric("PLAYED U2.5", summary["under_25_played"])
    ou_cols[2].metric("P/L U2.5", summary["under_25_profit_loss"])
    ou_cols[3].metric("ROI U2.5", summary["under_25_roi"])
    st.write("Cas Over/Under 2,5 invalides ou bloques")
    st.json(
        {
            "over_25_live_danger_invalidated": summary["over_25_live_danger_invalidated"],
            "over_25_market_missing": summary["over_25_market_missing"],
            "over_25_stats_incomplete": summary["over_25_stats_incomplete"],
            "under_25_live_danger_invalidated": summary["under_25_live_danger_invalidated"],
            "under_25_market_missing": summary["under_25_market_missing"],
            "under_25_stats_incomplete": summary["under_25_stats_incomplete"],
        }
    )
    st.write("BTTS")
    btts_cols = st.columns(4)
    btts_cols[0].metric("Signaux BTTS Yes", summary["btts_yes_signals"])
    btts_cols[1].metric("PLAYED BTTS Yes", summary["btts_yes_played"])
    btts_cols[2].metric("P/L BTTS Yes", summary["btts_yes_profit_loss"])
    btts_cols[3].metric("ROI BTTS Yes", summary["btts_yes_roi"])
    btts_cols = st.columns(4)
    btts_cols[0].metric("Signaux BTTS No", summary["btts_no_signals"])
    btts_cols[1].metric("PLAYED BTTS No", summary["btts_no_played"])
    btts_cols[2].metric("P/L BTTS No", summary["btts_no_profit_loss"])
    btts_cols[3].metric("ROI BTTS No", summary["btts_no_roi"])
    st.write("Cas BTTS invalides ou bloques")
    st.json(
        {
            "btts_yes_live_danger_invalidated": summary["btts_yes_live_danger_invalidated"],
            "btts_yes_market_missing": summary["btts_yes_market_missing"],
            "btts_yes_stats_incomplete": summary["btts_yes_stats_incomplete"],
            "btts_no_live_danger_invalidated": summary["btts_no_live_danger_invalidated"],
            "btts_no_market_missing": summary["btts_no_market_missing"],
            "btts_no_stats_incomplete": summary["btts_no_stats_incomplete"],
        }
    )
    st.write("Stats pre-match par qualite")
    quality_cols = st.columns(4)
    quality_cols[0].metric("GOOD", summary["prematch_stats_good"])
    quality_cols[1].metric("MEDIUM", summary["prematch_stats_medium"])
    quality_cols[2].metric("LOW", summary["prematch_stats_low"])
    quality_cols[3].metric("INCOMPLETE", summary["prematch_stats_incomplete"])
    st.write("Performance par data_quality")
    st.json(summary["performance_by_data_quality"])
    st.write("Decisions sans stats suffisantes")
    _safe_dataframe(summary["decisions_without_sufficient_stats"], width="stretch", hide_index=True)
    st.write("BET_POSSIBLE_HUMAN_DECISION non joues")
    _safe_dataframe(summary["bet_possible_human_decision_not_played"], width="stretch", hide_index=True)
    st.write("NO_BET observes avec resultat")
    _safe_dataframe(summary["no_bet_observation_results"], width="stretch", hide_index=True)
    st.json(summary)
    st.success(f"software_approved_values = {summary['software_approved_values']}")


def diagnostics_tab() -> None:
    st.subheader("Diagnostics")
    report = build_diagnostics_report(ROOT, write_report=False)
    cols = st.columns(4)
    cols[0].metric("Statut environnement", report["status"])
    cols[1].metric("SOFTWARE_APPROVED", report["safety"]["software_approved"])
    cols[2].metric("ODDS_READ_ONLY", str(report["safety"]["odds_read_only"]))
    cols[3].metric("Provider odds", load_odds_config().provider)
    _safe_dataframe(report["checks"], width="stretch", hide_index=True)
    st.write("Dernier log odds")
    logs = odds_fetch_logs()
    _safe_dataframe(logs[-5:], width="stretch", hide_index=True)
    latest_reports = sorted((ROOT / "data" / "reports").glob("*.md"))
    st.write(f"Dernier rapport: {latest_reports[-1] if latest_reports else 'aucun'}")

    col1, col2, col3 = st.columns(3)
    if col1.button("Generer diagnostic"):
        written = build_diagnostics_report(ROOT, write_report=True)
        st.success(f"Diagnostic genere: {written['report_path']}")
        st.json(written)
    if col2.button("Audit donnees"):
        audit = build_data_audit_report(ROOT, audit_date=st.session_state["selected_date"], write_report=True)
        st.success(f"Audit genere: {audit['report_path']}")
        st.json(audit)
    if col3.button("Creer backup"):
        backup = create_project_backup(ROOT)
        st.success(f"Backup cree: {backup['backup_dir']}")
        st.json(backup)
    st.warning("Maintenance uniquement. Aucune mise automatique. SOFTWARE_APPROVED = 0.")


def _refresh_matches() -> None:
    st.session_state["matches"] = load_matches(MATCHES_PATH)
    st.session_state["decisions"] = _analyze_and_journal(st.session_state["matches"], journal=False)


def _selected_match(key: str) -> dict[str, Any] | None:
    matches = st.session_state["matches"]
    if not matches:
        return None
    labels = {_match_label(match): match for match in matches}
    selected = st.selectbox("Match", list(labels.keys()), key=key)
    return labels[selected]


def _preparation_rows(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for match in matches:
        rows.append(
            {
                "Heure": _fixture_time(match),
                "Pays": match.get("country", ""),
                "Competition": match.get("competition", ""),
                "Match": _match_label(match),
                "Statut": match.get("status", ""),
                "Priorite": fixture_priority(match),
                "Source": match.get("source", ""),
                "Notes": match.get("notes", ""),
                "Derniere mise a jour": match.get("updated_at", ""),
            }
        )
    return rows


def _prematch_rows(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for match in matches:
        stats = _prematch(match)
        profiles = prematch_profiles(stats)
        rows.append(
            {
                "match_id": match.get("match_id", ""),
                "match": _match_label(match),
                "source": stats.get("source", ""),
                "data_quality": stats.get("data_quality", "INCOMPLETE"),
                "over_15_rate": stats.get("over_15_rate", ""),
                "over_25_rate": stats.get("over_25_rate", ""),
                "btts_rate": stats.get("btts_rate", ""),
                "zero_zero_rate": stats.get("zero_zero_rate", ""),
                "first_half_goal_rate": stats.get("first_half_goal_rate", ""),
                "draw_rate": stats.get("draw_rate", ""),
                "profil offensif": profiles["offensive_profile"],
                "profil 0-0": profiles["zero_zero_profile"],
                "profil nul": profiles["draw_profile"],
            }
        )
    return rows


def _auto_odds_rows(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    alias_fields = {
        "draw_odds",
        "over_25_odds",
        "under_25_odds",
        "btts_yes_odds",
        "btts_no_odds",
        "under_05_ht_odds",
        "over_05_ht_odds",
    }
    for match in matches:
        auto_market = match.get("auto_market", {}) if isinstance(match.get("auto_market"), dict) else {}
        meta = match.get("auto_market_meta", {}) if isinstance(match.get("auto_market_meta"), dict) else {}
        manual_market = _manual(match, "market")
        for field, value in auto_market.items():
            if field in alias_fields:
                continue
            info = meta.get(field, {}) if isinstance(meta.get(field), dict) else {}
            manual_value = manual_market.get(field)
            retained = manual_value if manual_value not in (None, "") else value
            rows.append(
                {
                    "match": _match_label(match),
                    "champ": field,
                    "valeur auto": value,
                    "valeur manuelle": manual_value or "",
                    "valeur retenue": retained,
                    "source": info.get("provider", ""),
                    "bookmaker": info.get("bookmaker", ""),
                    "recuperee": info.get("fetched_at", ""),
                    "warning": info.get("warning", ""),
                }
            )
    return rows


def _auto_market_summary(match: dict[str, Any]) -> str:
    rows = _auto_odds_rows([match])
    if not rows:
        return "absent"
    warnings = [row["warning"] for row in rows if row.get("warning")]
    sources = sorted({row.get("source", "") for row in rows if row.get("source")})
    suffix = f" | {'; '.join(warnings[:2])}" if warnings else ""
    return f"{len(rows)} cote(s) | {', '.join(sources) or 'source inconnue'}{suffix}"


def _prematch_decision_block(match: dict[str, Any]) -> None:
    stats = _prematch(match)
    profiles = prematch_profiles(stats)
    positives, negatives, missing = prematch_reasons(stats)
    _safe_dataframe(
        [
            {
                "qualite": stats.get("data_quality", "INCOMPLETE"),
                "buts pour dom/ext": f"{stats.get('home_goals_for_avg', '')} / {stats.get('away_goals_for_avg', '')}",
                "buts contre dom/ext": f"{stats.get('home_goals_against_avg', '')} / {stats.get('away_goals_against_avg', '')}",
                "over 1.5": stats.get("over_15_rate", ""),
                "over 2.5": stats.get("over_25_rate", ""),
                "BTTS": stats.get("btts_rate", ""),
                "0-0": stats.get("zero_zero_rate", ""),
                "but 1ere MT": stats.get("first_half_goal_rate", ""),
                "draw_rate": stats.get("draw_rate", ""),
                "profil offensif": profiles["offensive_profile"],
                "profil 0-0": profiles["zero_zero_profile"],
                "profil nul": profiles["draw_profile"],
            }
        ],
        width="stretch",
        hide_index=True,
    )
    col1, col2, col3 = st.columns(3)
    col1.write("Raisons positives")
    col1.write(positives or ["Aucune"])
    col2.write("Raisons negatives")
    col2.write(negatives or ["Aucune"])
    col3.write("Conditions manquantes")
    col3.write(missing or ["Aucune"])


def _today_rows(matches: list[dict[str, Any]], reliability_index: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    rows = []
    for match in matches:
        strategies = analyze_strategies(match, reliability_index=reliability_index)
        lay_00 = strategies["LAY_0_0"]
        ltd = strategies["LAY_THE_DRAW"]
        under = strategies["UNDER_05_HT"]
        over_25 = strategies["OVER_25"]
        under_25 = strategies["UNDER_25"]
        btts_yes = strategies["BTTS_YES"]
        btts_no = strategies["BTTS_NO"]
        final = _most_cautious(
            [lay_00.decision, ltd.decision, under.decision, over_25.decision, under_25.decision, btts_yes.decision, btts_no.decision]
        )
        top = choose_top_watch_strategy(strategies)
        reliability = get_reliability_for_match(match, getattr(top, "strategy", ""), reliability_index)
        rows.append(
            {
                "Heure": _fixture_time(match),
                "Pays": match.get("country", ""),
                "Competition": match.get("competition", ""),
                "Match": _match_label(match),
                "Statut": match.get("status", ""),
                "Priorite": fixture_priority(match),
                "Marche auto": _auto_market_summary(match),
                "Lay 0-0": f"{lay_00.score:.0f} - {lay_00.label}",
                "LTD": f"{ltd.score:.0f} - {ltd.label}",
                "U0.5 HT": f"{under.score:.0f}",
                "Label U0.5 HT": under.label,
                "Cash-out mode": under.cashout_mode,
                "O2.5": f"{over_25.score:.0f} - {over_25.label} - {over_25.decision.value}",
                "U2.5": f"{under_25.score:.0f} - {under_25.label} - {under_25.decision.value}",
                "BTTS Yes": f"{btts_yes.score:.0f} - {btts_yes.label} - {btts_yes.decision.value}",
                "BTTS No": f"{btts_no.score:.0f} - {btts_no.label} - {btts_no.decision.value}",
                "Marche": (
                    f"{lay_00.market_status.value} / {ltd.market_status.value} / {_status_text(under.market_status)} / "
                    f"{_status_text(over_25.market_status)} / {_status_text(under_25.market_status)} / "
                    f"{_status_text(btts_yes.market_status)} / {_status_text(btts_no.market_status)}"
                ),
                "Live": (
                    f"{lay_00.live_status.value} / {ltd.live_status.value} / {_status_text(under.live_status)} / "
                    f"{_status_text(over_25.live_status)} / {_status_text(under_25.live_status)} / "
                    f"{_status_text(btts_yes.live_status)} / {_status_text(btts_no.live_status)}"
                ),
                "Risque": (
                    f"{lay_00.risk_level} / {ltd.risk_level} / {under.risk_level} / {over_25.risk_level} / "
                    f"{under_25.risk_level} / {btts_yes.risk_level} / {btts_no.risk_level}"
                ),
                "Decision": humanize_decision(final.value),
                "Derniere mise a jour": _last_update(match),
                "Top surveillance": _top_watch_label(top),
                "Fiabilite": f"{reliability['reliability_score']:.0f} - {humanize_reliability_label(reliability['reliability_label'])}",
                "_lay_00_score": lay_00.score,
                "_ltd_score": ltd.score,
                "_under_05_ht_score": under.score,
                "_over_25_score": over_25.score,
                "_under_25_score": under_25.score,
                "_btts_yes_score": btts_yes.score,
                "_btts_no_score": btts_no.score,
                "_lay_00_decision": lay_00.decision.value,
                "_ltd_decision": ltd.decision.value,
                "_under_05_ht_decision": under.decision.value,
                "_over_25_decision": over_25.decision.value,
                "_under_25_decision": under_25.decision.value,
                "_btts_yes_decision": btts_yes.decision.value,
                "_btts_no_decision": btts_no.decision.value,
                "_decision_code": final.value,
                "_top_strategy": getattr(top, "strategy", ""),
                "_top_score": getattr(top, "score", 0),
                "_top_decision": getattr(getattr(top, "decision", ""), "value", ""),
                "_top_missing": summarize_missing_conditions(getattr(top, "missing_conditions", [])) if top is not None else "",
                "_top_risks": summarize_risks(getattr(top, "risk_tags", [])) if top is not None else "",
                "_top_next_check": build_next_check_hint(top) if top is not None else "",
                "_reliability_score": reliability["reliability_score"],
                "_reliability_label": reliability["reliability_label"],
                "_reliability_warning": reliability["reliability_warning"],
                "_priority_rank": {"PRIORITY": 0, "NORMAL": 1, "LOW_INFO": 2}.get(fixture_priority(match), 3),
            }
        )
    return rows


def _today_summary_panel(rows: list[dict[str, Any]], matches: list[dict[str, Any]]) -> None:
    decisions = [row.get("_decision_code", "") for row in rows]
    approvals = {0: len(rows)}
    safety_ok = set(approvals.keys()).issubset({0})
    cols = st.columns(5)
    cols[0].metric("Fixtures du jour", len(matches))
    cols[1].metric("Matchs avec stats", sum(1 for match in matches if bool(match.get("prematch_stats"))))
    cols[2].metric("Matchs avec marche", sum(1 for match in matches if bool((match.get("manual") or {}).get("market"))))
    cols[3].metric("Matchs avec live", sum(1 for match in matches if bool((match.get("manual") or {}).get("live"))))
    cols[4].metric("safety_ok", str(safety_ok))
    cols = st.columns(6)
    for index, status in enumerate(
        [
            Status.NO_BET.value,
            Status.WATCH_ONLY.value,
            Status.WAIT_FOR_MARKET.value,
            Status.WAIT_FOR_LIVE.value,
            Status.FINAL_CHECK_REQUIRED.value,
            Status.BET_POSSIBLE_HUMAN_DECISION.value,
        ]
    ):
        cols[index].metric(humanize_decision(status), decisions.count(status))
    st.success(f"software_approved_values = {approvals}") if safety_ok else st.error(f"software_approved_values = {approvals}")


def _visible_today_rows(rows: list[dict[str, Any]], display_mode: str, strategy_code: str) -> list[dict[str, Any]]:
    if display_mode == "Compact":
        return [
            {
                "Heure": row["Heure"],
                "Pays": row["Pays"],
                "Competition": row["Competition"],
                "Match": row["Match"],
                "Top surveillance": row["Top surveillance"],
                "Fiabilite": row["Fiabilite"],
                "Decision": row["Decision"],
                "Marche auto": row["Marche auto"],
                "Marche": row["Marche"],
                "Live": row["Live"],
                "Risque": row["Risque"],
                "Priorite": row["Priorite"],
            }
            for row in rows
        ]
    if strategy_code:
        columns = _strategy_focus_columns(strategy_code)
        return [{key: row[key] for key in columns if key in row} for row in rows]
    return [{key: value for key, value in row.items() if not key.startswith("_")} for row in rows]


def _strategy_focus_columns(strategy_code: str) -> list[str]:
    columns = ["Heure", "Pays", "Competition", "Match", "Top surveillance", "Fiabilite", "Decision", "Marche auto", "Marche", "Live", "Risque", "Priorite"]
    focused = {
        "LAY_00": ["Lay 0-0"],
        "LAY_DRAW": ["LTD"],
        "UNDER_05_HT": ["U0.5 HT", "Label U0.5 HT", "Cash-out mode"],
        "OVER_25": ["O2.5"],
        "UNDER_25": ["U2.5"],
        "BTTS_YES": ["BTTS Yes"],
        "BTTS_NO": ["BTTS No"],
    }
    return columns[:4] + focused.get(strategy_code, []) + columns[4:]


def _row_strategy_interesting(row: dict[str, Any], strategy_code: str) -> bool:
    score_key, decision_key = _strategy_row_keys(strategy_code)
    return float(row.get(score_key, 0) or 0) >= 60 or row.get(decision_key) in ACTIONABLE_DECISIONS


def _row_has_actionable_signal(row: dict[str, Any]) -> bool:
    return any(
        row.get(key) in ACTIONABLE_DECISIONS
        for key in [
            "_lay_00_decision",
            "_ltd_decision",
            "_under_05_ht_decision",
            "_over_25_decision",
            "_under_25_decision",
            "_btts_yes_decision",
            "_btts_no_decision",
        ]
    )


def _strategy_row_keys(strategy_code: str) -> tuple[str, str]:
    return {
        "LAY_00": ("_lay_00_score", "_lay_00_decision"),
        "LAY_DRAW": ("_ltd_score", "_ltd_decision"),
        "UNDER_05_HT": ("_under_05_ht_score", "_under_05_ht_decision"),
        "OVER_25": ("_over_25_score", "_over_25_decision"),
        "UNDER_25": ("_under_25_score", "_under_25_decision"),
        "BTTS_YES": ("_btts_yes_score", "_btts_yes_decision"),
        "BTTS_NO": ("_btts_no_score", "_btts_no_decision"),
    }.get(strategy_code, ("_top_score", "_top_decision"))


def _top_watch_label(top: StrategyDecision | None) -> str:
    if top is None:
        return "Aucun signal principal"
    return f"{strategy_short_label(top.strategy)} | {top.score:.0f} | {humanize_decision(top.decision.value)}"


def _top_watch_decision_card(strategies: dict[str, StrategyDecision]) -> None:
    top = choose_top_watch_strategy(strategies)
    if top is None:
        st.info("Top surveillance du match : aucun signal principal.")
        return
    reason = top.positive_reasons[0] if top.positive_reasons else "signal a verifier avec les donnees disponibles"
    color = decision_color(top.decision.value)
    st.markdown(
        f"""
<div style="border-left: 5px solid {color}; padding: 0.7rem 1rem; margin: 0.6rem 0; background: #f8fafc;">
<strong>Top surveillance du match</strong><br>
Strategie principale: {humanize_strategy(top.strategy)}<br>
Score: {top.score:.0f}<br>
Decision: {humanize_decision(top.decision.value)}<br>
Raison principale: {reason}<br>
Conditions manquantes principales: {summarize_missing_conditions(top.missing_conditions)}<br>
Risques principaux: {summarize_risks(top.risk_tags or [])}<br>
Prochaine verification utile: {build_next_check_hint(top)}<br>
SOFTWARE_APPROVED = {top.software_approved}
</div>
""",
        unsafe_allow_html=True,
    )


def _reliability_context_block(
    match: dict[str, Any], strategies: dict[str, StrategyDecision], reliability_index: dict[str, Any] | None
) -> None:
    top = choose_top_watch_strategy(strategies)
    if top is None:
        return
    reliability = get_reliability_for_match(match, top.strategy, reliability_index)
    color = reliability_color(reliability["reliability_label"])
    st.markdown(
        f"""
<div style="border-left: 5px solid {color}; padding: 0.7rem 1rem; margin: 0.6rem 0; background: #f8fafc;">
<strong>Fiabilite contexte</strong><br>
Score fiabilite: {reliability['reliability_score']:.0f}<br>
Label: {humanize_reliability_label(reliability['reliability_label'])}<br>
Pays: {reliability['country']}<br>
Competition: {reliability['competition']}<br>
Strategie: {humanize_strategy(reliability['strategy'])}<br>
Taille echantillon: {reliability['sample_size']}<br>
Avertissements: {summarize_reliability_warning(reliability['reliability_warning'])}<br>
Rappel: indicateur de prudence uniquement, aucune validation.
</div>
""",
        unsafe_allow_html=True,
    )


def _strategy_block(strategy: StrategyDecision) -> None:
    color = decision_color(strategy.decision.value)
    st.markdown(
        f"""
<div style="border-left: 5px solid {color}; padding: 0.6rem 0.9rem; margin: 0.7rem 0; background: #f8fafc;">
<strong>Strategie {humanize_strategy(strategy.strategy)}</strong><br>
score: {strategy.score} | label: {strategy.label}<br>
statut marche: {_status_text(strategy.market_status)} | statut live: {_status_text(strategy.live_status)}<br>
risques: {strategy.risk_level}<br>
cashout_mode: {strategy.cashout_mode}<br>
decision: <strong style="color:{color};">{humanize_decision(strategy.decision.value)}</strong><br>
fiabilite: {strategy.reliability_score:.0f} - {humanize_reliability_label(strategy.reliability_label)}<br>
SOFTWARE_APPROVED = {strategy.software_approved}
</div>
""",
        unsafe_allow_html=True,
    )
    col1, col2 = st.columns(2)
    col1.write("Raisons positives")
    col1.write(strategy.positive_reasons or ["Aucune"])
    col2.write("Raisons negatives")
    col2.write(strategy.negative_reasons or ["Aucune"])
    st.write("Conditions manquantes")
    st.write(strategy.missing_conditions or ["Aucune"])
    if strategy.risk_tags:
        st.write("Risk tags")
        st.write(strategy.risk_tags)
    if strategy.decision_hint:
        st.write("Decision hint")
        st.write(strategy.decision_hint)


def _human_decision_form(match: dict[str, Any], strategies: dict[str, StrategyDecision]) -> None:
    with st.form("human_decision_form"):
        st.write("Journaliser ma decision")
        human_decision = st.selectbox("Decision humaine", ["NOT_PLAYED", "WATCHED_ONLY", "PLAYED"])
        strategy = st.selectbox("Strategie", ["LAY_00", "LAY_DRAW", "UNDER_05_HT", "OVER_25", "UNDER_25", "BTTS_YES", "BTTS_NO"])
        stake = st.text_input("mise", value="")
        odds_taken = st.text_input("cote prise", value="")
        result = st.selectbox("resultat ulterieur", ["PENDING", "WON", "LOST", "VOID"])
        profit_loss = st.text_input("profit_loss", value="")
        cashout_note = st.selectbox(
            "cashout_note",
            ["non applicable", "cash-out envisage", "cash-out fait manuellement", "pas de cash-out", "sortie trop tardive"],
        )
        personal_note = st.text_area("note personnelle", value="")
        submitted = st.form_submit_button("Journaliser ma decision")
    if submitted:
        try:
            normalized_stake = normalize_optional_float(stake, field_name="mise")
            normalized_odds = normalize_optional_odds(odds_taken, field_name="cote prise")
            normalized_profit_loss = normalize_optional_float(profit_loss, field_name="profit_loss")
            if human_decision == "PLAYED" and (normalized_stake is None or normalized_odds is None):
                raise InputValidationError("Pour PLAYED, la mise et la cote prise sont obligatoires.")
            strategy_key = {
                "LAY_00": "LAY_0_0",
                "LAY_DRAW": "LAY_THE_DRAW",
                "UNDER_05_HT": "UNDER_05_HT",
                "OVER_25": "OVER_25",
                "UNDER_25": "UNDER_25",
                "BTTS_YES": "BTTS_YES",
                "BTTS_NO": "BTTS_NO",
            }[strategy]
            decision = strategies[strategy_key]
            append_human_decision(
                JOURNAL_PATH,
                match_id=str(match.get("match_id")),
                match_label=_match_label(match),
                strategy=strategy,
                software_decision=decision.decision.value,
                human_decision=human_decision,
                stake=normalized_stake,
                odds_taken=normalized_odds,
                result=result,
                profit_loss=normalized_profit_loss,
                prematch_data_quality=_prematch(match).get("data_quality", "INCOMPLETE"),
                cashout_note=cashout_note,
                cashout_mode=decision.cashout_mode,
                live_status=_status_text(decision.live_status),
                risk_level=decision.risk_level,
                personal_note=personal_note,
            )
        except (InputValidationError, ValueError) as exc:
            st.error(str(exc))
        else:
            st.success("Decision humaine journalisee avec SOFTWARE_APPROVED = 0.")


def _journal_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for row in rows:
        recorded_at = str(row.get("recorded_at", ""))
        date_part, _, time_part = recorded_at.partition("T")
        result.append(
            {
                "date": date_part,
                "heure": time_part[:8],
                "created_at": row.get("created_at", recorded_at),
                "updated_at": row.get("updated_at", recorded_at),
                "match": row.get("match") or row.get("match_id", ""),
                "strategie": row.get("strategy", ""),
                "decision logiciel": row.get("software_decision") or row.get("status", ""),
                "decision humaine": row.get("human_decision", ""),
                "mise": row.get("stake", ""),
                "cote prise": row.get("odds_taken", ""),
                "resultat": row.get("result") or row.get("result_status", ""),
                "profit_loss": row.get("profit_loss", ""),
                "cashout_note": row.get("cashout_note", ""),
                "software_approved": row.get("software_approved", ""),
                "notes": row.get("notes", ""),
            }
        )
    return result


def _history_filters(rows: list[dict[str, Any]], key_prefix: str) -> list[dict[str, Any]]:
    filters = st.columns(7)
    strategy_values = sorted({str(row.get("strategy", "")) for row in rows if row.get("strategy")})
    country_values = sorted({str(row.get("country", "")) for row in rows if row.get("country")})
    competition_values = sorted({str(row.get("competition", "")) for row in rows if row.get("competition")})
    date_from = filters[0].text_input("du", placeholder="YYYY-MM-DD", key=f"{key_prefix}_date_from")
    date_to = filters[1].text_input("au", placeholder="YYYY-MM-DD", key=f"{key_prefix}_date_to")
    strategy_filter = filters[2].selectbox("strategie hist.", [""] + strategy_values, key=f"{key_prefix}_strategy")
    country_filter = filters[3].selectbox("pays hist.", [""] + country_values, key=f"{key_prefix}_country")
    competition_filter = filters[4].selectbox(
        "competition hist.", [""] + competition_values, key=f"{key_prefix}_competition"
    )
    human_filter = filters[5].selectbox(
        "decision humaine hist.", ["", "NOT_PLAYED", "PLAYED", "WATCHED_ONLY"], key=f"{key_prefix}_human"
    )
    result_filter = filters[6].selectbox(
        "resultat hist.", ["", "PENDING", "WON", "LOST", "VOID"], key=f"{key_prefix}_result"
    )
    return [
        row
        for row in rows
        if _history_row_in_period(row, date_from, date_to)
        and (not strategy_filter or row.get("strategy") == strategy_filter)
        and (not country_filter or row.get("country") == country_filter)
        and (not competition_filter or row.get("competition") == competition_filter)
        and (not human_filter or row.get("human_decision") == human_filter)
        and (not result_filter or row.get("result") == result_filter)
    ]


def _history_summary_panel(rows: list[dict[str, Any]], report: dict[str, Any]) -> None:
    played = [row for row in rows if row.get("human_decision") == "PLAYED"]
    stake_total = sum(float(row.get("stake") or 0.0) for row in played)
    profit_loss = sum(float(row.get("profit_loss") or 0.0) for row in played)
    roi = profit_loss / stake_total if stake_total > 0 else 0.0
    cols = st.columns(4)
    cols[0].metric("Total entries", len(rows))
    cols[1].metric("PLAYED", len(played))
    cols[2].metric("NOT_PLAYED", sum(1 for row in rows if row.get("human_decision") == "NOT_PLAYED"))
    cols[3].metric("WATCHED_ONLY", sum(1 for row in rows if row.get("human_decision") == "WATCHED_ONLY"))
    cols = st.columns(4)
    cols[0].metric("PENDING", sum(1 for row in rows if (row.get("result") or row.get("result_status")) in {"PENDING", "RESULT_PENDING", ""}))
    cols[1].metric("WON", sum(1 for row in rows if (row.get("result") or row.get("result_status")) == "WON"))
    cols[2].metric("LOST", sum(1 for row in rows if (row.get("result") or row.get("result_status")) == "LOST"))
    cols[3].metric("ROI PLAYED", round(roi, 4))
    cols = st.columns(3)
    cols[0].metric("P/L PLAYED", round(profit_loss, 2))
    cols[1].metric("Plus faux positifs", _most_common_case_strategy(report["false_positives"]))
    cols[2].metric("Plus bons NO_BET", _most_common_case_strategy(report["good_no_bets"]))
    st.caption("Observation methodologique uniquement. Aucune conclusion historique ne valide une action.")


def _most_common_case_strategy(cases: list[dict[str, Any]]) -> str:
    counts: dict[str, int] = {}
    for case in cases:
        strategy = str(case.get("strategy") or "UNKNOWN")
        counts[strategy] = counts.get(strategy, 0) + 1
    if not counts:
        return "Aucune"
    strategy, count = sorted(counts.items(), key=lambda item: item[1], reverse=True)[0]
    return f"{humanize_strategy(strategy)} ({count})"


def _history_row_in_period(row: dict[str, Any], date_from: str, date_to: str) -> bool:
    row_date = str(row.get("date") or row.get("created_at") or row.get("recorded_at") or "")[:10]
    if date_from and row_date < date_from:
        return False
    if date_to and row_date > date_to:
        return False
    return True


def _group_rows(group: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"group": key, **values} for key, values in group.items()]


def _reliability_index() -> dict[str, Any]:
    return build_reliability_report(read_journal(JOURNAL_PATH))["index"]


def _reliability_rows(group: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "contexte": key,
            "sample_size": values.get("sample_size", 0),
            "score": values.get("reliability_score", 0),
            "label": humanize_reliability_label(values.get("reliability_label", "")),
            "played": values.get("played_count", 0),
            "won": values.get("won_count", 0),
            "lost": values.get("lost_count", 0),
            "roi": values.get("roi", 0),
            "hit_rate": values.get("hit_rate", 0),
            "false_positives": values.get("false_positive_count", 0),
            "critical_risks": values.get("critical_risk_count", 0),
        }
        for key, values in group.items()
    ]


def _html_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "<p>Aucun match.</p>"
    headers = list(rows[0].keys())
    head = "".join(f"<th>{header}</th>" for header in headers)
    body = []
    for row in rows:
        cells = []
        for header in headers:
            value = row[header]
            if header == "Decision":
                color = decision_color(str(value))
                extra = ""
                if value == humanize_decision(Status.BET_POSSIBLE_HUMAN_DECISION.value):
                    extra = "<br><small>Decision humaine obligatoire - SOFTWARE_APPROVED = 0</small>"
                cells.append(
                    f'<td><span style="background:{color};color:white;padding:0.2rem 0.45rem;border-radius:4px;">'
                    f"{value}</span>{extra}</td>"
                )
            else:
                cells.append(f"<td>{value}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (
        "<table style='width:100%; border-collapse:collapse;'>"
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"
        "<style>td,th{border-bottom:1px solid #e5e7eb;padding:0.45rem;text-align:left;font-size:0.88rem;}</style>"
    )


def _status_legend() -> str:
    labels = []
    for status in STATUS_COLORS:
        color = decision_color(status)
        labels.append(
            f'<span style="display:inline-block;background:{color};color:white;padding:0.18rem 0.4rem;'
            f'border-radius:4px;margin-right:0.25rem;font-size:0.8rem;">{humanize_decision(status)}</span>'
        )
    return "".join(labels)


def _most_cautious(statuses: list[Status]) -> Status:
    order = {
        Status.NO_BET: 0,
        Status.WATCH_ONLY: 1,
        Status.WAIT_FOR_MARKET: 2,
        Status.WAIT_FOR_LIVE: 3,
        Status.FINAL_CHECK_REQUIRED: 4,
        Status.BET_POSSIBLE_HUMAN_DECISION: 5,
    }
    return min(statuses, key=lambda status: order.get(status, 0))


def _manual(match: dict[str, Any], section: str) -> dict[str, Any]:
    manual = match.get("manual", {})
    if not isinstance(manual, dict):
        return {}
    section_data = manual.get(section, {})
    return section_data if isinstance(section_data, dict) else {}


def _prematch(match: dict[str, Any]) -> dict[str, Any]:
    stats = match.get("prematch_stats", {})
    return stats if isinstance(stats, dict) else {}


def _match_label(match: dict[str, Any]) -> str:
    return f"{match.get('home_team', '')} - {match.get('away_team', '')}"


def _current_score(match: dict[str, Any]) -> str:
    live_score = _manual(match, "live").get("score")
    market_score = _manual(match, "market").get("score")
    return str(live_score or market_score or "")


def _current_minute(match: dict[str, Any]) -> str:
    live_minute = _manual(match, "live").get("minute")
    market_minute = _manual(match, "market").get("minute")
    return str(live_minute if live_minute is not None else market_minute or "")


def _last_update(match: dict[str, Any]) -> str:
    manual = match.get("manual", {})
    if not isinstance(manual, dict):
        return "aucune saisie"
    updates = []
    for section in ("market", "live"):
        values = manual.get(section, {})
        if isinstance(values, dict) and values:
            updates.append(section)
    return ", ".join(updates) if updates else "aucune saisie"


def _fixture_time(match: dict[str, Any]) -> str:
    return str(match.get("match_time") or match.get("kickoff_time") or "")


def _fixture_date(match: dict[str, Any]) -> str:
    return str(match.get("date") or match.get("match_date") or "")


def _sort_today_rows(rows: list[dict[str, Any]], sort_by: str) -> list[dict[str, Any]]:
    if sort_by == "score Lay 0-0":
        return sorted(rows, key=lambda row: row.get("_lay_00_score", 0), reverse=True)
    if sort_by == "score LTD":
        return sorted(rows, key=lambda row: row.get("_ltd_score", 0), reverse=True)
    if sort_by == "score U0.5 HT":
        return sorted(rows, key=lambda row: row.get("_under_05_ht_score", 0), reverse=True)
    if sort_by == "score O2.5":
        return sorted(rows, key=lambda row: row.get("_over_25_score", 0), reverse=True)
    if sort_by == "score U2.5":
        return sorted(rows, key=lambda row: row.get("_under_25_score", 0), reverse=True)
    if sort_by == "score BTTS Yes":
        return sorted(rows, key=lambda row: row.get("_btts_yes_score", 0), reverse=True)
    if sort_by == "score BTTS No":
        return sorted(rows, key=lambda row: row.get("_btts_no_score", 0), reverse=True)
    if sort_by == "priorite":
        return sorted(rows, key=lambda row: (row.get("_priority_rank", 3), row.get("Heure", "")))
    if sort_by == "decision":
        return sorted(rows, key=lambda row: row.get("Decision", ""))
    return sorted(rows, key=lambda row: row.get("Heure", ""))


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _status_text(value: Any) -> str:
    return value.value if isinstance(value, Status) else str(value)


def _level_index(value: Any) -> int:
    levels = ["LOW", "MEDIUM", "HIGH"]
    normalized = str(value or "MEDIUM").upper()
    return levels.index(normalized) if normalized in levels else 1


def _quality_index(value: Any) -> int:
    values = ["GOOD", "MEDIUM", "LOW", "INCOMPLETE"]
    normalized = str(value or "INCOMPLETE").upper()
    return values.index(normalized) if normalized in values else 3


if __name__ == "__main__":
    main()
