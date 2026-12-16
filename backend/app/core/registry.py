"""Generic plug-in registry used by every pluggable area.

Convention: implementation ``name`` of a registry with package ``app.retrieval.embedders``
lives in module ``app/retrieval/embedders/<name>.py`` and registers itself with
``@embedders.register("name")``.
``build`` imports that module on first use, so adding an implementation = adding one file
and setting an env var. Nothing outside ``app/container.py`` should import a concrete
implementation.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.container import Container

type Factory[T] = Callable[["Container"], T]


class UnknownImplementationError(LookupError):
    def __init__(self, kind: str, name: str, known: list[str]) -> None:
        super().__init__(f"unknown {kind} implementation {name!r}; known: {sorted(known)}")


class Registry[T]:
    def __init__(self, kind: str, package: str) -> None:
        self.kind = kind
        self.package = package
        self._factories: dict[str, Factory[T]] = {}

    def register(self, name: str) -> Callable[[Factory[T]], Factory[T]]:
        def decorator(factory: Factory[T]) -> Factory[T]:
            self._factories[name] = factory
            return factory

        return decorator

    def factory(self, name: str) -> Factory[T]:
        if name not in self._factories:
            try:
                importlib.import_module(f"{self.package}.{name}")
            except ModuleNotFoundError as exc:
                if exc.name != f"{self.package}.{name}":
                    raise
                raise UnknownImplementationError(self.kind, name, list(self._factories)) from exc
        if name not in self._factories:
            raise UnknownImplementationError(self.kind, name, list(self._factories))
        return self._factories[name]

    def build(self, name: str, container: Container) -> T:
        return self.factory(name)(container)
