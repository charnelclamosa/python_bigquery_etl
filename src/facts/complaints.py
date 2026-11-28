import pandas as pd
from src.dimensions.agency import build_agency
from src.dimensions.common import stable_key
from src.dimensions.complaint_type import build_complaint_type
from src.dimensions.date import build_date, date_key
from src.dimensions.location import build_location
from src.dimensions.status import build_status


def build_complaint_tables(cleaned: pd.DataFrame) -> dict[str, pd.DataFrame]:
  """
  Build the complaint fact table and its five dimensions.

  Parameters
  ----------
  cleaned : pd.DataFrame
    Cleaned records with one row per ``unique_key``. Creation and
    resolution action update timestamps must have datetime dtypes.

  Returns
  -------
  dict[str, pd.DataFrame]
    The fact and dimension DataFrames, keyed by warehouse table name.

  Raises
  ------
  ValueError
    If a complaint ID is missing or duplicated, a creation timestamp
    is missing, or two complaint IDs generate the same key.
  """
  records = cleaned.reset_index(drop=True)
  complaint_ids = records["unique_key"].astype("string").str.strip()

  if complaint_ids.isna().any() or complaint_ids.eq("").any():
    raise ValueError("Every complaint must have a unique_key.")
  if not complaint_ids.is_unique:
    raise ValueError("Expected one row per unique_key.")

  created = records["created_date"]
  updated = records["resolution_action_updated_date"]

  if created.isna().any():
    raise ValueError("Every complaint must have a valid created_date.")

  complaint_keys = pd.array(
    [stable_key((complaint_id,)) for complaint_id in complaint_ids],
    dtype="int64")
  fact = pd.DataFrame({
    "complaint_key": complaint_keys,
    "complaint_id": complaint_ids,
    "created_date": created,
    "resolution_action_updated_date": updated,
    "date_key": date_key(created),
    "resolution_date_key": date_key(updated),
    "complaint_count": 1,
  })

  if not fact["complaint_key"].is_unique:
    raise ValueError("Key collision in complaint_key.")

  agency, agency_keys = build_agency(records)
  complaint_type, complaint_type_keys = build_complaint_type(records)
  location, location_keys = build_location(records)
  status, status_keys = build_status(records)

  fact["agency_key"] = agency_keys
  fact["complaint_type_key"] = complaint_type_keys
  fact["location_key"] = location_keys
  fact["status_key"] = status_keys

  return {
    "dim_agency": agency,
    "dim_complaint_type": complaint_type,
    "dim_location": location,
    "dim_status": status,
    "dim_date": build_date(created, updated),
    "fact_complaints": fact,
  }