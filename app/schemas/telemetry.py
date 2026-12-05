"""Validated monitoring API response models."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CPUInformation(BaseModel):
    physical_cores: int | None = None
    logical_cores: int | None = None

    utilization_percent: float = Field(
        ge=0,
        le=100,
    )


class MemoryInformation(BaseModel):
    total_bytes: int = Field(ge=0)
    available_bytes: int = Field(ge=0)
    used_bytes: int = Field(ge=0)

    utilization_percent: float = Field(
        ge=0,
        le=100,
    )


class GPUDeviceInformation(BaseModel):
    index: int = Field(ge=0)
    name: str
    memory_total_bytes: int = Field(ge=0)
    memory_used_bytes: int = Field(ge=0)

    utilization_percent: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )


class GPUInformation(BaseModel):
    status: Literal["available", "unavailable"]
    reason: str | None = None

    devices: list[GPUDeviceInformation] = Field(
        default_factory=list,
    )


class ServiceInformation(BaseModel):
    status: Literal["available", "unavailable"]
    latency_ms: float | None = Field(default=None, ge=0)


class InfrastructureInformation(BaseModel):
    database: ServiceInformation
    redis: ServiceInformation


class TelemetryResponse(BaseModel):
    collected_at: datetime
    service: str
    version: str

    configured_backend: Literal["cpu", "gpu", "auto"]

    cpu: CPUInformation
    memory: MemoryInformation
    gpu: GPUInformation

    host_uptime_seconds: int = Field(ge=0)

    services: InfrastructureInformation
