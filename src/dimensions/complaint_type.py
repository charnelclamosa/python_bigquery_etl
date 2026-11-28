import pandas as pd
from src.dimensions.common import build_dimension


def build_complaint_type(
  records: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Series]:
  """
  Build the complaint type dimension and map each complaint to its key.

  Parameters
  ----------
  records : pd.DataFrame
    Cleaned complaint records containing ``complaint_type`` and
    ``descriptor``.

  Returns
  -------
  dimension : pd.DataFrame
    One row per distinct complaint type and descriptor pair, with a
    ``complaint_type_key``.
  complaint_type_keys : pd.Series
    One key per input row, aligned to the input index.
  """
  attributes = records[["complaint_type", "descriptor"]].astype("string")
  
  return build_dimension(attributes, key_column="complaint_type_key")