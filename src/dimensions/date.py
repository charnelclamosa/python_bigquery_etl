import pandas as pd


def date_key(timestamps: pd.Series) -> pd.Series:
  """
  Convert timestamps to calendar date keys.

  Parameters
  ----------
  timestamps : pd.Series
    Datetime values used to derive calendar dates.

  Returns
  -------
  pd.Series
    Nullable integer keys in YYYYMMDD format, aligned to the input index.
    Missing timestamps produce missing keys.
  """
  return timestamps.dt.strftime("%Y%m%d").astype("Int64")


def build_date(created: pd.Series, updated: pd.Series) -> pd.DataFrame:
  """
  Build the shared date dimension for complaint creation and action updates.

  Parameters
  ----------
  created : pd.Series
    Complaint creation timestamps.
  updated : pd.Series
    Resolution action update timestamps, which may contain missing values.

  Returns
  -------
  pd.DataFrame
    One row per distinct calendar date across both inputs, sorted from
    earliest to latest.
  """
  dates = (
    pd.concat([created, updated], ignore_index=True)
    .dropna()
    .dt.normalize()
    .drop_duplicates()
    .sort_values(ignore_index=True)
  )

  calendar = dates.dt
  return pd.DataFrame({
    "date_key": date_key(dates),
    "full_date": calendar.date,
    "day": calendar.day,
    "month": calendar.month,
    "month_name": calendar.month_name(),
    "quarter": calendar.quarter,
    "year": calendar.year,
    "day_of_week": calendar.day_name(),
  })