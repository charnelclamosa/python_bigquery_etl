from pathlib import Path
import logging
import pandas as pd
from io import BytesIO
from google.cloud import bigquery, storage
from src.logging_config import configure_logging
from src.util import get_str_date

# Map each dimension to its columns, with the merge key first.
DIMENSION_COLUMNS = {
  "dim_agency": (
    "agency_key", "agency_id", "agency_name",
  ),
  "dim_complaint_type": (
    "complaint_type_key", "complaint_type", "descriptor",
  ),
  "dim_location": (
    "location_key", "incident_zip", "incident_address", "street_name",
    "address_type", "landmark", "city", "police_precinct", "borough",
    "latitude", "longitude",
  ),
  "dim_status": (
    "status_key", "status",
  ),
  "dim_date": (
    "date_key", "full_date", "day", "month", "month_name",
    "quarter", "year", "day_of_week",
  ),
}

FACT_ATTRIBUTES = (
  "agency_key", "complaint_type_key", "location_key", "status_key",
  "date_key", "resolution_date_key", "created_date",
  "resolution_action_updated_date", "complaint_count",
)

configure_logging()
logger = logging.getLogger(__name__)

def get_gcs_blob(bucket_name, destination):
  """
  Create a reference to an object in a Cloud Storage bucket.

  Parameters
  ----------
  bucket_name : str
    Name of the bucket, without the `gs://` prefix.
  destination : str
    Object name within the bucket, including any folder prefixes.

  Returns
  -------
  blob : google.cloud.storage.blob.Blob
    Reference to the destination object.
  """
  client = storage.Client()
  blob = client.bucket(bucket_name).blob(destination)

  return blob

def save_df_locally(df, local_dir, destination, file_format="csv"):
  """
  Save a DataFrame locally as CSV or Parquet without its index.

  Parameters
  ----------
  df : pandas.DataFrame
    DataFrame to save.
  local_dir : str or pathlib.Path
    Base directory for local output.
  destination : str
    Relative output path, including the filename and extension.
  file_format : str, optional`
    Output format, choose from {'csv', 'parquet'}. Default is 'csv'.

  Returns
  -------
  str
    Path to the saved file.

  Raises
  ------
  ValueError
    If `file_format` is neither 'csv' nor 'parquet'.
  """
  if file_format not in {"csv", "parquet"}:
    raise ValueError("file_format must be 'csv' or 'parquet'.")
  path = Path(local_dir) / destination
  path.parent.mkdir(parents=True, exist_ok=True)

  if file_format == "csv":
    df.to_csv(path, index=False)
  else:
    df.to_parquet(path, engine="pyarrow", index=False)

  return str(path)


def save_csv(df, destination, bucket_name=None, local_dir="data"):
  """
  Save a DataFrame as CSV locally or directly to Cloud Storage.

  Parameters
  ----------
  df : pandas.DataFrame
    DataFrame to save.
  destination : str
    Relative file path or Cloud Storage object name, including the
    filename and `.csv` extension.
  bucket_name : str or None, optional
    Destination bucket name, without the `gs://` prefix. If None,
    save locally. Default is None.
  local_dir : str or pathlib.Path, optional
    Base directory for local output. Ignored when `bucket_name` is
    provided. Default is 'data'.

  Returns
  -------
  str
    Local file path or `gs://` URI of the saved CSV.

  Raises
  ------
  ValueError
    If `bucket_name` is empty or contains only whitespace.
  """
  if bucket_name is not None:
    if not bucket_name.strip():
      raise ValueError("bucket_name must not be empty.")
    
    blob = get_gcs_blob(bucket_name, destination)

    blob.upload_from_string(df.to_csv(index=False), 
      content_type="text/csv; charset=utf-8")

    return f"gs://{bucket_name}/{destination}"

  path = save_df_locally(df, local_dir, destination)

  return str(path)

def save_parquet(df, destination, bucket_name=None, local_dir="data"):
  """
  Save a DataFrame as Parquet locally or directly to Cloud Storage.

  Parameters
  ----------
  df : pandas.DataFrame
    DataFrame to save.
  destination : str
    Relative file path or Cloud Storage object name, including the
    filename and `.parquet` extension.
  bucket_name : str or None, optional
    Destination bucket name, without the `gs://` prefix. If None,
    save locally. Default is None.
  local_dir : str or pathlib.Path, optional
    Base directory for local output. Ignored when `bucket_name` is
    provided. Default is 'data'.

  Returns
  -------
  str
    Local file path or `gs://` URI of the saved Parquet file.

  Raises
  ------
  ValueError
    If `bucket_name` is empty or contains only whitespace.
  """
  if bucket_name is not None:
    if not bucket_name.strip():
      raise ValueError("bucket_name must not be empty.")
    
    blob = get_gcs_blob(bucket_name, destination)

    with BytesIO() as buffer:
      df.to_parquet(buffer, engine="pyarrow", index=False)

      blob.upload_from_file(
        buffer,
        rewind=True,
        content_type="application/octet-stream")
      
    return f"gs://{bucket_name}/{destination}"

  path = save_df_locally(df, local_dir, destination, file_format="parquet")

  return str(path)
    
def load_parquet_to_staging(
  client: bigquery.Client,
  source_uri: str,
  table_id: str,
) -> int:
  """
  Replace a BigQuery staging table with a Parquet file from GCS.

  Parameters
  ----------
  client : bigquery.Client
    Client used to submit the load job.
  source_uri : str
    GCS URI of the Parquet file.
  table_id : str
    Fully qualified staging table ID.

  Returns
  -------
  row_count : int
    Number of rows loaded into the staging table.
  """
  if not source_uri.startswith("gs://"):
    raise ValueError(
      f"Expected a gs:// URI for {table_id}, got {source_uri!r}.")

  job_config = bigquery.LoadJobConfig(
    source_format=bigquery.SourceFormat.PARQUET,
    write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE)

  logger.info("Loading %s into %s", source_uri, table_id)
  load_job = client.load_table_from_uri(
    source_uri, table_id, job_config=job_config)
  load_job.result()

  row_count = load_job.output_rows
  logger.info("Loaded %s rows into %s", row_count, table_id)
  return row_count

def load_modeled_tables_to_staging(
  modeled_paths: dict[str, dict[str, str]],
  staging_dataset: str,
) -> dict[str, int]:
  """
  Load the modeled Parquet files into BigQuery staging.

  Parameters
  ----------
  modeled_paths : dict
    Export paths by table name. Each entry contains a ``parquet`` URI.
  staging_dataset : str
    Dataset ID within the client's project.

  Returns
  -------
  loaded_rows : dict
    Loaded row counts by table name.
  """
  loaded_rows = {}

  with bigquery.Client() as client:
    staging = f"{client.project}.{staging_dataset}"

    for table_name, paths in modeled_paths.items():
      loaded_rows[table_name] = load_parquet_to_staging(
        client, source_uri=paths["parquet"], table_id=f"{staging}.{table_name}")

  return loaded_rows

def _merge_statement(
  *,
  source_table: str,
  target_table: str,
  match_key: str,
  columns: tuple[str, ...],
  update_columns: tuple[str, ...] = (),
) -> str:
  """
  Build a MERGE with explicit insert columns and optional updates.
  """
  insert_columns = ", ".join(f"`{column}`" for column in columns)
  insert_values = ", ".join(f"source.`{column}`" for column in columns)

  clauses = [
    f"MERGE `{target_table}` AS target",
    f"USING `{source_table}` AS source",
    f"ON target.`{match_key}` = source.`{match_key}`"
  ]

  if update_columns:
    assignments = ",\n    ".join(
      f"`{column}` = source.`{column}`" for column in update_columns)
    clauses.extend([
      "WHEN MATCHED THEN",
      f"  UPDATE SET\n    {assignments}",
    ])

  clauses.extend([
    "WHEN NOT MATCHED THEN",
    f"  INSERT ({insert_columns})",
    f"  VALUES ({insert_values});",
  ])

  return "\n".join(clauses)


def merge_modeled_tables_to_warehouse(
  staging_dataset: str,
  warehouse_dataset: str,
) -> None:
  """
  Merge the staged dimensions and fact table in one transaction.

  Parameters
  ----------
  staging_dataset : str
    Dataset ID containing the staged batch.
  warehouse_dataset : str
    Dataset ID containing the destination tables.
  """
  if staging_dataset == warehouse_dataset:
    raise ValueError("Staging and warehouse must be different datasets.")

  with bigquery.Client() as client:
    staging = f"{client.project}.{staging_dataset}"
    warehouse = f"{client.project}.{warehouse_dataset}"
    statements = ["BEGIN TRANSACTION;"]

    for table_name, columns in DIMENSION_COLUMNS.items():
      update_columns = ("agency_name",) if table_name == "dim_agency" else ()
      statement = _merge_statement(
        source_table=f"{staging}.{table_name}",
        target_table=f"{warehouse}.{table_name}",
        match_key=columns[0],
        columns=columns,
        update_columns=update_columns)
      statements.append(statement)

    fact_statement = _merge_statement(
      source_table=f"{staging}.fact_complaints",
      target_table=f"{warehouse}.fact_complaints",
      match_key="complaint_id",
      columns=("complaint_key", "complaint_id", *FACT_ATTRIBUTES),
      update_columns=FACT_ATTRIBUTES)
    statements.extend([fact_statement, "COMMIT TRANSACTION;"])

    query = "\n\n".join(statements)
    logger.info("Merging staged batch from %s into %s", staging, warehouse)
    client.query(query).result()
    logger.info("Warehouse merge committed for %s", warehouse)

def verify_staged_complaints_in_warehouse(
  staging_dataset: str,
  warehouse_dataset: str,
) -> None:
  """
  Verify that every staged complaint ID exists in the warehouse.

  Parameters
  ----------
  staging_dataset : str
    Dataset ID containing the staged fact table.
  warehouse_dataset : str
    Dataset ID containing the merged fact table.

  Raises
  ------
  ValueError
    If at least one staged complaint ID is missing from the warehouse.
  """
  with bigquery.Client() as client:
    staging_table = f"{client.project}.{staging_dataset}.fact_complaints"
    warehouse_table = f"{client.project}.{warehouse_dataset}.fact_complaints"

    query = f"""
      SELECT COUNT(*) AS missing_count
      FROM \`{staging_table}\` AS staged
      WHERE NOT EXISTS (
        SELECT 1
        FROM \`{warehouse_table}\` AS loaded
        WHERE loaded.complaint_id = staged.complaint_id
      )
    """
    result = next(iter(client.query(query).result()))

  if result.missing_count > 0:
    raise ValueError(
      f"{result.missing_count:,} staged complaints are missing "
      f"from {warehouse_table}.")

  logger.info("Warehouse check passed for %s", warehouse_table)
  