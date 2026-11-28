from __future__ import annotations

import importlib.resources
import json
import logging
import os
import tomllib
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Self

import tinkerbox
import tinkerbox.builtin
import tinkerbox.utils
from tinkerbox import TinkerboxError, config_paths
from tinkerbox.alias_enum import AliasEnum
from tinkerbox.utils import normalize_string_list

logger = logging.getLogger(__name__)


class ProfileKind(AliasEnum):
    CONTAINER = "container"
    IMAGE = "image"

    @classmethod
    def aliases(cls) -> dict[str, ProfileKind]:
        return {
            "c": cls.CONTAINER,
            "i": cls.IMAGE,
        }


@dataclass
class Profile(ABC):
    profile_source: str | Path
    description: str | None = None
    extends: list[str] = field(default_factory=list)

    @staticmethod
    @abstractmethod
    def kind() -> ProfileKind:
        pass

    @classmethod
    def from_object(
        cls,
        obj: dict[str, Any],
        profile_source: str | Path,
    ):

        profile = cls(profile_source=profile_source)

        if description := obj.pop("description", None):
            profile.description = parse_string(
                description,
                cls.kind(),
                "description",
                profile_source,
            )

        if extends := obj.pop("extends", None):
            profile.extends = parse_string_list(
                extends,
                cls.kind(),
                "extends",
                profile_source,
            )

        return profile

    def to_object(self, fill_unset=False) -> dict[str, Any]:
        obj = {}
        if fill_unset or self.description:
            obj["description"] = self.description
        if fill_unset or self.extends:
            obj["extends"] = self.extends

        return obj

    def flatten(self) -> Self:
        """
        Merges this profile over loaded profiles form the `extends` field.
        """

        visited_names = set()
        visited_sources = set()
        stack = [*self.extends]
        flat = replace(self)  # Make deep copy

        if self.profile_source:
            visited_sources.add(self.profile_source)

        while stack:
            name = stack.pop(-1)

            if name in visited_names:
                continue

            base = type(self).load(name)

            source = base.profile_source
            if source in visited_sources:
                continue

            visited_names.add(name)
            visited_sources.add(source)

            # Each call to load() creates a new independent instance
            # of profile, so we can safely mutate it without aliasing.
            stack.extend(base.extends)
            base.extends = []
            flat = base.merge(flat)

        flat.profile_source = self.profile_source

        return flat

    def merge(self, other: Self) -> Self:
        merged = type(self)(other.profile_source)

        merged.description = self.description
        if other.description is not None:
            merged.description = other.description

        merged.extends = [*self.extends, *other.extends]

        return merged

    def variables(self) -> dict[str, str]:
        variables = {k: v for k, v in os.environ.items()}

        if tz := tinkerbox.utils.timezone():
            variables["TZ"] = tz

        return variables

    @abstractmethod
    def substitute(self, variables: dict[str, str]) -> Self:
        """
        Substitutes `@{VAR}` in fields.
        """

    @classmethod
    def load(cls, name: str) -> Self:
        if name == "builtin:default":
            return cls.default()

        for dir in config_paths():
            for suffix in ["json", "toml"]:
                path = dir / cls.kind().value / f"{name}.{suffix}"
                if path.is_file():
                    logger.debug('Loading %s profile form "%s"', cls.kind(), path)
                    obj = None
                    try:
                        if suffix == "json":
                            with path.open("r") as f:
                                obj = json.load(f)
                        if suffix == "toml":
                            with path.open("br") as f:
                                obj = tomllib.load(f)
                    except (
                        json.JSONDecodeError,
                        tomllib.TOMLDecodeError,
                        ValueError,
                    ) as exc:
                        raise ProfileParsingError(
                            kind=cls.kind(),
                            source=path,
                            msg=str(exc),
                        ) from exc
                    except Exception as exc:
                        exc.add_note(f"Profile source: {path}")
                        raise
                    if obj:
                        if not isinstance(obj, dict):
                            raise ProfileNotObjectError(kind=cls.kind(), source=path)
                        profile = cls.from_object(obj, profile_source=path)
                        return profile

        if name == "default":
            return cls.default()

        raise ProfileNotFoundError(cls.kind(), name)

    @classmethod
    def default(cls) -> Self:
        resource = (
            importlib.resources.files(tinkerbox.builtin.__package__)
            / f"default-{cls.kind()}.toml"
        )
        assert resource.is_file()

        logger.debug("Loading build-in %s default profile", cls.kind())
        obj = tomllib.loads(resource.read_text("utf-8"))
        profile = cls.from_object(obj, profile_source="built-in:default")
        return profile


def list_profiles(kind: ProfileKind) -> set[str]:
    profiles = {"default"}
    for dir in config_paths():
        dir = dir / kind.value
        if dir.is_dir():
            for path in dir.iterdir():
                if not path.is_file() or path.suffix not in [".json", ".toml"]:
                    continue
                name = path.with_suffix("").name
                profiles.add(name)

    return profiles


@dataclass
class InvalidProfileError(TinkerboxError):
    kind: ProfileKind | None = None
    source: str | Path | None = None

    def __post_init__(self):
        parts: list[str] = ["Profile"]
        if self.kind:
            parts.append(str(self.kind))

        parts.append("is invalid")

        if self.source is not None:
            parts.append(f"[{self.source}]")

        msg = " ".join(parts)

        TinkerboxError.__init__(self, msg)

    def _where(self) -> str:
        parts: list[str] = []

        match self.kind:
            case ProfileKind.CONTAINER:
                parts.append("container profile")
            case ProfileKind.IMAGE:
                parts.append("image profile")
            case _:
                parts.append("profile")

        if self.source:
            parts.append(f"[{self.source}]")

        return " ".join(parts)


@dataclass
class ProfileParsingError(InvalidProfileError):
    msg: str = field(kw_only=True)

    def __post__init__(self):
        msg = f"Failed to decode {self._where()}: {self.msg}"
        TinkerboxError.__init__(self, msg)


class ProfileNotObjectError(InvalidProfileError):
    def __post_init__(self):
        msg = f"{self._where().capitalize()} should be an object"
        TinkerboxError.__init__(self, msg)


@dataclass
class InvalidFieldError(InvalidProfileError):
    msg: str = field(kw_only=True)
    field: str | None = None
    value: Any = None

    def __post_init__(self):
        field = f" field {self.field!r}" if self.field else ""
        msg = f"{self._where().capitalize()}{field}: {self.msg} (value: {self.value!r})"
        TinkerboxError.__init__(self, msg)


@dataclass
class UnexpectedFieldsError(InvalidProfileError):
    fields: list[str] = field(default_factory=list)

    def __post_init__(self):
        fields = ", ".join(f"{f!r}" for f in self.fields)
        msg = f"{self._where().capitalize()} unexpected fields: {fields}"
        TinkerboxError.__init__(self, msg)


@dataclass
class ProfileNotFoundError(TinkerboxError):
    kind: ProfileKind
    name: str

    def __post_init__(self):
        msg = f"Unable to find {self.kind!r} profile {self.name!r}"
        TinkerboxError.__init__(self, msg)


def parse_enum[T](
    value: Any,
    factory: Callable[[Any], T],
    profile_kind: ProfileKind,
    profile_field: str,
    profile_source: str | Path | None,
) -> T:
    if not isinstance(value, str):
        raise InvalidFieldError(
            msg="expecting a string",
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )
    try:
        return factory(value)
    except (TypeError, ValueError, KeyError) as exc:
        raise InvalidFieldError(
            msg=str(exc),
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )


def parse_enum_set[T](
    value: Any,
    factory: Callable[[Any], T],
    profile_kind: ProfileKind,
    profile_field: str,
    profile_source: str | Path | None,
) -> set[T]:
    try:
        string_list = normalize_string_list(value)
    except TypeError:
        raise InvalidFieldError(
            msg="expecting a list of strings or string",
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )
    return {factory(s) for s in string_list}


def parse_object_list[T](
    value: Any,
    factory: Callable[[Any], T],
    profile_kind: ProfileKind,
    profile_field: str,
    profile_source: str | Path | None,
) -> list[T]:
    if not isinstance(value, list):
        raise InvalidFieldError(
            msg="expecting a list of dicts",
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )
    try:
        return [factory(x) for x in value]
    except (TypeError, ValueError, KeyError) as exc:
        raise InvalidFieldError(
            msg=str(exc),
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )


def parse_string(
    value: Any,
    profile_kind: ProfileKind,
    profile_field: str,
    profile_source: str | Path | None,
) -> str:
    if not isinstance(value, str):
        raise InvalidFieldError(
            msg="expecting a string",
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )
    return value


def parse_string_list(
    value: Any,
    profile_kind: ProfileKind,
    profile_field: str,
    profile_source: str | Path | None,
) -> list[str]:
    try:
        return normalize_string_list(value)
    except TypeError:
        raise InvalidFieldError(
            msg="expecting either a list of strings or a string",
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )


def parse_string_or_string_list(
    value: Any,
    profile_kind: ProfileKind,
    profile_field: str,
    profile_source: str | Path | None,
) -> str | list[str]:
    if not isinstance(value, str) and not (
        isinstance(value, list) and all(isinstance(x, str) for x in value)
    ):
        raise InvalidFieldError(
            msg="expecting a string or a list of strings",
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )
    return value


def parse_string_map(
    value: Any,
    profile_kind: ProfileKind,
    profile_field: str,
    profile_source: str | Path | None,
) -> dict[str, str]:
    if isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for (k, v) in value.items()
    ):
        return value
    elif isinstance(value, list) and all(isinstance(x, str) for x in value):
        return {k: v for k, v in ((x.split("=", 1) + [""])[:2] for x in value)}
    else:
        raise InvalidFieldError(
            msg='expecting a dict with string keys and values or a list of strings in "KEY=VAL" format',
            kind=profile_kind,
            field=profile_field,
            value=value,
            source=profile_source,
        )
