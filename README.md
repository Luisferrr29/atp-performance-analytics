# ATP Surface Intelligence

A Streamlit research dashboard for a Master's Database Systems project. Is nationality associated with stronger performance on specific court surfaces among the January 6, 2025 ATP Top 100? The source study covers 1,076 match records, 12 ATP tournaments, and 214 tournament participants. The dashboard reads the project's Supabase PostgreSQL views and displays live-source results when configured.

## Dashboard

- **Discover** opens with “Beyond the Surface,” then presents the study metrics, threshold-qualified findings and a descriptive research conclusion. Follow the featured player-removal example into Country DNA.
- **Surface Atlas** switches the country-by-surface matrix between win percentage, advantage in percentage points, and outcomes. Highlight a country for a four-surface profile. Filter by country, surfaces, January 6 rank, and minimum active players and outcomes. Inspect cell denominators, reveal sparse countries, and compare eligible groups in the surface leaderboards.
- **Country DNA** shows a country profile, a four-surface fingerprint, sample sizes, and its strongest and weakest supported surfaces. Star Player Impact compares the original and adjusted country rates after removing one selected player, with the player's share of country wins shown separately.
- **Player Lab** explores individual profiles or compares up to four players against country and cohort benchmarks within the selected rank range. A leave-this-player-out option removes only the focal player from their country benchmark.
- **Surface Comparison Lab** compares two countries’ observed results within a surface and rank range and tests how removing one player changes the gap. The original cohort benchmark stays fixed. Both countries must meet the selected sample minimums before a gap appears.
- **Research Lab** compares country–surface results within three January 6 ranking bands and exposes player-level evidence and leave-one-player-out sensitivity where supported.
- **Methodology** documents the research question, data lineage, PostgreSQL views, measures, and limitations.

Filters are on the pages they affect. Data is cached for up to five minutes. **Refresh data** in the sidebar bypasses that cache.

## Run locally

Use Python 3.12, the version used for validation.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Configure Supabase securely

1. Ask the database administrator for a dedicated PostgreSQL login with database connection access, schema usage, and `SELECT` on `public.atp_top100_surface_stats` and `public.atp_nationality_surface_stats`. Confirm that the role can read both views, including any permissions required by the views' security settings. Use that login in place of an owner or administrator account.
2. In Supabase's **Connect** dialog, use a PostgreSQL connection string for that role. Use the session pooler if the deployment host requires IPv4. Substitute the dedicated role and encoded password using the format supplied by Supabase for your endpoint. Percent-encode special characters in URI components.
3. From the repository root, save the connection string in your local `.streamlit/secrets.toml` file, which Git ignores. Restrict the file to your account, for example with `chmod 600 .streamlit/secrets.toml` on Unix. The example below uses a placeholder.

   ```toml
   ATP_DATABASE_URL = "<Supabase PostgreSQL connection string>"
   ```

   On a hosted server, set `ATP_DATABASE_URL` through the platform's environment secret manager or Streamlit's secrets panel. The environment variable takes precedence over the local secrets file. Restart Streamlit after creating the local file.

The application requires TLS for TCP connections and defaults to `sslmode=require`. For hostname and certificate verification, use `sslmode=verify-full` and provide the Supabase CA certificate through `sslrootcert` where your hosting setup supports it. Both queries run in one read-only, repeatable-read transaction with connection and statement timeouts.

## Deploy from GitHub

Push the commit to your GitHub repository. In Streamlit Community Cloud, create an app from the desired branch, set the entry point to `app.py`, and select Python 3.12. Add `ATP_DATABASE_URL` in the app's advanced settings under **Secrets** using the TOML format above. The hosting service installs `requirements.txt`. Open the dashboard and confirm that the overview loads and that **Refresh data** can reach both Supabase views.

## Data and calculations

The study uses the fixed ATP Top 100 snapshot dated January 6, 2025. Eligible players' matches against opponents outside the Top 100 are included in the player view. The app reads the two existing views and requires no database migrations.

| View | Columns read |
| --- | --- |
| `public.atp_top100_surface_stats` | `baseline_rank`, `player_id`, `player_name`, `country_code`, `surface_category`, `wins`, `losses` |
| `public.atp_nationality_surface_stats` | `country_code`, `surface_category`, `total_wins`, `total_losses` |

The player view excludes walkovers. The dashboard uses wins divided by wins plus losses, and it combines groups by summing those counts before dividing. A group with zero competitive results has no win percentage. Each match between two cohort players contributes one outcome per player, so the outcome count can differ from the distinct match count. The source study counts describe the dataset and do not change with dashboard filters.

For full-cohort country comparisons, the dashboard uses the nationality view when its nonzero country and surface totals agree with the player view. If those totals differ, it shows a warning and uses the player view's outcomes. Player and rank filters also use player-level outcomes to keep country comparisons within the selected cohort subset. Faster Hard and Slower Hard are project-defined speed categories.

**Surface advantage** is the country win percentage minus the weighted win percentage for all cohort players on the same surface and, in Surface Atlas, within the same selected rank range. The benchmark includes the country being compared. Country highlights, country display filters and sample minimums leave it unchanged.

**Sample minimums.** An active player has at least one competitive outcome in the group. Discover defaults to three active players and 30 outcomes per highlighted country–surface group to avoid emphasizing the smallest samples. Surface Atlas, Country DNA, and Research Lab start at two active players and 10 outcomes so readers can explore smaller groups after splitting by surface or rank. These thresholds are display safeguards. A player's sporting nationality is the code used for grouping. Birthplace, upbringing, and training history require separate evidence, and the observed gaps cannot establish causation.

**Specialization spread** is the range of cohort-relative surface advantages across a country's eligible surfaces. It requires at least two eligible surfaces.

**Ranking sensitivity** reports the lowest and highest gap after leaving out each active focal-country player in turn. Each removal affects both the focal and reference counts. The check requires at least three active focal players and enough outcomes after each removal. These ranges describe sensitivity to player composition. Repeated player outcomes and the two sides of a single match can be dependent, which the aggregate views cannot resolve.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

For the PostgreSQL integration test on supported platforms, install `pgserver==0.1.4` in the same virtual environment and run the suite again. The test creates its dependency views in a disposable local PostgreSQL instance, then executes the dashboard's SQL as a SELECT-only role and verifies the transaction settings. GitHub Actions runs this check on Linux along with the calculation and Streamlit tests. Test fixture values are confined to automated tests. A hosted end-to-end check requires your own Supabase connection secret.
