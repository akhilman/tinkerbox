from dataclasses import dataclass, field, replace
from typing import Any, Self

from tinkerbox.utils import split_fields, substitute


@dataclass
class Volume:
    """
    Represents a --volume mount with separate, typed fields.
    """

    target: str  # Container path
    source: str | None = None  # Host path or volume name
    options: set[str] = field(default_factory=set)

    @classmethod
    def from_object(cls, obj: Any) -> Self:
        if isinstance(obj, str):
            return cls.from_argument(obj)
        elif not isinstance(obj, dict):
            raise TypeError("volume should be either a dict or a string")

        obj = {**obj}

        target = obj.pop("target", None) or obj.pop("tgt", None)
        if not target:
            raise ValueError("volume should have at least `target` field")
        if not isinstance(target, str):
            raise TypeError("volume's `target` field should be a string")

        source = obj.pop("source", None) or obj.pop("src", None)
        if not isinstance(source, str | None):
            raise TypeError("volume's `source` field should be a string")

        options = obj.pop("options", [])
        if isinstance(options, str):
            options = split_fields(options, ",")
        elif not isinstance(options, list):
            raise TypeError(
                "volume's `options` field must be string or list of strings"
            )

        if obj:
            raise ValueError(
                f"volume object has unexpected fields: {', '.join(obj.keys())}"
            )

        return cls(target=target, source=source, options=set(options))

    @classmethod
    def from_argument(cls, volume: str) -> Self:
        """Parse from Podman --volume format: [SOURCE:]TARGET[:OPTIONS]"""
        parts = split_fields(volume, ":", 2)

        match parts:
            case [target]:
                return cls(target=target)
            case [source, target]:
                return cls(target=target, source=source)
            case [source, target, options]:
                options = set(split_fields(options, ","))
                return cls(target=target, source=source, options=options)
            case _:
                raise ValueError(f"invalid volume format: {volume}")

    def to_object(self) -> dict[str, str | list[str]]:
        obj = {"target": self.target}
        if self.source:
            obj["source"] = self.source
        if self.options:
            obj["options"] = sorted(self.options)

        return obj

    def to_argument(self) -> str:
        """Convert to Podman --volume format: [SOURCE:]TARGET:[OPTIONS]"""

        arg = f"{self.target}"
        if self.source:
            arg = f"{self.source}:{arg}"
        if self.options:
            opts_str = ",".join(sorted(self.options))
            arg = f"{arg}:{opts_str}"

        return arg

    def substitute(self, variables: dict[str, str]) -> Self:
        return replace(
            self,
            target=substitute(self.target, variables),
            source=substitute(self.source, variables) if self.source else None,
        )
