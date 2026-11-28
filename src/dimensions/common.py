import hashlib
import json
import pandas as pd


def stable_key(values: tuple) -> int:
  """
  Generate a deterministic signed 64-bit key.

  Parameters
  ----------
  values : tuple
    Normalized, JSON-serializable values in a consistent column order.

  Returns
  -------
  int
    Key derived from the first eight bytes of the SHA-256 digest.
  """
  payload = json.dumps(values, ensure_ascii=False, separators=(",", ":"))
  digest = hashlib.sha256(payload.encode("utf-8")).digest()

  return int.from_bytes(digest[:8], byteorder="big", signed=True)


def build_dimension(
  attributes: pd.DataFrame,
  key_column: str,
) -> tuple[pd.DataFrame, pd.Series]:
  """
  Build a dimension table and map each input row to its dimension key.

  Parameters
  ----------
  attributes : pd.DataFrame
    Dimension attributes in the column order used to generate keys.
  key_column : str
    Name of the generated key column.

  Returns
  -------
  dimension : pd.DataFrame
    One row per distinct attribute combination, in first-seen order.
  row_keys : pd.Series
    One key per input row, aligned to the input index.

  Raises
  ------
  ValueError
    If two distinct attribute combinations generate the same key.
  """
  # Use a single representation for missing values during hashing.
  normalized = attributes.astype(object).where(attributes.notna(), None)
  identities = list(normalized.itertuples(index=False, name=None))
  keys_by_identity = {
    identity: stable_key(identity)
    for identity in dict.fromkeys(identities)
  }

  if len(set(keys_by_identity.values())) != len(keys_by_identity):
    raise ValueError(f"Key collision in {key_column}")

  row_keys = pd.Series(
    [keys_by_identity[identity] for identity in identities],
    index=attributes.index,
    name=key_column,
    dtype="int64")

  dimension = attributes.copy()
  dimension.insert(0, key_column, row_keys.to_numpy())
  dimension = dimension.drop_duplicates(subset=key_column, ignore_index=True)

  return dimension, row_keys