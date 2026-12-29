"""Time-series pack: datasets sampled at timepoints, with trajectories."""

from packkit import Modality, Pack


def require_time_unit(dataset) -> None:
    if dataset.modality == "time_series" and not dataset.time_unit:
        raise ValueError("time_unit is required when modality is 'time_series'")


PACK = Pack(
    name="timeseries",
    title="Time series",
    description=(
        "Measurements over timepoints. Uses the core timepoints table; features "
        "are of any type (custom by default)."
    ),
    modalities={"time_series": Modality(feature_type="custom")},
    web_view="trajectory",
    dataset_rules=(require_time_unit,),
)
