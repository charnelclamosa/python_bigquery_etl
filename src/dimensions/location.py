import pandas as pd
from src.dimensions.common import build_dimension


LOCATION_TYPES = {
  "incident_zip": "string",
  "incident_address": "string",
  "street_name": "string",
  "address_type": "string",
  "landmark": "string",
  "city": "string",
  "police_precinct": "string",
  "borough": "string",
  "latitude": "float64",
  "longitude": "float64",
}
COORDINATE_COLUMNS = ["latitude", "longitude"]


def build_location(records: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
  """
  Build the location dimension and map each complaint to its location key.

  Parameters
  ----------
  records : pd.DataFrame
    Cleaned complaint records containing the columns in ``LOCATION_TYPES``.

  Returns
  -------
  dimension : pd.DataFrame
    One row per distinct combination of location attributes, with a
    ``location_key``.
  location_keys : pd.Series
    One key per input row, aligned to the input index.
  """
  attributes = records[list(LOCATION_TYPES)].astype(LOCATION_TYPES)
  coordinates = attributes[COORDINATE_COLUMNS]

  # Normalize signed zero so -0.0 and 0.0 hash to the same key.
  attributes[COORDINATE_COLUMNS] = coordinates.mask(
    coordinates.eq(0), 0.0,
  )

  return build_dimension(attributes, key_column="location_key")