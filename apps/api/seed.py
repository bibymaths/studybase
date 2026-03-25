"""
Data seeding script for the bioinformatics platform.

Generates five highly diverse dummy studies that strictly adhere to the
Pydantic v2 StudyManifest schema and all database constraints:

* Study 1  – Massive RNA-seq (10 000 features × 50 samples), human liver,
             GEO + SRA accessions, complete Publication metadata.
* Study 2  – Time-series hours dataset (8 timepoints), human serum,
             cell-stress response trajectory data.
* Study 3  – Time-series days dataset (7 timepoints), mouse development,
             embryonic brain trajectory data.
* Study 4  – Phosphoproteomics / PTM dataset, human blood kinome profiling,
             PRIDE + ProteomeXchange accessions, Unimod PTM ontologies.
* Study 5  – Multi-omics study (RNA-seq + PTM), *C. elegans* aging,
             GEO + PRIDE accessions for a study that spans two modalities.

Usage::

    python seed.py
"""
from __future__ import annotations

import asyncio
import os
import random
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import insert, text

import models
from database import get_engine, get_sessionmaker
from manifest_schema import (
    DatasetManifest,
    FileResource,
    OntologyTerms,
    PublicationMeta,
    RepositoryAccessions,
    StudyManifest,
)

from pathlib import Path

# ---------------------------------------------------------------------------
# Reproducible random seed so tests get consistent data.
# ---------------------------------------------------------------------------
_RNG = random.Random(42)


def find_schema_path() -> Path:
    here = Path(__file__).resolve()
    candidates = [
        here.parent / "schema.sql",
        here.parent / "packages" / "db" / "schema.sql",
        here.parent.parent / "packages" / "db" / "schema.sql",
        here.parent.parent.parent / "packages" / "db" / "schema.sql",
        Path("/app/packages/db/schema.sql"),
    ]

    for path in candidates:
        if path.exists():
            return path

    raise FileNotFoundError(
        f"Could not locate schema.sql. Checked: {[str(p) for p in candidates]}"
    )


def _random_protein_sequence(length: int = 10) -> str:
    return "".join(_RNG.choices("ACDEFGHIKLMNPQRSTVWY", k=length))


def _split_sql_statements(sql: str) -> list[str]:
    """Split a SQL string into individual statements on semicolons.

    Naive splitting on ``;`` breaks PL/pgSQL function bodies that contain
    their own semicolons inside dollar-quoted blocks (``$$ ... $$``).
    This helper scans the string character-by-character and only splits on
    semicolons that are outside any dollar-quoted block.
    """
    statements: list[str] = []
    buf = ""
    i = 0
    length = len(sql)
    while i < length:
        ch = sql[i]
        if ch == "$":
            # Look for the closing $ of a dollar-quote tag (e.g. ``$tag$``).
            end_tag = sql.find("$", i + 1)
            if end_tag != -1:
                tag = sql[i : end_tag + 1]
                close = sql.find(tag, end_tag + 1)
                if close != -1:
                    # Consume the entire dollar-quoted block verbatim.
                    buf += sql[i : close + len(tag)]
                    i = close + len(tag)
                    continue
        if ch == ";":
            stmt = buf.strip()
            if stmt:
                statements.append(stmt)
            buf = ""
        else:
            buf += ch
        i += 1
    # Handle a trailing statement with no closing semicolon.
    if buf.strip():
        statements.append(buf.strip())
    return statements


async def reset_schema() -> None:
    """Create all tables from the schema.sql file.

    The schema file location is resolved in this order:
    1. ``SCHEMA_SQL_PATH`` environment variable (set in Docker via docker-compose).
    2. Relative path from the repo root (works for local development outside Docker).
    """
    engine = get_engine()
    schema_env = os.environ.get("SCHEMA_SQL_PATH")
    if schema_env:
        schema_path = Path(schema_env)
    else:
        # Local dev: repo root is 2 levels up from apps/api/seed.py
        schema_path = find_schema_path()
    schema_sql = schema_path.read_text()

    # Split on semicolons while respecting dollar-quoted PL/pgSQL blocks
    # (e.g. $$ ... $$ bodies used in trigger functions).
    statements = _split_sql_statements(schema_sql)

    async with engine.begin() as conn:
        for stmt in statements:
            await conn.execute(text(stmt))


# ---------------------------------------------------------------------------
# Helpers for building manifest-validated JSONB blobs
# ---------------------------------------------------------------------------

def _build_study_jsonb(
    *,
    study_name: str,
    description: str | None,
    datasets: list[DatasetManifest],
    file_resources: list[FileResource],
    ontology: OntologyTerms,
    publication: PublicationMeta | None = None,
    accessions: RepositoryAccessions | None = None,
) -> dict[str, Any]:
    """Validate the study manifest and return serialisable JSONB blobs.

    Raises ``pydantic.ValidationError`` when any constraint is violated so
    issues surface early during seeding rather than at query time.
    """
    manifest = StudyManifest(
        study_name=study_name,
        description=description,
        file_resources=file_resources,
        datasets=datasets,
        ontology=ontology,
        publication=publication,
        accessions=accessions,
    )
    return {
        "ontology": manifest.ontology.model_dump(exclude_none=True),
        "publication": (
            manifest.publication.model_dump(exclude_none=True)
            if manifest.publication
            else None
        ),
        "accessions": (
            manifest.accessions.model_dump(exclude_none=True)
            if manifest.accessions
            else None
        ),
    }


# ---------------------------------------------------------------------------
# Bulk-insert helpers
# ---------------------------------------------------------------------------

_BATCH_SIZE = 2000


async def _bulk_insert_measurements(
    session: Any, rows: list[dict] | Any, *, batch_size: int = _BATCH_SIZE
) -> int:
    """Insert measurement rows in batches to stay within parameter limits.

    Accepts either a plain ``list[dict]`` or any iterable that yields row
    dicts.  Using a generator keeps memory usage constant regardless of the
    total number of rows (important for the 500 000-row Study 1 dataset).

    Returns the total number of rows inserted.
    """
    total = 0
    batch: list[dict] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= batch_size:
            await session.execute(insert(models.Measurement), batch)
            total += len(batch)
            batch = []
    if batch:
        await session.execute(insert(models.Measurement), batch)
        total += len(batch)
    return total


# ---------------------------------------------------------------------------
# Per-study seed functions
# ---------------------------------------------------------------------------

async def _seed_study1_rnaseq_massive(session: Any) -> models.Study:
    """Study 1 – Massive RNA-seq: 10 000 features × 50 samples, human liver."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    # Build and validate manifest JSONB blobs.
    placeholder_file = FileResource(filename="rnaseq_matrix.csv", file_type="text/csv")
    dataset_manifest = DatasetManifest(
        name="Liver RNA-seq Dataset",
        modality="rna_seq",
        matrix_file="rnaseq_matrix.csv",
        description="High-throughput bulk RNA-seq profiling of human hepatocellular carcinoma vs. normal liver",
    )
    ontology = OntologyTerms(
        ncbi_taxon_id=9606,
        tissue_bto="BTO:0000759",
        disease_mondo="MONDO:0007256",
    )
    publication = PublicationMeta(
        title="Comprehensive transcriptomic landscape of hepatocellular carcinoma",
        pmid="34567890",
        doi="10.1038/s41588-023-00001-1",
        journal="Nature Genetics",
        year=2023,
    )
    accessions = RepositoryAccessions(geo="GSE202400", sra="SRP350001")

    jsonb = _build_study_jsonb(
        study_name="Massive RNA-seq Liver Atlas",
        description="10 000-gene × 50-sample bulk RNA-seq of HCC and matched normals",
        datasets=[dataset_manifest],
        file_resources=[placeholder_file],
        ontology=ontology,
        publication=publication,
        accessions=accessions,
    )

    study = models.Study(
        name="Massive RNA-seq Liver Atlas",
        description="10 000-gene × 50-sample bulk RNA-seq of HCC and matched normals",
        ontology=jsonb["ontology"],
        publication=jsonb["publication"],
        accessions=jsonb["accessions"],
        created_at=now,
        updated_at=now,
    )
    session.add(study)
    await session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Liver RNA-seq Dataset",
        description="High-throughput bulk RNA-seq profiling of human hepatocellular carcinoma vs. normal liver",
        modality="rna_seq",
        status="ok",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=now,
        updated_at=now,
    )
    session.add(dataset)
    await session.flush()

    # 50 samples (25 tumour + 25 normal)
    samples = []
    for i in range(1, 51):
        condition = "tumour" if i <= 25 else "normal"
        s = models.Sample(
            dataset_id=dataset.id,
            name=f"HCC_S{i:03d}_{condition}",
            description=f"Patient sample {i} ({condition})",
            sample_type=condition,
            meta={"patient_id": f"PAT{i:03d}", "batch": (i - 1) // 10 + 1},
            created_at=now,
            updated_at=now,
        )
        samples.append(s)
    session.add_all(samples)
    await session.flush()

    # 10 000 gene features (bulk add + single flush)
    chromosomes = [f"chr{c}" for c in list(range(1, 23)) + ["X", "Y"]]
    gene_features: list[models.Feature] = []
    for i in range(1, 10_001):
        gene_features.append(
            models.Feature(
                dataset_id=dataset.id,
                name=f"GENE{i:05d}",
                description=f"Synthetic gene {i}",
                feature_type="gene",
                meta={"ensembl_id": f"ENSG{i:011d}"},
            )
        )
    session.add_all(gene_features)
    await session.flush()

    # GeneFeature rows
    gene_rows: list[models.GeneFeature] = []
    for idx, gf in enumerate(gene_features):
        gene_rows.append(
            models.GeneFeature(
                feature_id=gf.id,
                gene_symbol=f"GENE{idx + 1:05d}",
                gene_name=f"Synthetic gene {idx + 1}",
                chromosome=chromosomes[idx % len(chromosomes)],
                start_position=(idx + 1) * 5_000,
                end_position=(idx + 1) * 5_000 + 2_500,
                strand="+" if idx % 2 == 0 else "-",
            )
        )
    session.add_all(gene_rows)
    await session.flush()

    # Measurements – generate and insert incrementally in batches so that
    # only _BATCH_SIZE dicts are held in memory at a time (500 000 total rows
    # would otherwise consume ~300 MB of RAM before the first INSERT).
    def _measurement_rows():
        for gf in gene_features:
            for s in samples:
                yield {
                    "sample_id": s.id,
                    "feature_id": gf.id,
                    "value": round(_RNG.lognormvariate(3.0, 1.5), 4),
                    "unit": "TPM",
                    "measurement_type": "rna_tpm",
                    "is_deleted": False,
                    "created_at": now,
                }

    total_inserted = await _bulk_insert_measurements(session, _measurement_rows())

    print(
        f"  [Study 1] {len(gene_features)} genes × {len(samples)} samples"
        f" = {total_inserted:,} measurements inserted."
    )
    return study


async def _seed_study2_timeseries_hours(session: Any) -> models.Study:
    """Study 2 – Time-series (hours): human serum cell-stress response, 8 timepoints."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    hour_points = [0, 1, 2, 4, 6, 8, 12, 24]
    n_genes = 500
    n_reps = 5  # biological replicates per timepoint

    placeholder_file = FileResource(filename="stress_timeseries.csv", file_type="text/csv")
    dataset_manifest = DatasetManifest(
        name="Serum Stress Response (hours)",
        modality="time_series",
        time_unit="hours",
        matrix_file="stress_timeseries.csv",
        description="Gene expression kinetics after serum shock (0–24 h)",
    )
    ontology = OntologyTerms(
        ncbi_taxon_id=9606,
        tissue_bto="BTO:0001234",
        disease_mondo="MONDO:0004979",
    )
    accessions = RepositoryAccessions(geo="GSE178200")

    jsonb = _build_study_jsonb(
        study_name="Serum Shock Time-Series (Hours)",
        description="Gene expression kinetics after serum shock in HeLa cells, sampled at 8 timepoints",
        datasets=[dataset_manifest],
        file_resources=[placeholder_file],
        ontology=ontology,
        accessions=accessions,
    )

    study = models.Study(
        name="Serum Shock Time-Series (Hours)",
        description="Gene expression kinetics after serum shock in HeLa cells, sampled at 8 timepoints",
        ontology=jsonb["ontology"],
        publication=jsonb["publication"],
        accessions=jsonb["accessions"],
        created_at=now,
        updated_at=now,
    )
    session.add(study)
    await session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Serum Stress Response (hours)",
        description="Gene expression kinetics after serum shock (0–24 h)",
        modality="time_series",
        time_unit="hours",
        status="ok",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=now,
        updated_at=now,
    )
    session.add(dataset)
    await session.flush()

    # Timepoints
    base_time = datetime(2021, 6, 1, 0, 0, 0)
    timepoints: list[models.Timepoint] = []
    for h in hour_points:
        tp = models.Timepoint(
            dataset_id=dataset.id,
            label=f"T{h}h",
            time_value=base_time + timedelta(hours=h),
            description=f"{h} hours post-serum shock",
        )
        timepoints.append(tp)
    session.add_all(timepoints)
    await session.flush()

    # Samples: n_reps per timepoint
    samples: list[models.Sample] = []
    for tp in timepoints:
        for rep in range(1, n_reps + 1):
            s = models.Sample(
                dataset_id=dataset.id,
                name=f"STRESS_{tp.label}_R{rep}",
                description=f"Replicate {rep} at {tp.label}",
                sample_type="treated",
                timepoint_id=tp.id,
                meta={"replicate": rep},
                created_at=now,
                updated_at=now,
            )
            samples.append(s)
    session.add_all(samples)
    await session.flush()

    # Gene features
    gene_features: list[models.Feature] = []
    for i in range(1, n_genes + 1):
        gene_features.append(
            models.Feature(
                dataset_id=dataset.id,
                name=f"SRGENE{i:04d}",
                description=f"Stress-responsive gene {i}",
                feature_type="gene",
                meta={},
            )
        )
    session.add_all(gene_features)
    await session.flush()

    # Measurements with a simple oscillating pattern so trajectory charts
    # show meaningful waveforms.
    import math

    meas_rows: list[dict] = []
    hour_map = {tp.id: h for tp, h in zip(timepoints, hour_points)}
    for gf_idx, gf in enumerate(gene_features):
        baseline = _RNG.uniform(5.0, 15.0)
        amplitude = _RNG.uniform(1.0, 5.0)
        phase = _RNG.uniform(0, math.pi)
        for s in samples:
            h = hour_map.get(s.timepoint_id, 0)
            trend = baseline + amplitude * math.sin(math.pi * h / 12 + phase)
            noise = _RNG.gauss(0, 0.3)
            meas_rows.append(
                {
                    "sample_id": s.id,
                    "feature_id": gf.id,
                    "timepoint_id": s.timepoint_id,
                    "value": max(0.0, round(trend + noise, 4)),
                    "unit": "TPM",
                    "measurement_type": "rna_tpm",
                    "is_deleted": False,
                    "created_at": now,
                }
            )
    await _bulk_insert_measurements(session, meas_rows)

    print(
        f"  [Study 2] {n_genes} genes × {len(samples)} samples"
        f" ({len(timepoints)} timepoints) = {len(meas_rows):,} measurements."
    )
    return study


async def _seed_study3_timeseries_days(session: Any) -> models.Study:
    """Study 3 – Time-series (days): mouse embryonic brain development, 7 timepoints."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    day_points = [1, 2, 3, 5, 7, 10, 14]
    n_genes = 800
    n_reps = 4  # biological replicates per timepoint

    placeholder_file = FileResource(filename="mouse_dev_timeseries.csv", file_type="text/csv")
    dataset_manifest = DatasetManifest(
        name="Mouse Brain Development (days)",
        modality="time_series",
        time_unit="days",
        matrix_file="mouse_dev_timeseries.csv",
        description="Transcriptome of embryonic mouse forebrain at E10–E17 (post-coitum days)",
    )
    ontology = OntologyTerms(
        ncbi_taxon_id=10090,  # Mus musculus
        tissue_bto="BTO:0000131",
        disease_mondo=None,
    )

    jsonb = _build_study_jsonb(
        study_name="Mouse Embryonic Brain Development",
        description="Longitudinal RNA-seq of embryonic mouse forebrain across 7 post-coitum days",
        datasets=[dataset_manifest],
        file_resources=[placeholder_file],
        ontology=ontology,
    )

    study = models.Study(
        name="Mouse Embryonic Brain Development",
        description="Longitudinal RNA-seq of embryonic mouse forebrain across 7 post-coitum days",
        ontology=jsonb["ontology"],
        publication=jsonb["publication"],
        accessions=jsonb["accessions"],
        created_at=now,
        updated_at=now,
    )
    session.add(study)
    await session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Mouse Brain Development (days)",
        description="Transcriptome of embryonic mouse forebrain at E10–E17 (post-coitum days)",
        modality="time_series",
        time_unit="days",
        status="ok",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=now,
        updated_at=now,
    )
    session.add(dataset)
    await session.flush()

    # Timepoints
    base_date = datetime(2020, 3, 1)
    timepoints: list[models.Timepoint] = []
    for d in day_points:
        tp = models.Timepoint(
            dataset_id=dataset.id,
            label=f"E{d + 9}",  # E10 .. E23
            time_value=base_date + timedelta(days=d),
            description=f"Embryonic day {d + 9} (post-coitum day {d})",
        )
        timepoints.append(tp)
    session.add_all(timepoints)
    await session.flush()

    # Samples
    samples: list[models.Sample] = []
    for tp in timepoints:
        for rep in range(1, n_reps + 1):
            s = models.Sample(
                dataset_id=dataset.id,
                name=f"MOUSE_{tp.label}_R{rep}",
                description=f"Embryonic forebrain replicate {rep} at {tp.label}",
                sample_type="embryo",
                timepoint_id=tp.id,
                meta={"replicate": rep, "strain": "C57BL/6"},
                created_at=now,
                updated_at=now,
            )
            samples.append(s)
    session.add_all(samples)
    await session.flush()

    # Gene features
    gene_features: list[models.Feature] = []
    chromosomes = [f"chr{c}" for c in range(1, 20)] + ["chrX", "chrY"]
    for i in range(1, n_genes + 1):
        gene_features.append(
            models.Feature(
                dataset_id=dataset.id,
                name=f"Mm{i:05d}",
                description=f"Mouse gene {i}",
                feature_type="gene",
                meta={"mgi_id": f"MGI:{1_000_000 + i}"},
            )
        )
    session.add_all(gene_features)
    await session.flush()

    # GeneFeature rows
    gene_rows: list[models.GeneFeature] = []
    for idx, gf in enumerate(gene_features):
        gene_rows.append(
            models.GeneFeature(
                feature_id=gf.id,
                gene_symbol=f"Mm{idx + 1:05d}",
                gene_name=f"Mouse gene {idx + 1}",
                chromosome=chromosomes[idx % len(chromosomes)],
                start_position=(idx + 1) * 10_000,
                end_position=(idx + 1) * 10_000 + 3_000,
                strand="+" if idx % 2 == 0 else "-",
            )
        )
    session.add_all(gene_rows)
    await session.flush()

    # Measurements – linear developmental trajectory with noise
    day_map = {tp.id: d for tp, d in zip(timepoints, day_points)}
    meas_rows: list[dict] = []
    for gf in gene_features:
        slope = _RNG.uniform(-0.5, 1.5)
        baseline = _RNG.uniform(2.0, 8.0)
        for s in samples:
            d = day_map.get(s.timepoint_id, 1)
            value = baseline + slope * d + _RNG.gauss(0, 0.4)
            meas_rows.append(
                {
                    "sample_id": s.id,
                    "feature_id": gf.id,
                    "timepoint_id": s.timepoint_id,
                    "value": max(0.0, round(value, 4)),
                    "unit": "TPM",
                    "measurement_type": "rna_tpm",
                    "is_deleted": False,
                    "created_at": now,
                }
            )
    await _bulk_insert_measurements(session, meas_rows)

    print(
        f"  [Study 3] {n_genes} genes × {len(samples)} samples"
        f" ({len(timepoints)} timepoints) = {len(meas_rows):,} measurements."
    )
    return study


async def _seed_study4_ptm_phosphoproteomics(session: Any) -> models.Study:
    """Study 4 – Phosphoproteomics / PTM: human blood kinome, PRIDE accessions."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    n_proteins = 30
    peptides_per_protein = 4
    ptm_sites_per_peptide = 2
    n_samples = 12  # 4 conditions × 3 replicates

    # Unimod PTM ontology identifiers
    unimod_ids = ["UNIMOD:21", "UNIMOD:4", "UNIMOD:35", "UNIMOD:1"]

    placeholder_file = FileResource(filename="phospho_matrix.csv", file_type="text/csv")
    dataset_manifest = DatasetManifest(
        name="Kinome Phosphoproteomics",
        modality="ptm",
        matrix_file="phospho_matrix.csv",
        description="Global phosphoproteomics of human PBMCs under cytokine stimulation",
    )
    ontology = OntologyTerms(
        ncbi_taxon_id=9606,
        tissue_bto="BTO:0000209",
        disease_mondo="MONDO:0005105",
        mod_unimod=unimod_ids,
    )
    publication = PublicationMeta(
        title="Phosphoproteomics reveals cytokine-driven kinase network rewiring in human immune cells",
        pmid="36123456",
        doi="10.1074/mcp.RA123.000001",
        journal="Molecular & Cellular Proteomics",
        year=2022,
    )
    accessions = RepositoryAccessions(pride="PXD012345", proteome_exchange="PXD012345")

    jsonb = _build_study_jsonb(
        study_name="Human Kinome Phosphoproteomics (PRIDE)",
        description="Global phosphoproteomics of human PBMCs under cytokine stimulation",
        datasets=[dataset_manifest],
        file_resources=[placeholder_file],
        ontology=ontology,
        publication=publication,
        accessions=accessions,
    )

    study = models.Study(
        name="Human Kinome Phosphoproteomics (PRIDE)",
        description="Global phosphoproteomics of human PBMCs under cytokine stimulation",
        ontology=jsonb["ontology"],
        publication=jsonb["publication"],
        accessions=jsonb["accessions"],
        created_at=now,
        updated_at=now,
    )
    session.add(study)
    await session.flush()

    dataset = models.Dataset(
        study_id=study.id,
        name="Kinome Phosphoproteomics",
        description="Global phosphoproteomics of human PBMCs under cytokine stimulation",
        modality="ptm",
        status="ok",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=now,
        updated_at=now,
    )
    session.add(dataset)
    await session.flush()

    # Samples: 4 conditions × 3 replicates
    conditions = ["unstimulated", "IL6", "TNFa", "IL6_TNFa"]
    samples: list[models.Sample] = []
    for cond in conditions:
        for rep in range(1, 4):
            s = models.Sample(
                dataset_id=dataset.id,
                name=f"PBMC_{cond}_R{rep}",
                description=f"PBMC {cond} replicate {rep}",
                sample_type=cond,
                meta={"condition": cond, "replicate": rep},
                created_at=now,
                updated_at=now,
            )
            samples.append(s)
    session.add_all(samples)
    await session.flush()

    # Proteins → Peptides → PTM sites
    kinase_names = [
        "EGFR", "MAPK1", "AKT1", "MTOR", "CDK2", "JAK2", "STAT3", "PIK3CA",
        "BRAF", "RAF1", "MEK1", "ERK2", "P38A", "JNK1", "IKBKa", "RELA",
        "SRC", "LCK", "ZAP70", "BTK", "SYK", "IRAK4", "TRAF6", "MYD88",
        "RIPK2", "NFKB1", "IKBKG", "MAP3K7", "TAOK1", "DYRK1A",
    ][:n_proteins]

    ptm_site_features: list[models.Feature] = []
    ptm_site_models: list[models.PtmSite] = []
    modifications = ["phosphorylation", "ubiquitination", "acetylation"]

    for kinase in kinase_names:
        # Protein feature
        prot_feat = models.Feature(
            dataset_id=dataset.id,
            name=kinase,
            description=f"Kinase {kinase}",
            feature_type="protein",
            meta={"uniprot": f"Q{_RNG.randint(10000, 99999)}"},
        )
        session.add(prot_feat)
        await session.flush()
        prot_row = models.Protein(
            feature_id=prot_feat.id,
            accession=f"{kinase}_HUMAN",
            description=f"Human {kinase} kinase",
        )
        session.add(prot_row)
        await session.flush()

        for pep_idx in range(1, peptides_per_protein + 1):
            seq = _random_protein_sequence(12)
            pep_feat = models.Feature(
                dataset_id=dataset.id,
                name=f"{kinase}_pep{pep_idx}",
                description=f"Peptide {pep_idx} of {kinase}",
                feature_type="peptide",
                meta={"protein": kinase},
            )
            session.add(pep_feat)
            await session.flush()
            pep_row = models.Peptide(
                feature_id=pep_feat.id,
                protein_feature_id=prot_feat.id,
                sequence=seq,
                start_position=pep_idx * 20,
                end_position=pep_idx * 20 + len(seq),
            )
            session.add(pep_row)
            await session.flush()

            for site_pos in range(1, ptm_sites_per_peptide + 1):
                ptm_feat = models.Feature(
                    dataset_id=dataset.id,
                    name=f"{kinase}_pep{pep_idx}_S{site_pos}",
                    description=f"PTM site {site_pos} on {kinase} peptide {pep_idx}",
                    feature_type="ptm_site",
                    meta={"unimod": _RNG.choice(unimod_ids)},
                )
                session.add(ptm_feat)
                await session.flush()
                ptm_site = models.PtmSite(
                    feature_id=ptm_feat.id,
                    peptide_feature_id=pep_feat.id,
                    site_position=site_pos,
                    modification=_RNG.choice(modifications),
                )
                session.add(ptm_site)
                ptm_site_features.append(ptm_feat)
                ptm_site_models.append(ptm_site)
    await session.flush()

    # Measurements + PTM-specific table
    meas_rows: list[dict] = []
    ptm_meas_rows: list[dict] = []
    for ptm_feat in ptm_site_features:
        for s in samples:
            intensity = round(_RNG.lognormvariate(7.0, 1.0), 4)
            log2ratio = round(_RNG.gauss(0.0, 0.8), 4)
            meas_rows.append(
                {
                    "sample_id": s.id,
                    "feature_id": ptm_feat.id,
                    "value": intensity,
                    "unit": "intensity",
                    "measurement_type": "ptm",
                    "is_deleted": False,
                    "created_at": now,
                }
            )
            ptm_meas_rows.append(
                {
                    "sample_id": s.id,
                    "ptm_feature_id": ptm_feat.id,
                    "intensity": intensity,
                    "log2ratio": log2ratio,
                }
            )
    await _bulk_insert_measurements(session, meas_rows)
    for start in range(0, len(ptm_meas_rows), _BATCH_SIZE):
        await session.execute(
            insert(models.PtmMeasurement), ptm_meas_rows[start : start + _BATCH_SIZE]
        )

    print(
        f"  [Study 4] {len(ptm_site_features)} PTM sites × {len(samples)} samples"
        f" = {len(meas_rows):,} measurements."
    )
    return study


async def _seed_study5_multiomics_celegans(session: Any) -> models.Study:
    """Study 5 – Multi-omics *C. elegans*: RNA-seq + PTM aging study."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    n_genes = 1_000
    n_proteins = 50
    n_samples_rna = 10
    n_samples_ptm = 8

    rnaseq_file = FileResource(filename="celegans_rnaseq.csv", file_type="text/csv")
    ptm_file = FileResource(filename="celegans_ptm.csv", file_type="text/csv")
    rnaseq_manifest = DatasetManifest(
        name="C. elegans Aging RNA-seq",
        modality="rna_seq",
        matrix_file="celegans_rnaseq.csv",
        description="Transcriptomic changes during C. elegans aging (day 1–10)",
    )
    ptm_manifest = DatasetManifest(
        name="C. elegans Aging Phosphoproteomics",
        modality="ptm",
        matrix_file="celegans_ptm.csv",
        description="Phosphoproteome of C. elegans at larval and adult stages",
    )
    ontology = OntologyTerms(
        ncbi_taxon_id=6239,  # Caenorhabditis elegans
        tissue_bto="BTO:0000947",
        mod_unimod=["UNIMOD:21", "UNIMOD:1"],
    )
    publication = PublicationMeta(
        title="Integrated transcriptomic and phosphoproteomic atlas of C. elegans aging",
        pmid="37891234",
        doi="10.1126/science.abc9876",
        journal="Science",
        year=2023,
    )
    # rna_seq requires GEO/SRA; ptm requires PRIDE/PXD
    accessions = RepositoryAccessions(
        geo="GSE159999",
        pride="PXD045678",
    )

    jsonb = _build_study_jsonb(
        study_name="C. elegans Multi-Omics Aging Atlas",
        description="Integrated transcriptomic and phosphoproteomic atlas of C. elegans aging",
        datasets=[rnaseq_manifest, ptm_manifest],
        file_resources=[rnaseq_file, ptm_file],
        ontology=ontology,
        publication=publication,
        accessions=accessions,
    )

    study = models.Study(
        name="C. elegans Multi-Omics Aging Atlas",
        description="Integrated transcriptomic and phosphoproteomic atlas of C. elegans aging",
        ontology=jsonb["ontology"],
        publication=jsonb["publication"],
        accessions=jsonb["accessions"],
        created_at=now,
        updated_at=now,
    )
    session.add(study)
    await session.flush()

    # ---- RNA-seq dataset ----
    rna_dataset = models.Dataset(
        study_id=study.id,
        name="C. elegans Aging RNA-seq",
        description="Transcriptomic changes during C. elegans aging (day 1–10)",
        modality="rna_seq",
        status="ok",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=now,
        updated_at=now,
    )
    session.add(rna_dataset)
    await session.flush()

    rna_samples: list[models.Sample] = []
    age_days = [1, 2, 3, 5, 7, 8, 9, 10, 12, 14]
    for idx, day in enumerate(age_days[:n_samples_rna]):
        s = models.Sample(
            dataset_id=rna_dataset.id,
            name=f"CE_RNA_D{day:02d}",
            description=f"C. elegans day {day} worms",
            sample_type="worm",
            meta={"age_days": day, "strain": "N2"},
            created_at=now,
            updated_at=now,
        )
        rna_samples.append(s)
    session.add_all(rna_samples)
    await session.flush()

    gene_features: list[models.Feature] = []
    for i in range(1, n_genes + 1):
        gene_features.append(
            models.Feature(
                dataset_id=rna_dataset.id,
                name=f"CE_{i:05d}",
                description=f"C. elegans gene {i}",
                feature_type="gene",
                meta={"wormbase_id": f"WBGene{i:08d}"},
            )
        )
    session.add_all(gene_features)
    await session.flush()

    meas_rows: list[dict] = []
    for gf in gene_features:
        for s in rna_samples:
            meas_rows.append(
                {
                    "sample_id": s.id,
                    "feature_id": gf.id,
                    "value": round(_RNG.lognormvariate(2.5, 1.2), 4),
                    "unit": "TPM",
                    "measurement_type": "rna_tpm",
                    "is_deleted": False,
                    "created_at": now,
                }
            )
    await _bulk_insert_measurements(session, meas_rows)
    rna_meas_count = len(meas_rows)

    # ---- PTM dataset ----
    ptm_dataset = models.Dataset(
        study_id=study.id,
        name="C. elegans Aging Phosphoproteomics",
        description="Phosphoproteome of C. elegans at larval and adult stages",
        modality="ptm",
        status="ok",
        version=1,
        version_tag="v1",
        is_archived=False,
        created_at=now,
        updated_at=now,
    )
    session.add(ptm_dataset)
    await session.flush()

    ptm_samples: list[models.Sample] = []
    stages = ["L1", "L2", "L3", "L4", "YA", "A1D1", "A1D5", "A1D10"]
    for stage in stages[:n_samples_ptm]:
        s = models.Sample(
            dataset_id=ptm_dataset.id,
            name=f"CE_PTM_{stage}",
            description=f"C. elegans {stage} stage",
            sample_type="worm",
            meta={"stage": stage, "strain": "N2"},
            created_at=now,
            updated_at=now,
        )
        ptm_samples.append(s)
    session.add_all(ptm_samples)
    await session.flush()

    ptm_site_features: list[models.Feature] = []
    ce_proteins = [f"CEP{i:03d}" for i in range(1, n_proteins + 1)]
    for prot_name in ce_proteins:
        prot_feat = models.Feature(
            dataset_id=ptm_dataset.id,
            name=prot_name,
            description=f"C. elegans protein {prot_name}",
            feature_type="protein",
            meta={},
        )
        session.add(prot_feat)
        await session.flush()
        prot_row = models.Protein(
            feature_id=prot_feat.id,
            accession=f"{prot_name}_CAEEL",
            description=f"C. elegans {prot_name}",
        )
        session.add(prot_row)
        await session.flush()

        seq = _random_protein_sequence(14)
        pep_feat = models.Feature(
            dataset_id=ptm_dataset.id,
            name=f"{prot_name}_pep1",
            description=f"Peptide of {prot_name}",
            feature_type="peptide",
            meta={"protein": prot_name},
        )
        session.add(pep_feat)
        await session.flush()
        pep_row = models.Peptide(
            feature_id=pep_feat.id,
            protein_feature_id=prot_feat.id,
            sequence=seq,
            start_position=1,
            end_position=len(seq),
        )
        session.add(pep_row)
        await session.flush()

        ptm_feat = models.Feature(
            dataset_id=ptm_dataset.id,
            name=f"{prot_name}_pep1_S1",
            description=f"PTM site on {prot_name}",
            feature_type="ptm_site",
            meta={"unimod": "UNIMOD:21"},
        )
        session.add(ptm_feat)
        await session.flush()
        ptm_site = models.PtmSite(
            feature_id=ptm_feat.id,
            peptide_feature_id=pep_feat.id,
            site_position=1,
            modification="phosphorylation",
        )
        session.add(ptm_site)
        ptm_site_features.append(ptm_feat)
    await session.flush()

    ptm_meas_rows: list[dict] = []
    ptm_spec_rows: list[dict] = []
    for ptm_feat in ptm_site_features:
        for s in ptm_samples:
            intensity = round(_RNG.lognormvariate(6.5, 0.9), 4)
            log2ratio = round(_RNG.gauss(0.0, 0.6), 4)
            ptm_meas_rows.append(
                {
                    "sample_id": s.id,
                    "feature_id": ptm_feat.id,
                    "value": intensity,
                    "unit": "intensity",
                    "measurement_type": "ptm",
                    "is_deleted": False,
                    "created_at": now,
                }
            )
            ptm_spec_rows.append(
                {
                    "sample_id": s.id,
                    "ptm_feature_id": ptm_feat.id,
                    "intensity": intensity,
                    "log2ratio": log2ratio,
                }
            )
    await _bulk_insert_measurements(session, ptm_meas_rows)
    for start in range(0, len(ptm_spec_rows), _BATCH_SIZE):
        await session.execute(
            insert(models.PtmMeasurement), ptm_spec_rows[start : start + _BATCH_SIZE]
        )

    print(
        f"  [Study 5] RNA-seq: {n_genes} genes × {n_samples_rna} samples"
        f" = {rna_meas_count:,} meas; "
        f"PTM: {len(ptm_site_features)} sites × {n_samples_ptm} samples"
        f" = {len(ptm_meas_rows):,} meas."
    )
    return study


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

async def seed_data() -> None:
    """Insert all five dummy studies into the database."""
    maker = get_sessionmaker()
    async with maker() as session:
        print("Seeding Study 1 – Massive RNA-seq Liver Atlas …")
        await _seed_study1_rnaseq_massive(session)

        print("Seeding Study 2 – Serum Shock Time-Series (Hours) …")
        await _seed_study2_timeseries_hours(session)

        print("Seeding Study 3 – Mouse Embryonic Brain Development …")
        await _seed_study3_timeseries_days(session)

        print("Seeding Study 4 – Human Kinome Phosphoproteomics (PRIDE) …")
        await _seed_study4_ptm_phosphoproteomics(session)

        print("Seeding Study 5 – C. elegans Multi-Omics Aging Atlas …")
        await _seed_study5_multiomics_celegans(session)

        await session.commit()
        print("All studies committed successfully.")


async def main() -> None:
    await reset_schema()
    await seed_data()
    print("Database seeded successfully.")


if __name__ == "__main__":
    asyncio.run(main())
