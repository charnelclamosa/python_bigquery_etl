import pandas as pd

from src.dimensions.common import build_dimension


def build_agency(records: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
  """
  Build the agency dimension and map each complaint to an agency key.

  Parameters
  ----------
  records : pd.DataFrame
    Cleaned complaint records containing ``agency`` and ``agency_name``.

  Returns
  -------
  dimension : pd.DataFrame
    One row per distinct agency code and name pair, with an ``agency_key``.
  agency_keys : pd.Series
    One agency key per input row, aligned to the input index.
  """
  attributes = (
    records[["agency", "agency_name"]]
    .rename(columns={"agency": "agency_id"})
    .astype("string"))
  
  return build_dimension(attributes, key_column="agency_key")