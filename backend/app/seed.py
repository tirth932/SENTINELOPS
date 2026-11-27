"""Idempotent demo seed. The demo user exists only because SEED_DEMO is on."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.evaluation.expectations import EXPECTATIONS
from app.models import (
    EvaluationDataset,
    EvaluationScenario,
    Incident,
    IncidentEvent,
    Membership,
    Organization,
    Runbook,
    Service,
    ServiceDependency,
    SimDeployment,
    SimHealth,
    SimLog,
    SimMetric,
    SimTrace,
    User,
)
from app.security import hash_password
from app.simulator.catalog import DEPENDENCIES, RUNBOOKS, SERVICES
from app.simulator.worlds import SCENARIOS, T0, build_worlds

DEMO_EMAIL = "demo@sentinelops.dev"
DEMO_PASSWORD = "SentinelDemo!2026"
DEMO_ORG = "SentinelOps Demo"


async def provision_org(session: AsyncSession, org_id: uuid.UUID) -> None:
    existing = await session.scalar(select(Service.id).where(Service.org_id == org_id))
    if existing:
        return
    ids: dict[str, uuid.UUID] = {}
    for item in SERVICES:
        service = Service(org_id=org_id, data_origin="simulated", **item)
        session.add(service)
        await session.flush()
        ids[item["key"]] = service.id
    for upstream, downstream in DEPENDENCIES:
        session.add(
            ServiceDependency(
                org_id=org_id,
                upstream_id=ids[upstream],
                downstream_id=ids[downstream],
            )
        )
    for book in RUNBOOKS:
        session.add(Runbook(org_id=org_id, status="approved", version=1, **book))
    await session.flush()


async def _seed_simulator(session: AsyncSession) -> None:
    existing = await session.scalar(select(SimLog.id).limit(1))
    if existing:
        return
    for _world_key, world in build_worlds().items():
        for row in world["logs"]:
            session.add(SimLog(**row))
        for row in world["metrics"]:
            session.add(SimMetric(**row))
        for row in world["traces"]:
            session.add(SimTrace(**row))
        for row in world["deployments"]:
            session.add(SimDeployment(**row))
        for row in world["health"]:
            session.add(SimHealth(**row))
    await session.flush()


async def _seed_evaluations(session: AsyncSession, org_id: uuid.UUID) -> None:
    existing = await session.scalar(select(EvaluationDataset.id).where(EvaluationDataset.name == "core-12"))
    if existing:
        return
    dataset = EvaluationDataset(org_id=org_id, name="core-12")
    session.add(dataset)
    await session.flush()
    for key, spec in SCENARIOS.items():
        session.add(
            EvaluationScenario(
                dataset_id=dataset.id,
                key=key,
                title=spec["title"],
                description=spec["description"],
                expected=EXPECTATIONS[key],
            )
        )


async def seed(session: AsyncSession) -> None:
    await _seed_simulator(session)
    user = await session.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        org = Organization(name=DEMO_ORG)
        session.add(org)
        await session.flush()
        user = User(email=DEMO_EMAIL, name="Demo Operator", password_hash=hash_password(DEMO_PASSWORD))
        session.add(user)
        await session.flush()
        session.add(Membership(org_id=org.id, user_id=user.id, role="owner"))
        await provision_org(session, org.id)
        services = {
            row.key: row
            for row in (await session.scalars(select(Service).where(Service.org_id == org.id))).all()
        }
        resolved = Incident(
            org_id=org.id,
            public_id="INC-1008",
            title="Resolved: authentication latency last week",
            description="Historical episode used as memory. Not the live fault.",
            service_id=services["auth-service"].id,
            severity="medium",
            status="resolved",
            detected_at=T0 - timedelta(days=6),
            resolved_at=T0 - timedelta(days=6, hours=-2),
            scenario_key="auth_config",
            data_origin="simulated",
            summary="Verified episodic example. JWT issuer mismatch was corrected in the demo environment.",
            created_by=user.id,
        )
        active = Incident(
            org_id=org.id,
            public_id="INC-1042",
            title=SCENARIOS["bad_deploy"]["title"],
            description=SCENARIOS["bad_deploy"]["description"],
            service_id=services["payment-service"].id,
            severity="critical",
            status="new",
            detected_at=T0,
            scenario_key="bad_deploy",
            data_origin="simulated",
            summary="",
            created_by=user.id,
        )
        session.add(resolved)
        session.add(active)
        await session.flush()
        session.add(
            IncidentEvent(
                seq=1,
                org_id=org.id,
                incident_id=active.id,
                kind="opened",
                message="Incident opened against simulated telemetry.",
                payload={"simulated": True},
                created_at=datetime.now(UTC),
            )
        )
        from app.models import MemoryItem

        session.add(
            MemoryItem(
                org_id=org.id,
                type="episodic",
                status="verified",
                title="auth-service: auth_config_error",
                content="Historical demo episode. Sign-in failed closed because the JWT issuer did not match.",
                content_hash="seed-episode-auth",
                source_incident_id=resolved.id,
                created_by="seed",
                provenance={"policy": "seed", "simulated": True},
                simulated=True,
                outcome="success",
            )
        )
        await _seed_evaluations(session, org.id)
    else:
        membership = await session.scalar(select(Membership).where(Membership.user_id == user.id))
        if membership:
            await _seed_evaluations(session, membership.org_id)
    await session.commit()
