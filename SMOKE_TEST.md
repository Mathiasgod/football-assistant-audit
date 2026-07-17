# Smoke test local Windows

Objectif: verifier le lancement et l'usage de base sans ajouter d'action
automatique.

## Installation

Depuis PowerShell, dans le dossier `football_assistant_clean`:

```powershell
pip install -e ".[ui]"
```

Si PowerShell bloque les scripts:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_diagnostics.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\run_app.ps1
```

## Diagnostic

```powershell
.\run_diagnostics.ps1
```

Verifier:

- Python OK ;
- `src` detecte ;
- dossiers `data`, `reports`, `backups`, `odds_snapshots`, `odds_logs` OK ;
- `ODDS_READ_ONLY = True` ;
- `SOFTWARE_APPROVED = 0`.

## Lancement interface

```powershell
.\run_app.ps1
```

Verifier les onglets:

1. `Preparation`
2. `Stats pre-match`
3. `Cotes auto`
4. `Matchs du jour`
5. `Saisie marche`
6. `Saisie live`
7. `Decision`
8. `Journal`
9. `Bilan`
10. `Diagnostics`

## Parcours minimum

1. Ajouter ou importer une fixture.
2. Saisir ou importer des stats pre-match.
3. Importer `examples/sample_odds_feed.csv` dans `Cotes auto`.
4. Saisir un live simple: minute, score, tempo, pressure, tirs.
5. Ouvrir `Decision` et verifier les blocs strategie.
6. Journaliser une decision humaine `WATCHED_ONLY` ou `NOT_PLAYED`.
7. Generer le `Bilan`.
8. Lancer `Diagnostics`.

## Securite

Le logiciel ne valide jamais un pari.

```text
SOFTWARE_APPROVED = 0
```

Aucune mise automatique. Aucun ordre bookmaker. Aucun cash-out automatique.
