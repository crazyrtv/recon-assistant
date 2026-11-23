from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any, Iterable, Protocol, Sequence

NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


class Cursor(Protocol):
    lastrowid: int | None

    def fetchone(self) -> Any: ...
    def fetchall(self) -> list: ...
    def __iter__(self): ...


class Connection(Protocol):
    """What the application relies on. Both backends provide exactly this."""
    workspace: str
    dialect: str

    def execute(self, sql: str, params: Sequence | dict = ()) -> Cursor: ...
    def executemany(self, sql: str, seq: Iterable[Sequence]) -> Any: ...
    def executescript(self, sql: str) -> Any: ...
    def columns(self, table: str) -> set[str]: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
    def close(self) -> None: ...


class Backend(ABC):
    dialect = "base"

    @staticmethod
    def check(name: str) -> str:
        if not NAME.match(name or ""):
            raise ValueError("invalid workspace name")
        return name

    @abstractmethod
    def connect(self, workspace: str, create: bool = False) -> Connection: ...

    @abstractmethod
    def exists(self, workspace: str) -> bool: ...

    @abstractmethod
    def list(self) -> list[str]: ...

    def describe(self) -> str:
        return self.dialect
