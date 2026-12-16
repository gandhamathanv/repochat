"""No-op masker (``SECRET_MASKER=none``), e.g. for trusted internal repos."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.ingestion.interfaces import SecretMasker, secret_maskers

if TYPE_CHECKING:
    from app.container import Container


def identity(text: str) -> str:
    return text


@secret_maskers.register("none")
def build(container: Container) -> SecretMasker:
    return identity
