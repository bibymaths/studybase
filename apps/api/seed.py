"""
Data seeding script for the bioinformatics platform.

Running this script will initialise the database schema and insert a
small set of dummy data covering PTM proteomics, RNA‑seq and
alignment jobs. The generated data allows the front‑end to display
meaningful entries and enables API development without requiring
real experimental data.

Usage:

    python seed.py
"""
from __future__ import annotations

import asyncio
import os
import random
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import text

import models
from config import get_settings
from database import get_engine, get_sessionmaker
from jobs import needleman_wunsch, smith_waterman, longest_common_subsequence

from pathlib import Path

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

def random_protein_sequence(length: int = 10) -> str:
    return ''.join(random.choices("ACDEFGHIKLMNPQRSTVWY", k=length))


def random_dna_sequence(length: int = 30) -> str:
    return ''.join(random.choices("ACGT", k=length))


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

async def seed_data() -> None:
    """Insert dummy data into the database."""
    maker = get_sessionmaker()
    async with maker() as session:
        # Studies
        ptm_study = models.Study(name="PTM Study", description="Proteomics/PTM demo study",
                                 created_at=datetime.utcnow(), updated_at=datetime.utcnow())
        rnaseq_study = models.Study(name="RNASeq Study", description="RNA sequencing demo study",
                                    created_at=datetime.utcnow(), updated_at=datetime.utcnow())
        session.add_all([ptm_study, rnaseq_study])
        await session.flush()
        # Datasets
        ptm_dataset = models.Dataset(
            study_id=ptm_study.id,
            name="PTM Dataset 1",
            description="Synthetic PTM dataset",
            modality="ptm",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        rnaseq_dataset = models.Dataset(
            study_id=rnaseq_study.id,
            name="RNASeq Dataset 1",
            description="Synthetic RNASeq dataset",
            modality="rna_seq",
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        session.add_all([ptm_dataset, rnaseq_dataset])
        await session.flush()
        # Timepoints for PTM dataset
        ptm_timepoints = []
        for i in range(5):
            tp = models.Timepoint(
                dataset_id=ptm_dataset.id,
                label=f"T{i}",
                time_value=datetime.utcnow() + timedelta(hours=i),
                description=f"Time point {i}",
            )
            ptm_timepoints.append(tp)
        session.add_all(ptm_timepoints)
        await session.flush()
        # Proteins and features
        protein_names = ["P53", "EGFR", "AKT1"]
        protein_features = []
        for name in protein_names:
            feature = models.Feature(
                dataset_id=ptm_dataset.id,
                name=name,
                description=f"Protein {name}",
                feature_type="protein",
                meta={},
            )
            session.add(feature)
            await session.flush()
            protein_features.append(feature)
            # Add protein table entry
            protein = models.Protein(feature_id=feature.id, accession=f"{name}_ACC", description=f"{name} description")
            session.add(protein)
        await session.flush()
        # Create peptides and PTM sites (features)
        ptm_sites = []
        for pf in protein_features:
            # one peptide per protein
            seq = random_protein_sequence(12)
            peptide_feature = models.Feature(
                dataset_id=ptm_dataset.id,
                name=f"{pf.name}_pep",
                description=f"Peptide of {pf.name}",
                feature_type="peptide",
                meta={"protein": pf.name},
            )
            session.add(peptide_feature)
            await session.flush()
            # instantiate peptide row
            peptide = models.Peptide(
                feature_id=peptide_feature.id,
                protein_feature_id=pf.id,
                sequence=seq,
                start_position=1,
                end_position=len(seq),
            )
            session.add(peptide)
            await session.flush()
            # Create a couple of PTM sites per peptide
            for pos in range(1, 3):
                ptm_feature = models.Feature(
                    dataset_id=ptm_dataset.id,
                    name=f"{peptide_feature.name}_PTM{pos}",
                    description=f"PTM site {pos} on {peptide_feature.name}",
                    feature_type="ptm_site",
                    meta={},
                )
                session.add(ptm_feature)
                await session.flush()
                ptm_site = models.PtmSite(
                    feature_id=ptm_feature.id,
                    peptide_feature_id=peptide_feature.id,
                    site_position=pos,
                    modification=random.choice(["phosphorylation", "acetylation"]),
                )
                session.add(ptm_site)
                ptm_sites.append(ptm_site)
        await session.flush()
        # Create PTM samples (two conditions x five timepoints)
        conditions = ["A", "B"]
        ptm_samples = []
        for cond in conditions:
            for tp in ptm_timepoints:
                sample = models.Sample(
                    dataset_id=ptm_dataset.id,
                    name=f"PTM_{cond}_{tp.label}",
                    description=f"PTM sample condition {cond} at {tp.label}",
                    sample_type=cond,
                    timepoint_id=tp.id,
                    meta={},
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow(),
                )
                session.add(sample)
                ptm_samples.append(sample)
        await session.flush()
        # Generate PTM measurements
        for sample in ptm_samples:
            for ptm_site in ptm_sites:
                value = random.uniform(1000, 2000)
                measurement = models.Measurement(
                    sample_id=sample.id,
                    feature_id=ptm_site.feature_id,
                    timepoint_id=sample.timepoint_id,
                    value=value,
                    unit="intensity",
                    measurement_type="ptm",
                    created_at=datetime.utcnow(),
                )
                session.add(measurement)
                # Also record into ptm_measurements table
                ptm_measurement = models.PtmMeasurement(
                    sample_id=sample.id,
                    ptm_feature_id=ptm_site.feature_id,
                    intensity=value,
                    log2ratio=random.uniform(-1, 1),
                )
                session.add(ptm_measurement)
        # RNASeq samples
        rnaseq_samples = []
        for name in ["RNA_Sample_A", "RNA_Sample_B", "RNA_Sample_C"]:
            sample = models.Sample(
                dataset_id=rnaseq_dataset.id,
                name=name,
                description=f"RNASeq sample {name}",
                sample_type="rnaseq",
                meta={},
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            session.add(sample)
            rnaseq_samples.append(sample)
        await session.flush()
        # RNASeq genes
        gene_features = []
        for i in range(1, 11):
            feature = models.Feature(
                dataset_id=rnaseq_dataset.id,
                name=f"Gene{i}",
                description=f"Synthetic gene {i}",
                feature_type="gene",
                meta={},
            )
            session.add(feature)
            await session.flush()
            gene_features.append(feature)
            # gene table entry
            gene = models.GeneFeature(
                feature_id=feature.id,
                gene_symbol=f"GENE{i}",
                gene_name=f"Gene {i}",
                chromosome="chr1",
                start_position=i * 1000,
                end_position=i * 1000 + 500,
                strand="+",
            )
            session.add(gene)
        await session.flush()
        # Expression measurements for each sample x gene
        for sample in rnaseq_samples:
            for gene_feature in gene_features:
                count_val = random.randint(100, 10000)
                tpm_val = count_val / 1000.0
                expr = models.ExpressionMeasurement(
                    sample_id=sample.id,
                    gene_feature_id=gene_feature.id,
                    count_value=count_val,
                    tpm_value=tpm_val,
                )
                session.add(expr)
                # Also put into generic measurements table
                measurement = models.Measurement(
                    sample_id=sample.id,
                    feature_id=gene_feature.id,
                    value=tpm_val,
                    unit="TPM",
                    measurement_type="rna_tpm",
                    created_at=datetime.utcnow(),
                )
                session.add(measurement)
        # Alignment jobs
        # We'll create two alignment jobs and immediately complete them by running algorithms
        # Sequence inputs
        seq_pairs = [
            (random_dna_sequence(20), random_dna_sequence(22), "global_alignment"),
            (random_dna_sequence(18), random_dna_sequence(15), "local_alignment"),
            (random_dna_sequence(25), random_dna_sequence(23), "lcs"),
        ]
        settings = get_settings()
        storage_root = Path(settings.storage_dir) / "jobs"
        storage_root.mkdir(parents=True, exist_ok=True)
        for seq_a, seq_b, job_type in seq_pairs:
            job = models.Job(
                dataset_id=rnaseq_dataset.id,
                job_type=job_type,
                status="completed",
                created_at=datetime.utcnow(),
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
            )
            session.add(job)
            await session.flush()
            # Run alignment synchronously
            if job_type == "global_alignment":
                align_a, align_b, score = needleman_wunsch(seq_a, seq_b)
                result_text = (
                    f"Global alignment score: {score}\nSeqA: {align_a}\nSeqB: {align_b}\n"
                )
            elif job_type == "local_alignment":
                align_a, align_b, score = smith_waterman(seq_a, seq_b)
                result_text = (
                    f"Local alignment score: {score}\nSeqA: {align_a}\nSeqB: {align_b}\n"
                )
            else:
                lcs, length = longest_common_subsequence(seq_a, seq_b)
                result_text = (
                    f"Longest common subsequence length: {length}\nLCS: {lcs}\n"
                )
            filename = f"job_{job.id}_result.txt"
            file_path = storage_root / filename
            file_path.write_text(result_text)
            file_record = models.File(
                dataset_id=rnaseq_dataset.id,
                path=str(file_path),
                file_type="text/plain",
                size_bytes=len(result_text.encode("utf-8")),
                created_at=datetime.utcnow(),
                description=f"Result for job {job.id}",
            )
            session.add(file_record)
            await session.flush()
            job.result_file_id = file_record.id
            log_entry = models.JobLog(
                job_id=job.id,
                log_timestamp=datetime.utcnow(),
                level="info",
                message="Job completed during seeding",
            )
            session.add(log_entry)
        # Commit all changes
        await session.commit()


async def main() -> None:
    await reset_schema()
    await seed_data()
    print("Database seeded successfully.")


if __name__ == "__main__":
    asyncio.run(main())
