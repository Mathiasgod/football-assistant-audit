# football_assistant_clean

Assistant prudent d'analyse football inspire d'une architecture de preparation
quotidienne, shortlist, scoring, couche marche, couche live, risk gatekeeper,
alertes, journalisation et bilan quotidien.

Ce projet ne valide jamais un pari automatiquement.

Regle absolue:

```text
SOFTWARE_APPROVED = 0
```

Meme quand le statut final vaut `BET_POSSIBLE_HUMAN_DECISION`, cela signifie
uniquement:

```text
les conditions meritent une verification humaine
```

Cela ne signifie jamais "pari valide".

## Statuts autorises

- `NO_BET`
- `WATCH_ONLY`
- `WAIT_FOR_MARKET`
- `WAIT_FOR_LIVE`
- `FINAL_CHECK_REQUIRED`
- `BET_POSSIBLE_HUMAN_DECISION`
- `RESULT_PENDING`
- `WON`
- `LOST`
- `VOID`

## Architecture

```text
preparation -> shortlist -> scoring -> market layer -> live layer
            -> risk gatekeeper -> alertes/journal -> bilan quotidien
```

Modules principaux:

- `preparation.py`: nettoyage et controle minimal des donnees match.
- `shortlist.py`: selection prudente des matchs interessants a regarder.
- `scoring.py`: score interpretable, borne, avec raisons et avertissements.
- `market_layer.py`: lecture prudente du marche, sans action automatique.
- `live_layer.py`: signaux live optionnels, sans decision automatique.
- `prematch_stats.py`: modele local de statistiques pre-match.
- `prematch_importer.py`: import CSV manuel de statistiques pre-match.
- `flexible_stats_importer.py`: import CSV heterogene avec mapping de colonnes.
- `fixtures.py`: modele local de fixtures et detection de doublons.
- `fixtures_importer.py`: import CSV manuel des matchs du jour.
- `odds/`: providers de cotes football en lecture seule, normalisation,
  matching fixtures, snapshots et logs.
- `shortlist_export.py`: export CSV local de la shortlist du jour.
- `strategy_under_05_ht.py`: strategie independante de surveillance Under 0,5 HT.
- `strategy_over_under_25.py`: strategies independantes Over 2,5 et Under 2,5.
- `strategy_btts.py`: strategies independantes BTTS Yes et BTTS No.
- `risk_gatekeeper.py`: decide le statut final et force `software_approved = 0`.
- `telegram_alerts.py`: construit un message d'alerte, sans envoi reseau.
- `journal.py`: journal JSONL des decisions.
- `daily_summary.py`: bilan quotidien.
- `cli.py`: execution en ligne de commande.

## Utilisation locale

Depuis le dossier du projet:

```powershell
$env:PYTHONPATH="src"
python -m football_assistant_clean.cli analyze --input examples/sample_matches.json --journal work/journal.jsonl --json
python -m football_assistant_clean.cli summary --journal work/journal.jsonl
python -m football_assistant_clean.cli import-stats --file examples/external_stats_sample_comma.csv --preview-only
```

## Interface Streamlit

L'interface est optionnelle. Elle sert au travail manuel quotidien:
saisie des matchs, saisie marche, saisie live, lecture des decisions par
strategie, journal humain et bilan.

Depuis PowerShell Windows, se placer dans le dossier du projet:

```powershell
cd C:\Users\PC\Documents\Codex\2026-06-25\tu-es-un-d-veloppeur-python\football_assistant_clean
```

Installer l'interface:

```powershell
pip install -e ".[ui]"
```

Si l'installation editable n'est pas souhaitee, installer Streamlit seul:

```powershell
pip install streamlit
```

Lancer l'interface:

```powershell
$env:PYTHONPATH="src"
python -m streamlit run app.py
```

Ou utiliser le script Windows:

```powershell
.\run_app.ps1
```

Il faut lancer ces commandes depuis le dossier `football_assistant_clean`.
Le cockpit ne connecte aucun bookmaker, ne lance aucun scraping, et ne valide
aucun pari. Toute action eventuelle reste une decision humaine.

## Installation locale Windows

Depuis PowerShell:

```powershell
cd C:\Users\PC\Documents\Codex\2026-06-25\tu-es-un-d-veloppeur-python\football_assistant_clean
```

Installer le projet avec l'interface:

```powershell
pip install -e ".[ui]"
```

Lancer le cockpit:

```powershell
.\run_app.ps1
```

Lancer les diagnostics:

```powershell
.\run_diagnostics.ps1
```

Alternative manuelle:

```powershell
$env:PYTHONPATH="src"
python -m streamlit run app.py
```

Si Streamlit est absent, le diagnostic ou `run_app.ps1` propose l'installation.
Le script affiche toujours le rappel: aucune mise automatique,
`SOFTWARE_APPROVED = 0`.

## Diagnostics, audit et sauvegardes

La V2.0 ajoute des commandes de maintenance locale:

```powershell
$env:PYTHONPATH="src"
python main.py --mode diagnostics
python main.py --mode data-audit --date 2026-06-25
python main.py --mode backup
python main.py --mode daily-check --date 2026-06-25
```

Commandes package equivalentes:

```powershell
$env:PYTHONPATH="src"
python -m football_assistant_clean.cli diagnostics
python -m football_assistant_clean.cli data-audit --date 2026-06-25
python -m football_assistant_clean.cli backup
python -m football_assistant_clean.cli daily-check --date 2026-06-25
```

Rapports generes:

```text
data/reports/football_diagnostics_YYYY-MM-DD_HHMMSS.md
data/reports/football_data_audit_YYYY-MM-DD.md
data/backups/football_backup_YYYY-MM-DD_HHMMSS/
```

Le diagnostic verifie Python, `src`, `PYTHONPATH`, Streamlit, dossiers data,
fichiers exemples, droits d'ecriture, `ODDS_READ_ONLY`, `SOFTWARE_APPROVED` et
l'absence de fonctions d'action de pari dans le code Python.

Le backup copie les donnees locales utiles, le journal, des rapports recents,
des snapshots odds recents, le README et un snapshot de configuration. La cle
API odds n'est jamais sauvegardee complete: seul l'etat `presente` ou `absente`
est conserve.

Le data-audit signale les doublons, match_id manquants, stats orphelines, cotes
ou live orphelins, dates incoherentes, strategies inconnues dans le journal et
toute valeur `software_approved` differente de `0`.

## Workflow quotidien recommande

1. Lancer `.\run_diagnostics.ps1`.
2. Creer un backup avec `python main.py --mode backup`.
3. Preparer ou importer les fixtures.
4. Importer ou saisir les stats pre-match.
5. Lancer `odds-preview` ou importer un CSV odds.
6. Verifier les cotes auto en lecture seule.
7. Saisir le live manuellement.
8. Lire la decision par strategie.
9. Journaliser la decision humaine.
10. Generer le summary.
11. Generer le history-report.
12. Generer le reliability-report.

`daily-check` enchaine diagnostics rapides, data-audit, summary, reliability et
odds-preview. Il ne declenche aucune action de pari.

## Stats pre-match

Les statistiques pre-match sont optionnelles et locales. Elles peuvent etre
saisies dans l'onglet `Stats pre-match` ou importees depuis un CSV.

Fichiers fournis:

- `examples/sample_prematch_stats.csv`: exemple avec 3 matchs fictifs.
- `data/prematch_stats.csv`: fichier local de travail/import possible.

Colonnes attendues:

```text
match_id,source,home_goals_for_avg,away_goals_for_avg,
home_goals_against_avg,away_goals_against_avg,
home_scored_rate,away_scored_rate,home_conceded_rate,away_conceded_rate,
over_15_rate,over_25_rate,btts_rate,zero_zero_rate,
first_half_goal_rate,draw_rate,home_form_score,away_form_score,
home_rank,away_rank,home_points_per_game,away_points_per_game,
home_home_points_per_game,away_away_points_per_game,data_quality,notes
```

Exemple de ligne:

```csv
2026-06-25-psg-om,manual_sample,2.1,1.4,0.8,1.5,88,72,46,68,82,58,61,4,76,23,0.82,0.58,1,5,2.2,1.6,2.5,1.3,GOOD,open profile with low 0-0 risk
```

Regles de normalisation:

- les champs vides sont acceptes comme donnees absentes ;
- les virgules et les points sont acceptes ;
- les taux peuvent etre saisis sous forme `62`, `62%`, `0.62` ou `0,62` ;
- `data_quality` accepte uniquement `GOOD`, `MEDIUM`, `LOW`, `INCOMPLETE`.

Import dans Streamlit:

1. ouvrir l'onglet `Stats pre-match` ;
2. selectionner un fichier CSV ;
3. cliquer `Importer CSV pre-match` ;
4. lire les erreurs ou alertes d'import si certaines colonnes manquent ;
5. cliquer `Recalculer scores avec stats`.

Limites:

- ces statistiques restent des donnees manuelles ou importees par fichier ;
- aucune recuperation automatique n'est faite ;
- les stats peuvent ameliorer ou penaliser Lay 0-0 et Lay The Draw, mais ne
  remplacent jamais le marche, le live, le risque ou la verification humaine ;
- meme avec des stats excellentes, un marche absent donne `WAIT_FOR_MARKET` et
  un live requis absent donne `WAIT_FOR_LIVE`.

Les stats ne valident jamais un pari. `SOFTWARE_APPROVED` reste toujours egal a
`0`.

## Import flexible de statistiques pre-match

La V1.9 ajoute un import semi-automatique de CSV externes heterogenes. Il sert
a reprendre des tableaux prepares manuellement dans Excel ou exportes depuis
une source de statistiques, meme si les colonnes ne portent pas exactement les
noms internes.

Fichiers exemples:

- `examples/external_stats_sample_comma.csv`: separateur virgule ;
- `examples/external_stats_sample_semicolon.csv`: separateur point-virgule et
  virgules decimales ;
- `examples/external_stats_sample_messy.csv`: colonnes en trop, champs vides et
  erreurs partielles.

Le module accepte les separateurs virgule et point-virgule, l'encodage UTF-8,
les colonnes absentes non critiques et les colonnes supplementaires. Les champs
vides, `N/A`, `NA`, `null` et `-` sont traites comme donnees absentes.

Mapping de colonnes:

```text
home goals avg, home gf avg, avg goals home -> home_goals_for_avg
away goals avg, away gf avg, avg goals away -> away_goals_for_avg
over 2.5 %, over25, o2.5 -> over_25_rate
btts %, both teams score -> btts_rate
0-0 rate, zero zero rate -> zero_zero_rate
first half goal, fh goal -> first_half_goal_rate
draw %, draw rate -> draw_rate
home rank -> home_rank
away rank -> away_rank
```

Ces correspondances sont des suggestions. L'utilisateur peut les verifier dans
l'onglet `Stats pre-match`, section `Import flexible CSV`, avant d'importer.

Workflow Streamlit recommande:

1. ouvrir `Stats pre-match` ;
2. charger un CSV ou renseigner son chemin local ;
3. lire les colonnes detectees et le mapping suggere ;
4. verifier l'apercu des 10 premieres lignes normalisees ;
5. corriger les erreurs dans le CSV si besoin ;
6. choisir `Mettre a jour les champs vides uniquement` ou `Remplacer les stats
   existantes` ;
7. garder `Creer une copie de sauvegarde avant import` activee ;
8. cliquer `Importer les stats validees` ;
9. recalculer les scores.

Par defaut, l'import remplit uniquement les champs vides afin de ne pas ecraser
une saisie manuelle existante. Le remplacement complet doit rester volontaire.
Avant un import reel avec sauvegarde activee, un fichier est cree dans:

```text
data/backups/
```

Un rapport d'import est genere dans:

```text
data/reports/stats_import_report_YYYY-MM-DD_HHMMSS.md
```

CLI preview, sans modification de donnees:

```powershell
$env:PYTHONPATH="src"
python main.py --mode import-stats --file examples/external_stats_sample_comma.csv --preview-only
```

CLI import reel en remplissant seulement les champs vides:

```powershell
$env:PYTHONPATH="src"
python main.py --mode import-stats --file examples/external_stats_sample_comma.csv --fill-empty-only
```

Commande package equivalente:

```powershell
$env:PYTHONPATH="src"
python -m football_assistant_clean.cli import-stats --file examples/external_stats_sample_comma.csv --preview-only
```

Limites:

- l'import flexible ne recupere aucune donnee automatiquement sur Internet ;
- les stats importees ne sont pas des cotes ;
- une ligne partiellement invalide peut remonter une erreur par champ sans
  bloquer tout le fichier ;
- le matching avec les fixtures reste prudent : un matching ambigu n'est pas
  fusionne automatiquement ;
- `data_quality` de la statistique ne doit pas etre confondu avec la fiabilite
  historique V1.8.

Une importation reussie ne valide jamais une action. Si le marche est absent, la
decision reste `WAIT_FOR_MARKET`. Si le live requis est absent, elle reste
`WAIT_FOR_LIVE`. Si un risque critique est actif, la decision reste bloquee.
`SOFTWARE_APPROVED` reste toujours egal a `0`.

## Cotes automatiques

La V1.10 ajoute une couche de recuperation de cotes football en lecture seule.
Elle sert uniquement a alimenter le `market_layer` avec des cotes normalisees.
Elle ne connecte pas de bookmaker et ne contient aucune action de pari.

Providers prevus:

- `manual`: saisie manuelle, prioritaire ;
- `mock`: provider de test sans reseau ;
- `csv`: import semi-automatique depuis un fichier local ;
- `the_odds_api`: provider externe The Odds API v4 en lecture seule, utilise
  d'abord en benchmark prudent ;
- `api_football`: reserve pour integration future.

Configuration par defaut:

```text
ODDS_PROVIDER = manual
ODDS_AUTO_ENABLED = False
ODDS_READ_ONLY = True
ODDS_REGION = eu
ODDS_FORMAT = decimal
ODDS_UPDATE_MODE = manual_refresh
```

Variables d'environnement ou `.env`:

```text
FOOTBALL_ODDS_PROVIDER=mock
FOOTBALL_ODDS_API_KEY=...
FOOTBALL_ODDS_REGION=eu
FOOTBALL_ODDS_AUTO_ENABLED=false
THE_ODDS_API_KEY=
THE_ODDS_API_REGION=eu
THE_ODDS_API_ODDS_FORMAT=decimal
```

La cle API n'est jamais affichee, meme partiellement. Le cockpit montre
seulement si une cle est presente ou absente. `.env` doit rester local et ne
doit pas etre versionne.

Marches internes normalises:

```text
MATCH_ODDS_DRAW -> odds_draw / draw_odds
CORRECT_SCORE_0_0 -> odds_00
OVER_25 -> odds_over_25 / over_25_odds
UNDER_25 -> odds_under_25 / under_25_odds
BTTS_YES -> odds_btts_yes / btts_yes_odds
BTTS_NO -> odds_btts_no / btts_no_odds
UNDER_05_HT -> odds_under_05_ht / under_05_ht_odds
OVER_05_HT -> odds_over_05_ht / over_05_ht_odds
```

La priorite V2.6 reste prudente:

```text
The Odds API si matching HIGH/MEDIUM et cote fraiche
> API-Football si cote fraiche et complete
> saisie manuelle
> aucune cote
```

En pratique, une cote saisie manuellement n'est pas ecrasee par une cote
provider. Les cotes fournisseur sont conservees dans `auto_market` et appliquees
au snapshot marche seulement quand le champ manuel est vide.

Fichier CSV exemple:

```text
examples/sample_odds_feed.csv
```

Colonnes acceptees:

```text
match_id,provider,bookmaker,market,selection,odds_decimal,last_update,is_live
```

Commandes:

```powershell
$env:PYTHONPATH="src"
python main.py --mode odds-preview --date 2026-06-25
python main.py --mode odds-refresh --date 2026-06-25
python main.py --mode odds-import-csv --file examples/sample_odds_feed.csv --date 2026-06-25
```

Benchmark The Odds API:

```powershell
$env:PYTHONPATH="src"
python main.py --mode the-odds-api-status
python main.py --mode the-odds-api-sports
python main.py --mode the-odds-api-soccer-coverage
python main.py --mode the-odds-api-odds --sport-key SPORT_KEY --markets h2h,totals --regions eu
python main.py --mode the-odds-api-match-fixtures --date 2026-07-13 --country Iceland --preview-only
python main.py --mode the-odds-api-cache-status
```

La V2.6 limite The Odds API aux marches `h2h` et `totals`. Le marche `h2h`
conserve le nul, et `totals` normalise notamment Over/Under 2,5 lorsque le
point vaut `2.5`. Les ligues couvertes sont detectees depuis l'endpoint `sports`;
si une ligue nordique n'est pas retournee, elle est marquee `NOT_COVERED`.

La V2.6.1 ajoute un resume prudent des marches The Odds API:

- `h2h` est separe en domicile, nul et exterieur ;
- `totals` est groupe par seuil exact, par exemple `2.5` et `2.75` restent
  deux marches distincts ;
- la meilleure cote est informative uniquement et compare toujours le meme
  marche, le meme seuil et le meme perimetre bookmaker ;
- les scopes bookmakers disponibles sont `france`, `europe` et `all` ;
- les bookmakers regionaux restent distincts (`unibet_fr`, `unibet_se`,
  `unibet_nl`, etc.) ;
- une reference etrangere n'est jamais presentee comme bookmaker francais.

Commandes de resume marche:

```powershell
$env:PYTHONPATH="src"
python main.py --mode the-odds-api-market-summary --sport-key soccer_sweden_allsvenskan --bookmaker-scope france
python main.py --mode the-odds-api-market-summary --sport-key soccer_sweden_allsvenskan --bookmaker-scope all
```

Commande package equivalente:

```powershell
$env:PYTHONPATH="src"
python -m football_assistant_clean.cli odds-preview --date 2026-06-25
python -m football_assistant_clean.cli odds-import-csv --file examples/sample_odds_feed.csv --date 2026-06-25
```

Snapshots et logs:

```text
data/odds_snapshots/odds_snapshot_YYYY-MM-DD_HHMMSS.json
data/odds_logs/odds_fetch_log_YYYY-MM-DD.csv
data/the_odds_api_cache/
```

Une cote est consideree ancienne au-dela de `ODDS_STALE_MINUTES = 15`. Dans ce
cas, le logiciel ajoute un warning `ODDS_STALE`; cela ne transforme jamais une
decision en signal positif.

Limites et securite:

- aucune recuperation de cotes ne declenche d'alerte automatiquement ;
- aucune connexion bookmaker directe ;
- aucune mise ;
- aucune validation ;
- aucun ordre ;
- aucun cash-out automatique ;
- une cote disponible ne remplace jamais le live, le risque ou la verification
  humaine ;
- marche absent reste `WAIT_FOR_MARKET` ;
- live absent reste `WAIT_FOR_LIVE` ;
- risque critique reste `NO_BET` ;
- `software_approved` reste toujours egal a `0`.

## Fixtures

Les fixtures sont les matchs du jour a preparer. Elles peuvent etre ajoutees
manuellement dans l'onglet `Preparation` ou importees depuis un CSV local.

Fichier exemple:

- `examples/sample_fixtures.csv`

Colonnes CSV acceptees:

```text
date,match_id,match_time,competition,country,home_team,away_team,status,notes
```

Colonnes obligatoires:

- `date`
- `match_id`
- `home_team`
- `away_team`

Colonnes recommandees mais non critiques:

- `match_time`
- `competition`
- `country`
- `status`
- `notes`

Exemple de ligne:

```csv
2026-06-25,nor-001,18h00,Eliteserien,Norway,Bergen North,Oslo East,SCHEDULED,complete priority fixture
```

Normalisations:

- `18:00`, `18h00` et `18.00` deviennent `18:00` ;
- un statut inconnu devient `UNKNOWN` ;
- une competition ou une heure vide est acceptee ;
- une ligne sans `match_id` ou sans equipe est refusee avec erreur lisible.

Procedure d'import dans Streamlit:

1. ouvrir l'onglet `Preparation` ;
2. choisir la date de travail ;
3. selectionner le CSV de fixtures ;
4. cliquer `Importer fixtures` ;
5. lire les erreurs ou alertes ;
6. corriger manuellement si besoin ;
7. cliquer `Recalculer shortlist`.

Ajout manuel:

1. ouvrir `Preparation` ;
2. remplir `match_id`, `date`, `home_team`, `away_team` ;
3. ajouter si possible heure, pays, competition, statut, source et notes ;
4. cliquer `Enregistrer fixture`.

Ligues prioritaires:

Le logiciel marque certains matchs `PRIORITY` si le pays ou la competition
correspond a la configuration locale (`Norway`, `Sweden`, `Finland`,
`Iceland`, `Denmark`, grands championnats, `Eliteserien`, `Allsvenskan`,
`Veikkausliiga`, etc.).

Cette priorite sert seulement au tri et a la preparation. Elle ne signifie
jamais qu'un pari est interessant, valide ou recommande.

Export shortlist:

Dans `Matchs du jour`, utiliser `Exporter shortlist du jour`. Le fichier est
cree dans:

```text
data/shortlists/football_shortlist_YYYY-MM-DD.csv
```

La colonne `software_approved` y reste toujours egale a `0`.

## Strategie Under 0,5 HT

`UNDER_05_HT` est une strategie independante de `LAY_0_0` et
`LAY_THE_DRAW`. Elle cherche uniquement a signaler des matchs a surveiller pour
un scenario under 0,5 but en premiere mi-temps.

Le module utilise:

- les statistiques pre-match fermees ou ouvertes ;
- la cote manuelle `under_05_ht_odds` / `odds_under_05_ht` ;
- le live manuel: minute, score, tempo, pressure, tirs, tirs cadres, corners,
  cartons rouges et risque penalty.

Sorties principales:

- score sur 100 ;
- label: `STRONG_UNDER_05_HT_WATCH`, `MODERATE_UNDER_05_HT_WATCH`,
  `WEAK_UNDER_05_HT`, `NO_UNDER_05_HT` ;
- statut marche: `WAIT_FOR_MARKET`, `MARKET_TOO_LOW`, `MARKET_OK`,
  `HIGH_ODDS_HIGH_RISK` ;
- statut live: `WAIT_FOR_LIVE`, `LIVE_CONFIRMED`, `LIVE_NOT_CONFIRMED`,
  `LIVE_DANGER`, `LIVE_INVALID` ;
- `cashout_mode`: `NONE`, `EARLY_CASHOUT_WATCH`, `CASHOUT_REQUIRED`,
  `CASHOUT_NOT_RECOMMENDED`.

`cashout_mode` ne lance aucune action. Il signifie seulement:

```text
cash-out a considerer humainement
```

Ce que le module ne fait pas:

- il ne valide pas de pari ;
- il ne propose pas de mise ;
- il ne ferme rien ;
- il ne se connecte a aucun bookmaker ;
- il ne remplace pas la verification visuelle du match.

Garde-fous:

- marche absent => `WAIT_FOR_MARKET` ;
- live absent => `WAIT_FOR_LIVE` ;
- score different de 0-0 => `NO_BET` ;
- live dangereux => `NO_BET` ou `WATCH_ONLY` ;
- `software_approved` reste toujours egal a `0`.

## Strategie Over / Under 2,5

La V1.6 ajoute deux directions separees:

- `OVER_25` ;
- `UNDER_25`.

Elles ne sont pas fusionnees dans un verdict unique. Chaque direction garde son
score, son label, son statut marche, son statut live, ses raisons, ses
conditions manquantes, ses risques et sa decision prudente.

`OVER_25` surveille les profils de matchs ouverts:

- taux `over_25_rate`, `over_15_rate` et `btts_rate` eleves ;
- moyennes de buts et taux de buts marques/encaisses favorables ;
- rythme live actif, pressure visible, tirs, tirs cadres, corners et attaques
  dangereuses ;
- marche manuel `odds_over_25` ou `over_25_odds`.

`UNDER_25` surveille les profils plus fermes:

- `over_25_rate` faible ;
- `btts_rate` faible ou moyen ;
- rythme live bas ou controle ;
- peu de tirs, peu de tirs cadres, peu de corners ;
- score bas, pas de rouge, pas de risque penalty ;
- marche manuel `odds_under_25` ou `under_25_odds`.

Labels possibles:

- `STRONG_OVER_25_WATCH`, `MODERATE_OVER_25_WATCH`, `WEAK_OVER_25`,
  `NO_OVER_25` ;
- `STRONG_UNDER_25_WATCH`, `MODERATE_UNDER_25_WATCH`, `WEAK_UNDER_25`,
  `NO_UNDER_25`.

Garde-fous principaux:

- cote absente => `WAIT_FOR_MARKET` ;
- cote invalide ou trop basse => observation seulement ;
- live absent => `WAIT_FOR_LIVE` ;
- live dangereux => `NO_BET` ou `WATCH_ONLY` ;
- score deja trop haut bloque `UNDER_25` ;
- tempo bas et absence d'activite bloquent ou degradent `OVER_25` ;
- `DATA_INCOMPLETE` degrade le signal.

Limites:

- le pre-match ne suffit jamais ;
- une cote elevee ne valide rien ;
- le live doit etre verifie visuellement ;
- aucune mise n'est calculee par le logiciel ;
- aucun bookmaker n'est connecte ;
- `software_approved` reste toujours egal a `0`.

## Mode compact et top surveillance

La V1.6.1 ameliore le cockpit Streamlit pour les journees avec plusieurs
matchs et plusieurs strategies.

Dans `Matchs du jour`, le mode `Compact` affiche uniquement les colonnes utiles
pour scanner rapidement:

- heure, pays, competition et match ;
- `Top surveillance` ;
- decision lisible ;
- marche, live, risque et priorite.

Le mode `Detaille` conserve les colonnes par strategie:

- `LAY_00` ;
- `LAY_DRAW` ;
- `UNDER_05_HT` ;
- `OVER_25` ;
- `UNDER_25`.

`Top surveillance` signifie seulement:

```text
strategie a verifier humainement en priorite
```

Cela ne signifie jamais "meilleur pari". Le choix utilise le score, la decision
prudente, les risques et les conditions manquantes pour aider a prioriser la
lecture humaine.

Filtres utiles:

- strategie: toutes, `LAY_00`, `LAY_DRAW`, `UNDER_05_HT`, `OVER_25`,
  `UNDER_25` ;
- `Signaux a verifier humainement`: affiche seulement les cas
  `FINAL_CHECK_REQUIRED` et `BET_POSSIBLE_HUMAN_DECISION` ;
- pays, competition, statut, priorite et decision.

Si plus de 30 matchs sont affiches, le cockpit signale qu'il vaut mieux filtrer
ou passer en mode compact afin de limiter les erreurs de lecture.

L'export shortlist genere maintenant aussi un fichier compact:

```text
data/shortlists/football_shortlist_compact_YYYY-MM-DD.csv
```

Colonnes principales:

- `top_watch_strategy` ;
- `top_watch_score` ;
- `top_watch_decision` ;
- `next_check_hint` ;
- `main_missing_conditions` ;
- `main_risks` ;
- `software_approved`.

Rappel:

- le top surveillance sert uniquement a prioriser la verification humaine ;
- les filtres aident a eviter les erreurs en live ;
- aucune decision n'est prise automatiquement ;
- `software_approved` reste toujours egal a `0`.

## Strategie BTTS

La V1.7 ajoute deux directions separees:

- `BTTS_YES` ;
- `BTTS_NO`.

Elles sont independantes de `OVER_25`, `UNDER_25`, `LAY_00`,
`LAY_DRAW` et `UNDER_05_HT`. Chaque direction garde son propre score, label,
marche, live, risques, raisons, conditions manquantes et decision prudente.

`BTTS_YES` ne signifie pas simplement "match offensif". Le module cherche un
profil ou les deux equipes peuvent marquer:

- `btts_rate` eleve ;
- les deux equipes marquent souvent ;
- les deux equipes encaissent regulierement ;
- moyennes de buts pour/contre compatibles ;
- live actif des deux cotes ;
- marche manuel `odds_btts_yes` ou `btts_yes_odds`.

Le module penalise `BTTS_YES` si une seule equipe attaque, si une equipe marque
tres peu, si le match est trop desequilibre ou si l'equipe qui doit marquer ne
montre aucune reaction live.

`BTTS_NO` surveille les profils ou au moins une equipe peut rester muette:

- `btts_rate` faible ;
- une equipe marque peu ;
- clean sheet profile possible ;
- match controle ou asymetrique ;
- live avec une equipe inactive ;
- marche manuel `odds_btts_no` ou `btts_no_odds`.

Le module penalise `BTTS_NO` si les deux equipes attaquent, si le rythme devient
tres ouvert, si le score est deja `1-1`, si un rouge ou un risque penalty ouvre
le match.

Labels possibles:

- `STRONG_BTTS_YES_WATCH`, `MODERATE_BTTS_YES_WATCH`, `WEAK_BTTS_YES`,
  `NO_BTTS_YES` ;
- `STRONG_BTTS_NO_WATCH`, `MODERATE_BTTS_NO_WATCH`, `WEAK_BTTS_NO`,
  `NO_BTTS_NO`.

Garde-fous:

- marche absent => `WAIT_FOR_MARKET` ;
- live absent => `WAIT_FOR_LIVE` ;
- live dangereux => `NO_BET` ou `WATCH_ONLY` ;
- score deja BTTS bloque `BTTS_NO` ;
- donnees incompletes degradent le signal.

Limites:

- les statistiques ne suffisent jamais seules ;
- le live doit confirmer la lecture ;
- la verification visuelle du match reste obligatoire ;
- aucune mise n'est proposee ;
- aucun bookmaker n'est connecte ;
- `software_approved` reste toujours egal a `0`.

## Fiabilite par championnat / pays / strategie

La V1.8 ajoute une couche de fiabilite historique. Elle analyse le journal
humain pour observer les contextes plus ou moins fiables:

- pays ;
- competitions ;
- strategies ;
- pays + strategie ;
- competition + strategie ;
- donnees faibles ou incompletes.

Cette couche ne remplace pas les scores de strategie. Le score strategie mesure
le profil du match courant. Le score fiabilite mesure uniquement le contexte
historique observe dans le journal.

Metriques principales:

- taille d'echantillon ;
- `PLAYED`, `WATCHED_ONLY`, `NOT_PLAYED` ;
- `WON`, `LOST`, `VOID`, `PENDING` ;
- ROI uniquement sur les entrees `PLAYED` avec mise renseignee ;
- hit rate uniquement sur les resultats connus `WON` / `LOST` ;
- faux positifs ;
- bons `NO_BET` observes ;
- marche ou live manquant ;
- risques critiques ;
- qualite moyenne des donnees.

Labels possibles:

- `RELIABILITY_INSUFFICIENT_DATA` ;
- `RELIABILITY_LOW` ;
- `RELIABILITY_MEDIUM` ;
- `RELIABILITY_HIGH` ;
- `RELIABILITY_WATCHLIST`.

Important:

- un faible `sample_size` plafonne fortement le score ;
- une fiabilite haute ne valide jamais une action ;
- une fiabilite basse peut seulement ajouter un avertissement ou degrader vers
  `WATCH_ONLY` ;
- aucun seuil n'est modifie automatiquement ;
- `software_approved` reste toujours egal a `0`.

Generer le rapport:

```powershell
$env:PYTHONPATH="src"
python main.py --mode reliability-report --date 2026-06-25
```

Sorties:

```text
data/reports/football_reliability_report_YYYY-MM-DD.md
data/reports/football_reliability_summary_YYYY-MM-DD.csv
```

Dans Streamlit, l'onglet `Fiabilite` permet de filtrer par periode, strategie,
pays et competition, puis de generer le rapport.

## Analyse historique

La V1.5 ajoute une couche de retour d'experience basee sur le journal humain.
Elle sert a observer les signaux passes, pas a valider automatiquement une
strategie.

Le module historique produit:

- un bilan par strategie, pays, competition, decision, `data_quality` et
  `cashout_mode` ;
- les faux positifs possibles: signal logiciel positif, decision humaine
  `PLAYED`, resultat `LOST` ;
- les bons `NO_BET` observes: blocage logiciel confirme par un risque critique
  ou une note/resultat indiquant que l'entree aurait ete mauvaise ;
- les `WATCH_ONLY` a revoir: score eleve mais marche/live manquant ou note
  indiquant un cas methodologique interessant ;
- des regles candidates marquees `OBSERVATION_ONLY`.

Generer un rapport depuis PowerShell:

```powershell
$env:PYTHONPATH="src"
python main.py --mode history-report --date 2026-06-25
```

Commande package equivalente:

```powershell
$env:PYTHONPATH="src"
python -m football_assistant_clean.cli history-report --date 2026-06-25
```

Les fichiers sont crees dans:

```text
data/reports/football_history_report_YYYY-MM-DD.md
data/reports/football_history_summary_YYYY-MM-DD.csv
```

Dans Streamlit, l'onglet `Historique` permet de filtrer par periode, strategie,
pays, competition, decision humaine et resultat, puis de generer le rapport.

Limites:

- les lignes `PENDING` ne comptent pas dans le taux de reussite ;
- le ROI est calcule uniquement sur les entrees `PLAYED` avec mise renseignee ;
- les non-joues ne sont jamais melanges avec le financier ;
- une bonne performance historique ne valide jamais un pari automatiquement.

Rappel:

```text
SOFTWARE_APPROVED reste toujours a 0.
Aucune regle historique ne valide un pari automatiquement.
Les conclusions servent uniquement a ameliorer la methode.
```

## Generer automatiquement les stats depuis CSV historique

La V2.1 permet de transformer un historique de championnat en statistiques
pre-match compatibles avec `data/prematch_stats.csv`.

Sources possibles:

- Football-Data (`HomeTeam`, `AwayTeam`, `FTHG`, `FTAG`, `HTHG`, `HTAG`) ;
- CSV personnel proche (`Home`, `Away`, `HG`, `AG`) ;
- fichier de championnat comme `NOR.csv`, si les colonnes representent des
  matchs deja joues.

Important: ne pas importer `NOR.csv` directement comme `prematch_stats.csv`.
Le logiciel lit d'abord l'historique, calcule les profils equipes, puis genere
les champs pre-match pour les fixtures de la date choisie.

Commande de preview:

```powershell
$env:PYTHONPATH="src"
python main.py --mode build-stats-from-history --file examples/sample_historical_matches.csv --date 2026-06-25 --preview-only
```

Avec votre fichier reel:

```powershell
$env:PYTHONPATH="src"
python main.py --mode build-stats-from-history --file NOR.csv --date YYYY-MM-DD --preview-only
```

Importer en remplissant seulement les champs vides:

```powershell
$env:PYTHONPATH="src"
python main.py --mode build-stats-from-history --file NOR.csv --date YYYY-MM-DD --fill-empty-only
```

Remplacer les stats existantes apres backup:

```powershell
$env:PYTHONPATH="src"
python main.py --mode build-stats-from-history --file NOR.csv --date YYYY-MM-DD --replace-existing
```

Streamlit:

- onglet `Stats pre-match` ;
- section `Generer stats depuis historique` ;
- charger le CSV historique ;
- choisir la fenetre globale et domicile/exterieur ;
- previsualiser ;
- importer si le matching equipes est correct.

Qualite automatique:

- `GOOD`: au moins 5 matchs domicile et 5 matchs exterieur ;
- `MEDIUM`: au moins 3 matchs de chaque cote ;
- `LOW`: peu de donnees mais equipes trouvees ;
- `INCOMPLETE`: equipe introuvable ou donnees de buts absentes.

Limites:

- le matching des equipes reste prudent ;
- un nom ambigu n'est pas invente automatiquement ;
- les colonnes de mi-temps absentes laissent `first_half_goal_rate` vide ;
- ces statistiques ne sont pas des cotes ;
- le marche absent reste `WAIT_FOR_MARKET` ;
- le live absent reste `WAIT_FOR_LIVE` ;
- un risque critique reste `NO_BET`.

Rappel:

```text
Les stats historiques alimentent seulement l'analyse pre-match.
Aucune mise automatique.
Aucune validation automatique.
SOFTWARE_APPROVED = 0.
```

# Historique automatique API-Football (V2.5)

La V2.5 ajoute une recuperation prudente d'historique recent via API-Football
pour eviter de dependre uniquement d'un CSV historique manuel.

Objectif :

1. recuperer les derniers matchs des equipes selectionnees ;
2. exclure les matchs futurs, annules, reportes ou sans score final ;
3. construire des profils domicile/exterieur avec le moteur
   `historical_stats_builder.py` existant ;
4. alimenter `prematch_stats` en mode prudent ;
5. conserver `SOFTWARE_APPROVED = 0`.

## Fonctionnement

Dans **Assistant journee**, apres avoir selectionne les fixtures API-Football,
le bloc **Historique pre-match** propose :

- `API + CSV local` : mode conseille si un CSV local existe aussi ;
- `Automatique via API-Football` : utilise uniquement l'historique API ;
- `CSV local` : conserve le fonctionnement historique manuel ;
- `Cache uniquement` : ne consomme aucun quota ;
- `Aucun historique` : preparation volontairement degradee.

Le bouton **Recuperer / preparer l'historique** affiche une previsualisation :

- fixture ;
- equipes ;
- nombre de matchs historiques ;
- source ;
- qualite (`GOOD`, `MEDIUM`, `LOW`, `INCOMPLETE`) ;
- warnings.

Le bouton principal **Preparer automatiquement la journee** peut ensuite
enregistrer les statistiques generees, recuperer les cotes dans la limite
configuree, recalculer les strategies existantes et produire la shortlist.

## Cache et quota

Cache local :

```text
data/api_football_history_cache/
```

Le service deduplique les equipes et reutilise le cache avant tout appel API.
Le plan gratuit API-Football etant limite, l'interface affiche une estimation :

- fixtures selectionnees ;
- equipes uniques ;
- equipes deja en cache ;
- appels historiques prevus ;
- quota restant si disponible.

Le mode `Cache uniquement` ne contacte jamais l'API. Si le quota est insuffisant,
les appels historiques optionnels sont bloques et le resultat reste en
`LOW_DATA` ou `INCOMPLETE`.

## Commandes CLI V2.5

```powershell
$env:PYTHONPATH="src"
python main.py --mode api-football-history-status
python main.py --mode api-football-history-estimate --date 2026-07-13
python main.py --mode api-football-history-fetch --team-id 123 --last 10
python main.py --mode api-football-history-fetch --fixture-id 1513216
python main.py --mode api-football-history-prepare --date 2026-07-13 --country Iceland --preview-only
python main.py --mode api-football-history-cache-status
python main.py --mode api-football-history-cache-purge --team-id 123
```

## Limites

- La profondeur historique depend du plan gratuit reellement accessible.
- Une saison inaccessible produit `SEASON_NOT_ACCESSIBLE`.
- Un historique insuffisant produit `LOW` ou `INCOMPLETE`.
- Une cote absente est `ODDS_MISSING`, une cote sans timestamp est
  `ODDS_TIMESTAMP_UNKNOWN`, une cote ancienne est `ODDS_STALE`.
- Aucune statistique n'est inventee.
- Les donnees historiques ne modifient aucune strategie ni aucun seuil.

Rappel securite :

```text
Aucune mise automatique.
Aucune validation automatique.
Aucun ordre bookmaker.
Aucun cash-out.
SOFTWARE_APPROVED = 0.
```

# Benchmark des fournisseurs gratuits (V2.3.1)

La V2.3.1 ajoute un module separe de benchmark :

```text
src/football_assistant_clean/provider_benchmark/
```

Objectif : comparer objectivement plusieurs fournisseurs gratuits ou avec palier gratuit, sans les placer automatiquement en production. Le benchmark mesure seulement ce qui est reellement retourne pendant le run : fixtures, live, statistiques, cotes, historique, latence, erreurs, quota et compatibilite avec `football_assistant_clean`.

Providers prevus :

- `api_football`
- `footballdata_io`
- `bzzoiro`
- `rapidapi_free_football`
- `football_data_org`
- `openligadb`
- `openfootball`
- `local_csv`

Corrections factuelles encodees comme metadonnees annoncees, jamais comme
capacites verifiees :

- Footballdata.io Free : quota officiel 2 000 requetes/mois, couverture
  annoncee 5 ligues, attribution requise. Fixtures, resultats, live status,
  match stats, equipes, competitions, classements et historiques de base sont
  annonces. Les predictions avancees ne sont pas supposees gratuites.
- API-Football Free : quota officiel 100 requetes/jour. Tous les endpoints sont
  annonces accessibles, avec profondeur historique plus limitee que les plans
  payants. Fixtures, live, statistics, odds et predictions doivent etre testes
  reellement avant d'etre marques disponibles.
- Bzzoiro : REST API annonce gratuit, absence de rate limit annoncee, scores
  live, stats, odds et predictions annonces. Couverture annoncee environ 30+
  ligues, 3 000 equipes et 8 900 joueurs. Le WebSocket live est traite
  separement comme `WEBSOCKET_PAID_NOT_ENABLED` et n'est pas implemente dans la
  version gratuite.
- RapidAPI Free Live Football : plan BASIC a 0 USD confirme, couverture annoncee
  2 100+ ligues. Le quota gratuit et les endpoints inclus ne sont pas supposes :
  le benchmark lit les headers RapidAPI quand ils sont retournes. La provenance
  reste `UNKNOWN` tant qu'elle n'est pas documentee.

Un provider peut etre :

- `NOT_CONFIGURED` : cle ou activation absente ;
- `SKELETON_ONLY` : adaptateur present mais non exploitable en production ;
- `ERROR` : erreur HTTP, timeout, JSON invalide ou format inattendu ;
- `RATE_LIMITED` : quota ou HTTP 429 ;
- `OK` : appels de lecture reussis ;
- `CONFIGURED_BUT_NOT_TESTED` : configuration presente mais pas encore mesuree.

## Configuration

Copier `.env.example` vers `.env`, puis renseigner uniquement les providers a tester :

```powershell
API_FOOTBALL_ENABLED=false
API_FOOTBALL_API_KEY=
FOOTBALLDATA_IO_ENABLED=false
FOOTBALLDATA_IO_API_KEY=
BZZOIRO_ENABLED=false
BZZOIRO_API_KEY=
RAPIDAPI_FREE_FOOTBALL_ENABLED=false
RAPIDAPI_FREE_FOOTBALL_KEY=
RAPIDAPI_FREE_FOOTBALL_HOST=
```

Ne jamais versionner une vraie cle. L'interface, les logs et les rapports affichent seulement `cle presente` ou `cle absente`.

## Modes

- `QUICK` : health check, fixtures, une competition, un detail si disponible, maximum 10 requetes par provider.
- `STANDARD` : plusieurs scenarios utiles, maximum 25 requetes par provider.
- `FULL` : tous les scenarios configures, confirmation obligatoire dans Streamlit.
- `cache-only` : lit uniquement le cache benchmark.
- `refresh` : force un nouveau run dans la limite de requetes.

Le cache benchmark est separe de la production :

```text
data/provider_benchmark_cache/
data/provider_benchmark_logs/
```

Les scenarios modifiables sont dans :

```text
data/config/provider_benchmark_scenarios.json
```

## Commandes CLI

```powershell
$env:PYTHONPATH="src"
python main.py --mode provider-benchmark-status
python main.py --mode provider-benchmark-run --provider api_football --benchmark-mode quick --date 2026-06-25
python main.py --mode provider-benchmark-run --provider all --benchmark-mode standard --country Norway --max-requests 25
python main.py --mode provider-benchmark-compare
python main.py --mode provider-benchmark-report --benchmark-mode quick --export
```

Commande package equivalente :

```powershell
$env:PYTHONPATH="src"
python -m football_assistant_clean.cli provider-benchmark-status
python -m football_assistant_clean.cli provider-benchmark-run --provider all --benchmark-mode quick
```

## Streamlit

Onglet **Benchmark fournisseurs** :

1. verifier les providers et le statut des cles ;
2. choisir date, pays, competition et mode ;
3. lancer **Tester un fournisseur** ou **Tester tous les fournisseurs configures** ;
4. lire le tableau comparatif ;
5. exporter le rapport Markdown, le CSV ou les recommandations `OBSERVATION_ONLY`.

Les recommandations generees dans `data/config/provider_benchmark_recommendations.json` ne modifient pas le registre de production. Elles servent uniquement a guider une validation humaine future.

## Interpretation des scores

`BEST_CANDIDATE` ou `SECONDARY_CANDIDATE` signifie seulement que le provider a mieux repondu au benchmark. Cela ne garantit ni couverture permanente, ni qualite future, ni decision sportive.

Une capacite est distinguee ainsi :

- `SUPPORTED_AND_RETURNED` : des donnees ont ete effectivement retournees ;
- `SUPPORTED_BUT_EMPTY` : endpoint ou methode disponible mais resultat vide ;
- `ADVERTISED_NOT_VERIFIED` : capacite annoncee mais non prouvee par le run ;
- `NOT_SUPPORTED` : non couverte par l'adaptateur ;
- `ERROR` : erreur ;
- `NOT_TESTED` : non testee.

Rappel securite : le benchmark est strictement en lecture seule. Il ne choisit pas un provider de production automatiquement, ne modifie pas les seuils, ne valide aucune decision, ne place aucune mise et ne produit jamais `SOFTWARE_APPROVED = 1`. La valeur reste toujours `SOFTWARE_APPROVED = 0`.

## API-Football dans Assistant journee (V2.4)

L'onglet **Assistant journee** peut utiliser API-Football comme source de
fixtures en lecture seule. L'objectif est de supprimer la saisie manuelle des
matchs du jour, sans modifier les strategies ni les regles de scoring.

Workflow Streamlit:

1. Ouvrir **Assistant journee**.
2. Choisir la date.
3. Choisir **API-Football automatique** comme source.
4. Choisir un pays ou `Tous`.
5. Cliquer sur **Recuperer les matchs**.
6. Verifier le catalogue API et les fixtures du jour separement.
7. Selectionner uniquement les matchs utiles.
8. Ajouter si disponible un CSV historique local pour generer les profils
   pre-match.
9. Cliquer sur **Preparer automatiquement la journee**.

Le logiciel importe seulement les fixtures selectionnees. Les fixtures
manuelles deja presentes sont conservees par defaut. Les doublons sont evites
via `api_fixture_id` et `match_id`.

API-Football apporte:

- fixtures du jour;
- pays, competition, equipes, horaire, statut;
- identifiant API conserve separement du `match_id` local;
- cotes pre-match disponibles, dans une limite configuree.

L'historique local reste utilise pour:

- profils pre-match;
- buts pour/contre;
- BTTS;
- Over/Under;
- domicile/exterieur;
- `data_quality`.

Si aucun historique compatible n'est trouve, le logiciel marque les donnees
comme faibles ou incompletes. Il ne fabrique pas de profil.

Le cache quotidien est stocke dans:

```text
data/free_data_cache/api_football_daily/
```

TTL indicatifs:

- fixtures du jour: 30 minutes;
- details fixture: 30 minutes;
- cotes pre-match: 10 minutes;
- competitions: 7 jours.

Les filtres pays, competition, amicaux, jeunes, reserves et feminines sont
appliques localement. Une seule recuperation globale par date est privilegiee
afin de preserver le quota gratuit API-Football de 100 requetes par jour.

Commandes CLI:

```powershell
$env:PYTHONPATH="src"
python main.py --mode api-football-daily-status
python main.py --mode api-football-fixtures --date 2026-07-13
python main.py --mode api-football-fixtures --date 2026-07-13 --country Iceland
python main.py --mode api-football-prepare-day --date 2026-07-13 --country Iceland --max-odds-requests 3 --preview-only
```

Mode hors ligne/cache:

```powershell
python main.py --mode api-football-fixtures --date 2026-07-13 --country Norway --cache-only
```

Le rapport est genere dans:

```text
data/reports/api_football_daily_YYYY-MM-DD_HHMMSS.md
```

Important: le catalogue API et les fixtures du jour sont separes. Par exemple,
`Norway: 17 competitions connues` ne signifie pas `17 matchs aujourd'hui`.

Rappel securite: API-Football est utilise uniquement en lecture seule. Aucune
connexion bookmaker, aucune mise, aucun ordre, aucun cash-out, aucune
validation automatique. `SOFTWARE_APPROVED` reste toujours egal a `0`.

## Tests

```powershell
$env:PYTHONPATH="src"
python -m unittest discover -s tests
```

Les tests verifient notamment que `SOFTWARE_APPROVED` reste toujours egal a `0`.
# Assistant journee (V2.2)

L'onglet **Assistant journee** regroupe la preparation courante dans un parcours simple :

1. choisir la date et le championnat ;
2. charger le CSV historique du championnat, par exemple `NOR.csv` ;
3. coller les matchs sous la forme `18:00 Bodo/Glimt - Molde`, ou saisir un match dans le formulaire ;
4. cliquer sur **Preparer automatiquement la journee**.

Le bouton cree des identifiants stables, enregistre les fixtures, genere les statistiques historiques en mode `fill-empty-only`, recalcule les signaux existants, lance l'apercu des cotes configure s'il est disponible et produit la shortlist compacte. Les details techniques restent dans l'expander **Details avances**.

L'ecran indique ensuite les equipes reconnues, la qualite des donnees, le signal principal et l'action humaine encore necessaire : marche a saisir, live a confirmer, surveillance uniquement ou match ecarte. **Top surveillance ne signifie jamais validation.**

**Exporter la journee preparee** regenere le CSV compact dans `data/shortlists/`. **Reinitialiser la journee** retire les fixtures de la date apres confirmation, sans supprimer le journal historique.

Cette orchestration ne modifie aucun score ni aucun seuil. Aucune mise ou action n'est generee. `SOFTWARE_APPROVED = 0` reste une garantie absolue.

# Free Data Hub (V2.3)

La V2.3 ajoute une couche centrale de donnees gratuites en lecture seule :

```text
src/football_assistant_clean/free_data_hub/
```

Les autres modules doivent passer par `FreeDataHubService` plutot que par un
fournisseur directement. Le service peut lister les competitions connues,
charger les fixtures, resultats, classements, historiques, preparer une journee
et produire un rapport de couverture.

Sources prevues :

- `football-data.org` : fixtures, resultats et classements si une cle API est
  configuree ;
- `OpenLigaDB` : source gratuite secondaire selon la couverture disponible ;
- `OpenFootball / football.json` : fichiers JSON locaux ou caches sans cle API ;
- `Football-Data.co.uk` : CSV historiques fournis ou telecharges manuellement ;
- provider local : CSV/JSON personnels de secours.

Le systeme ne suppose jamais qu'une source est exhaustive. Si les donnees sont
absentes, anciennes, contradictoires ou incompletes, la couverture est degradee
et les warnings sont conserves.

## Configuration Free Data Hub

Copier `.env.example` vers `.env` si une configuration locale est necessaire :

```powershell
FOOTBALL_DATA_ORG_ENABLED=false
FOOTBALL_DATA_ORG_API_KEY=
OPENLIGADB_ENABLED=true
OPENFOOTBALL_ENABLED=true
FOOTBALL_DATA_UK_ENABLED=true
LOCAL_DATA_PROVIDER_ENABLED=true
FREE_DATA_CACHE_ENABLED=true
FREE_DATA_OFFLINE_FALLBACK=true
```

Ne jamais versionner une vraie cle API. Les logs masquent les secrets.

## Cache, registres et alias

- Cache local : `data/free_data_cache/`
- Logs : `data/free_data_logs/`
- Registre competitions : `data/config/competition_registry.json`
- Alias equipes : `data/config/team_aliases.json`

Le cache permet de continuer en mode degrade si le reseau ou une API est
indisponible. Les alias d'equipes restent prudents : un match ambigu n'est pas
fusionne automatiquement.

## Commandes CLI V2.3

```powershell
$env:PYTHONPATH="src"
python main.py --mode free-data-status
python main.py --mode free-data-competitions --country Norway
python main.py --mode free-data-fixtures --date 2026-06-28 --country Norway
python main.py --mode free-data-prepare-day --date 2026-06-28 --country Norway --preview-only
```

Ces commandes fonctionnent meme sans cle `football-data.org`, avec les sources
sans cle, les fichiers locaux ou le cache disponible.

## Workflow Streamlit V2.3

Dans **Assistant journee**, choisir :

1. `Mode automatique gratuit` ;
2. une date ;
3. un pays ou une competition si besoin ;
4. `Rechercher les competitions disponibles` ;
5. `Preparer automatiquement la journee`.

Le logiciel tente alors de charger les fixtures gratuites, normalise les equipes,
mesure la couverture, signale les donnees manquantes et conserve les details
techniques dans les expanders avances. Si la couverture est faible, le resultat
reste prudent (`LOW_DATA`, `WATCH_ONLY` ou absence de validation).

L'onglet **Sources gratuites** affiche le statut des providers, leurs capacites,
le cache et la couverture par competition.

## Limites V2.3

- Les fournisseurs gratuits peuvent changer de format, quota ou couverture.
- `football-data.org` necessite une cle pour les donnees reseau.
- OpenFootball et Football-Data.co.uk sont traites en priorite via fichiers
  locaux/caches, sans clonage automatique au lancement.
- Une bonne couverture de donnees ne valide jamais un pari.
- Une couverture faible ne renforce jamais artificiellement un signal.

Rappel securite :

```text
Aucun bookmaker connecte.
Aucune mise automatique.
Aucun ordre.
Aucun cash-out.
SOFTWARE_APPROVED = 0.
```

# Historiques locaux gratuits (V2.6.2)

La V2.6.2 ajoute une couche **Free Historical Data Rescue** pour exploiter les
fichiers historiques gratuits deja presents localement, notamment les classeurs
Football-Data.co.uk et les exports nationaux.

## Sources prises en charge

Placer les fichiers dans :

```text
data/football_data_history/raw/
```

Le scanner lit recursivement :

- les classeurs `all-euro-data-YYYY-YYYY.xlsx` multi-feuilles ;
- les classeurs nationaux comme `BRA.xlsx`, `NOR.xlsx`, `SWE.xlsx` ;
- les CSV compatibles avec les colonnes historiques habituelles.

Les formats reconnus incluent les schemas `HomeTeam/AwayTeam/FTHG/FTAG` et
`Home/Away/HG/AG`. Les dates sont interpretees prudemment en day-first, avec
warning lorsque la date est ambigue.

## Cache normalise

L'import genere :

```text
data/football_data_history/normalized/football_data_matches_normalized.csv
data/football_data_history/normalized/football_data_historical_odds.csv
data/football_data_history/manifests/local_history_manifest.json
data/football_data_history/reports/
```

Les cotes historiques sont stockees dans un fichier separe avec
`historical_only=True`. Elles servent uniquement au diagnostic historique et ne
remplacent jamais les cotes actuelles The Odds API, API-Football ou manuelles.

## Commandes CLI

```powershell
$env:PYTHONPATH="src"
python main.py --mode local-history-scan --dry-run
python main.py --mode local-history-import --refresh
python main.py --mode local-history-status
python main.py --mode local-history-coverage --date 2026-07-13
python main.py --mode local-history-validate
```

Sans `--refresh`, l'import reutilise le cache si les fichiers source n'ont pas
change. Le premier import complet peut prendre plusieurs minutes selon le volume
des classeurs.

## Streamlit

Dans l'onglet **Stats pre-match**, la section **Historiques locaux gratuits**
permet de :

1. scanner les fichiers historiques ;
2. importer ou actualiser le cache normalise ;
3. verifier la couverture des fixtures de la date ;
4. consulter les rapports et warnings.

Dans **Assistant journee**, ce cache peut alimenter les statistiques pre-match
avant de retomber sur l'historique API ou sur un mode donnees limitees.

## Limites

- Un fichier historique local ne garantit pas que les equipes API-Football ont
  exactement les memes noms.
- Les promotions, relegations et changements de division sont signales comme
  historique croise lorsque c'est detectable.
- Les matchs futurs sont exclus des profils afin d'eviter toute fuite temporelle.
- Les cotes historiques ne sont jamais traitees comme des cotes de marche
  actuelles.

Rappel securite : aucune strategie ni aucun scoring n'est modifie par cet
import. Aucune mise automatique, aucun ordre bookmaker, aucun cash-out et aucune
validation automatique ne sont ajoutes. `SOFTWARE_APPROVED = 0`.

## Registre alias equipes locales (V2.6.3)

La V2.6.3 ajoute un rapprochement auditable entre les noms API-Football et les
noms presents dans l'historique local Football-Data.

Registre :

```text
data/football_data_history/team_aliases.csv
```

Champs principaux :

- `country`
- `league`
- `alias`
- `canonical_name`
- `source`
- `reason`
- `confidence`
- `reviewed`

Le rapprochement suit un ordre prudent : nom exact, nom normalise exact, alias
verifie dans le bon pays/championnat, puis diagnostic fuzzy sans fusion
automatique. Si un nom exact existe seulement dans un historique ancien mais
qu'un alias verifie pointe vers un historique plus recent dans le meme contexte,
l'alias peut etre utilise avec warning explicite.

Cas corrige : `Hangzhou Greentown - Qingdao Jonoon` est rapproche avec
`Zhejiang Professional - Qingdao Hainiu` dans `China / Super League`, ce qui
permet d'utiliser l'historique local recent avant le fallback API-Football.

Les diagnostics de couverture conservent le nom API, le nom local, le nom
canonique, la methode de rapprochement, l'alias utilise et la confiance. Une
rencontre non couverte reste en `LOCAL_HISTORY_UNAVAILABLE` ou fallback prudent.

Cette couche ne modifie ni les strategies, ni le scoring, ni les seuils. Elle ne
transforme aucune cote historique en cote actuelle. `SOFTWARE_APPROVED = 0`.
