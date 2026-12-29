"""Time-series pack: datasets sampled at timepoints, with trajectories."""

from packkit import Modality, Pack

PACK = Pack(
    name="timeseries",
    title="Time series",
    description=(
        "Measurements over timepoints. Uses the core timepoints table; features "
        "are of any type (custom by default)."
    ),
    modalities={"time_series": Modality(feature_type="custom")},
    web_view="trajectory",
)
