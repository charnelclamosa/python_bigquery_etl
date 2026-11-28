# NYC 311 Data Pipeline

> **Status as of November 28, 2026.** The Dockerized pipeline runs end to end through BigQuery. Automated data-quality checks, Cloud Run Job deployment, and scheduling are planned.

This Python project uses FastAPI to run an incremental batch pipeline against the [NYC 311 Service Requests dataset](https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9). It demonstrates a paginated API integration, data cleaning and validation, dimensional modeling, and incremental loads into BigQuery.

## How it works

1. Fetch records from the Socrata API in pages, with retries and backoff for transient HTTP errors. The extraction starts from the saved `created_date` watermark or looks back 14 days on the first run.
2. Deduplicate records by `unique_key`, then clean and validate the data with pandas.
3. Build `fact_complaints` and five dimensions for agency, complaint type, location, status, and date.
4. Write raw CSV, cleaned Parquet, and CSV and Parquet copies of each modeled table.
5. In `uat`, upload the files to Google Cloud Storage, load the modeled Parquet files into BigQuery `staging`, and merge the dimensions and fact into `warehouse` in one transaction.
6. Save the watermark in `data/state.json` after the local exports succeed or, in `uat`, after the warehouse merge commits.

On November 28, the pipeline staged **142,698 fact rows**, committed the warehouse merge, and saved the watermark. A manual check found **zero staged complaint IDs missing from the warehouse**.

## Run locally

Run these commands from the repository root. You’ll need Docker, Make, and a `.env` file containing `APP_ENV=local`.

`make run` also mounts the Google Application Default Credentials file, including in local mode. If the file is missing at `$HOME/.config/gcloud/application_default_credentials.json`, run `gcloud auth application-default login` first.

```bash
make build  # Build the Docker image
make run    # Start the container in the background
make logs   # Follow the container logs
```

In a second terminal, check the service and trigger the pipeline. The pipeline endpoint waits for the run to finish before responding.

```bash
curl -fsS http://localhost:8080/api/healthz
curl -fsS -X POST http://localhost:8080/api/etl/run
```

A successful run returns the row counts, watermark, run ID, and output paths. Modeled files are grouped by run under `data/<run-date>/modeled/<run-id>/`. In `uat`, the response contains GCS URIs.

When you’re done, press `Ctrl+C` to exit the log stream and run `make stop` to stop and remove the container. Output files and the watermark remain under `data/` on the host.

FastAPI serves interactive API docs at [localhost:8080/docs](http://localhost:8080/docs).

## Configuration

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | Defaults to `local`, which writes outputs under `data/`. Set to `uat` to upload outputs to Google Cloud Storage and load BigQuery. |
| `GCS_BUCKET` | Required in `uat`. Use the bucket name without the `gs://` prefix. |
| `BIGQUERY_STAGING_DATASET` | Required in `uat`. Use `staging` for the existing staging dataset. |
| `BIGQUERY_WAREHOUSE_DATASET` | Required in `uat`. Use `warehouse` for the existing warehouse dataset. |
| `NYC_OPEN_DATA_TOKEN` | Optional Socrata app token. Add it to `.env` if you use one. |

For a cloud-backed run, set `APP_ENV=uat` and the bucket and dataset variables in `.env`, then recreate the container. The application credentials need access to the GCS objects and permission to run BigQuery jobs and write to the two datasets. Keep UAT runs sequential because each run replaces the contents of the same staging tables. The watermark stays in `data/state.json` in both modes.

## Run unit tests

After running `make build`, use `make test` to run the transformation unit tests with pytest in a separate Docker container. The API container can be stopped.

```bash
make test
```

## Design

The [project specification](PROJECT_SPEC.md) and [data model diagram](docs/311_service_requests_data_model.puml) describe the BigQuery warehouse. [complaints_with_dimensions.sql](sql/complaints_with_dimensions.sql) joins the fact table to all five dimensions.
