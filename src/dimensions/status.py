import pandas as pd
from src.dimensions.common import build_dimension


def build_status(records: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
  """
  Build the status dimension and map each complaint to its status key.

  Parameters
  ----------
  records : pd.DataFrame
    Cleaned complaint records containing the ``status`` column.

  Returns
  -------
  dimension : pd.DataFrame
    One row per distinct status, with a ``status_key``.
  status_keys : pd.Series
    One key per input row, aligned to the input index.
  """
  attributes = records[["status"]].astype("string")
  return build_dimension(attributes, key_column="status_key")