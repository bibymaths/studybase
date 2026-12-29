"""
Backend extension templates for the bioinformatics platform.

Copy, rename, and adapt these templates to add new modalities, entities,
or endpoints without breaking existing structure.

=============================================================================
TEMPLATE 1: New API route (add to main.py or a separate router module)
=============================================================================

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, and_, asc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from typing import Any, Dict, Optional

import models
import schemas
from database import get_session
from main import get_paginated_query

router = APIRouter(prefix="/my_entity", tags=["my_entity"])


@router.get("", response_model=Dict[str, Any])
async def list_my_entity(
    dataset_id: Optional[int] = Query(None),
    limit: int = Query(50, gt=0, le=100),
    cursor: Optional[int] = Query(None),
    session: AsyncSession = Depends(get_session),
):
    filters = []
    if dataset_id is not None:
        filters.append(models.MyEntity.dataset_id == dataset_id)
    stmt = get_paginated_query(models.MyEntity, filters, limit, cursor)
    result = await session.execute(stmt)
    items = result.scalars().all()
    next_cursor = None
    if len(items) > limit:
        next_cursor = items[-1].id
        items = items[:-1]
    return {
        "data": [schemas.MyEntity.model_validate(item) for item in items],
        "next_cursor": next_cursor,
    }


@router.get("/{entity_id}", response_model=schemas.MyEntity)
async def get_my_entity(
    entity_id: int,
    session: AsyncSession = Depends(get_session),
):
    from fastapi import HTTPException
    from sqlalchemy import select

    stmt = (
        select(models.MyEntity)
        .where(models.MyEntity.id == entity_id)
        # Add eager loads here if needed:
        # .options(selectinload(models.MyEntity.some_relation))
    )
    result = await session.execute(stmt)
    entity = result.scalar_one_or_none()
    if not entity:
        raise HTTPException(status_code=404, detail="Not found")
    return schemas.MyEntity.model_validate(entity)


# To register: app.include_router(router) in main.py


=============================================================================
TEMPLATE 2: New SQLAlchemy model (add to models.py)
=============================================================================

class MyEntity(Base):
    __tablename__ = "my_entities"

    id = Column(_PK_TYPE, primary_key=True, autoincrement=True, index=True)
    dataset_id = Column(_FK_TYPE, ForeignKey("datasets.id", ondelete="CASCADE"))
    name = Column(Text, nullable=False)
    description = Column(Text)
    entity_type = Column(String, nullable=False)
    meta = Column(JSON)
    created_at = Column(DateTime)

    dataset = relationship("Dataset")


=============================================================================
TEMPLATE 3: New Pydantic schema (add to schemas.py)
=============================================================================

class MyEntityBase(BaseModel):
    name: str
    description: Optional[str] = None
    entity_type: str


class MyEntity(MyEntityBase):
    id: int
    dataset_id: Optional[int] = None
    meta: Optional[dict] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


=============================================================================
TEMPLATE 4: New SQL table
=============================================================================

Add a model to models.py, then generate a migration and refresh schema.sql:

    cd apps/api
    python db_migrate.py revision --autogenerate -m "add my_entities"
    python scripts/dump_schema.py

The resulting PostgreSQL DDL looks like this:

CREATE TABLE IF NOT EXISTS my_entities (
    id             BIGSERIAL PRIMARY KEY,
    dataset_id     BIGINT REFERENCES datasets(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    description    TEXT,
    entity_type    TEXT NOT NULL,
    meta           JSONB,
    created_at     TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_my_entities_dataset ON my_entities (dataset_id);


=============================================================================
TEMPLATE 5: New modality extension (sub-table hanging off features)
=============================================================================

# SQL:
# CREATE TABLE IF NOT EXISTS mymod_features (
#     feature_id     BIGINT PRIMARY KEY REFERENCES features(id) ON DELETE CASCADE,
#     specific_col   TEXT,
#     ...
# );

# Model (models.py):
class MyModFeature(Base):
    __tablename__ = "mymod_features"

    feature_id = Column(_FK_TYPE, ForeignKey("features.id", ondelete="CASCADE"), primary_key=True)
    specific_col = Column(String)

    feature = relationship("Feature", back_populates="mymod")

# Add to Feature model:
# mymod = relationship("MyModFeature", uselist=False, back_populates="feature")


=============================================================================
TEMPLATE 6: New test (add to apps/api/tests/)
=============================================================================

# tests/test_my_entity.py

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
import models
from datetime import datetime, timezone


@pytest.mark.asyncio
async def test_list_my_entity_empty(client: AsyncClient):
    resp = await client.get("/my_entity")
    assert resp.status_code == 200
    assert "data" in resp.json()


@pytest.mark.asyncio
async def test_list_my_entity_with_data(client: AsyncClient, db_session: AsyncSession):
    entity = models.MyEntity(
        name="Test Entity",
        entity_type="custom",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db_session.add(entity)
    await db_session.commit()

    resp = await client.get("/my_entity")
    assert resp.status_code == 200
    names = [e["name"] for e in resp.json()["data"]]
    assert "Test Entity" in names
"""
