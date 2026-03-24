"""
Alignment job utilities.

This module defines simple sequence alignment algorithms (global,
local and longest common subsequence) and the orchestration logic to
run these algorithms as background jobs. Results are persisted to
files and registered in the database.
"""
from __future__ import annotations

import aiofiles
from datetime import datetime
from pathlib import Path
from typing import Tuple

from fastapi import BackgroundTasks
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import models
from config import get_settings


def needleman_wunsch(seq1: str, seq2: str, match: int = 1, mismatch: int = -1, gap: int = -1) -> Tuple[str, str, int]:
    """Simple global alignment (Needleman–Wunsch). Returns aligned sequences and score."""
    m, n = len(seq1), len(seq2)
    score = [[0] * (n + 1) for _ in range(m + 1)]
    # Initialise
    for i in range(1, m + 1):
        score[i][0] = i * gap
    for j in range(1, n + 1):
        score[0][j] = j * gap
    # Fill
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            match_score = score[i - 1][j - 1] + (match if seq1[i - 1] == seq2[j - 1] else mismatch)
            delete = score[i - 1][j] + gap
            insert = score[i][j - 1] + gap
            score[i][j] = max(match_score, delete, insert)
    # Traceback
    align1, align2 = [], []
    i, j = m, n
    while i > 0 or j > 0:
        current = score[i][j]
        if i > 0 and j > 0:
            diag = score[i - 1][j - 1]
            if current == diag + (match if seq1[i - 1] == seq2[j - 1] else mismatch):
                align1.append(seq1[i - 1])
                align2.append(seq2[j - 1])
                i -= 1
                j -= 1
                continue
        if i > 0 and current == score[i - 1][j] + gap:
            align1.append(seq1[i - 1])
            align2.append('-')
            i -= 1
        else:
            align1.append('-')
            align2.append(seq2[j - 1])
            j -= 1
    align1.reverse()
    align2.reverse()
    return ''.join(align1), ''.join(align2), score[m][n]


def smith_waterman(seq1: str, seq2: str, match: int = 1, mismatch: int = -1, gap: int = -1) -> Tuple[str, str, int]:
    """Simple local alignment (Smith–Waterman)."""
    m, n = len(seq1), len(seq2)
    score = [[0] * (n + 1) for _ in range(m + 1)]
    max_score = 0
    max_pos = (0, 0)
    # Fill
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            match_score = score[i - 1][j - 1] + (match if seq1[i - 1] == seq2[j - 1] else mismatch)
            delete = score[i - 1][j] + gap
            insert = score[i][j - 1] + gap
            score[i][j] = max(0, match_score, delete, insert)
            if score[i][j] > max_score:
                max_score = score[i][j]
                max_pos = (i, j)
    # Traceback
    i, j = max_pos
    align1, align2 = [], []
    while i > 0 and j > 0 and score[i][j] > 0:
        if score[i][j] == score[i - 1][j - 1] + (match if seq1[i - 1] == seq2[j - 1] else mismatch):
            align1.append(seq1[i - 1])
            align2.append(seq2[j - 1])
            i -= 1
            j -= 1
        elif score[i][j] == score[i - 1][j] + gap:
            align1.append(seq1[i - 1])
            align2.append('-')
            i -= 1
        else:
            align1.append('-')
            align2.append(seq2[j - 1])
            j -= 1
    align1.reverse()
    align2.reverse()
    return ''.join(align1), ''.join(align2), max_score


def longest_common_subsequence(seq1: str, seq2: str) -> Tuple[str, int]:
    """Longest common subsequence (LCS)."""
    m, n = len(seq1), len(seq2)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            if seq1[i] == seq2[j]:
                dp[i][j] = 1 + dp[i + 1][j + 1]
            else:
                dp[i][j] = max(dp[i + 1][j], dp[i][j + 1])
    # reconstruct LCS
    i = j = 0
    lcs_chars: list[str] = []
    while i < m and j < n:
        if seq1[i] == seq2[j]:
            lcs_chars.append(seq1[i])
            i += 1
            j += 1
        elif dp[i + 1][j] >= dp[i][j + 1]:
            i += 1
        else:
            j += 1
    return ''.join(lcs_chars), dp[0][0]


async def run_alignment_job(
        job_id: int,
        seq_a: str,
        seq_b: str,
        params: dict[str, str] | None = None,
) -> None:
    """Execute an alignment job and update the database accordingly.

    Opens its own database session so that it can safely run as a
    FastAPI background task after the request session has closed.
    """
    from database import get_sessionmaker  # local import to avoid circular at module level

    maker = get_sessionmaker()
    async with maker() as session:
        res = await session.execute(select(models.Job).where(models.Job.id == job_id))
        job = res.scalar_one_or_none()
        if job is None:
            # The job row was deleted between enqueue and execution — nothing to do.
            return

        job.status = "running"
        job.started_at = datetime.utcnow()
        await session.commit()
        await session.refresh(job)

        def log(message: str, level: str = "info") -> None:
            job_log = models.JobLog(
                job_id=job.id,
                log_timestamp=datetime.utcnow(),
                level=level,
                message=message,
            )
            session.add(job_log)

        try:
            log(f"Starting {job.job_type} job {job.id}")
            if job.job_type == "global_alignment":
                align_a, align_b, score = needleman_wunsch(seq_a, seq_b)
                result_text = (
                    f"Global alignment score: {score}\n"
                    f"SeqA: {align_a}\n"
                    f"SeqB: {align_b}\n"
                )
            elif job.job_type == "local_alignment":
                align_a, align_b, score = smith_waterman(seq_a, seq_b)
                result_text = (
                    f"Local alignment score: {score}\n"
                    f"SeqA: {align_a}\n"
                    f"SeqB: {align_b}\n"
                )
            elif job.job_type == "lcs":
                lcs, length = longest_common_subsequence(seq_a, seq_b)
                result_text = (
                    f"Longest common subsequence length: {length}\n"
                    f"LCS: {lcs}\n"
                )
            else:
                raise ValueError(f"Unknown job type {job.job_type}")

            log("Alignment completed. Writing results.")
            settings = get_settings()
            storage_root = Path(settings.storage_dir) / "jobs"
            storage_root.mkdir(parents=True, exist_ok=True)
            filename = f"job_{job.id}_result.txt"
            file_path = storage_root / filename
            async with aiofiles.open(file_path, "w", encoding="utf-8") as fh:
                await fh.write(result_text)

            file_record = models.File(
                dataset_id=job.dataset_id,
                path=str(file_path),
                file_type="text/plain",
                size_bytes=len(result_text.encode("utf-8")),
                created_at=datetime.utcnow(),
                description=f"Result for job {job.id}",
            )
            session.add(file_record)
            await session.flush()

            job.result_file_id = file_record.id
            job.status = "completed"
            job.completed_at = datetime.utcnow()
            log("Job completed successfully.")
        except Exception as exc:
            job.status = "failed"
            job.completed_at = datetime.utcnow()
            job.error_message = str(exc)
            log(f"Job failed: {exc}", level="error")
        finally:
            await session.commit()


async def enqueue_alignment_job(
        session: AsyncSession,
        background_tasks: BackgroundTasks,
        dataset_id: int | None,
        job_type: str,
        seq_a: str,
        seq_b: str,
        params: dict[str, str] | None = None,
) -> models.Job:
    """Create a Job entry and schedule execution in the background."""
    job = models.Job(
        dataset_id=dataset_id,
        job_type=job_type,
        status="queued",
        created_at=datetime.utcnow(),
    )
    session.add(job)
    await session.flush()
    await session.commit()
    background_tasks.add_task(run_alignment_job, job.id, seq_a, seq_b, params)
    return job
