from dataclasses import dataclass, field, replace
from typing import Any, Self

from tinkerbox.utils import split_fields, substitute


@dataclass
class Mount:
    """
    Represents a --mount  with separate, typed fields.
    """

    mount_type: str
    options: dict[str, str | bool | None] = field(default_factory=dict)

    @classmethod
    def from_object(cls, obj: Any) -> Self:
        if isinstance(obj, str):
            return cls.from_argument(obj)
        elif not isinstance(obj, dict):
            raise TypeError("mount should be either a dict or a string")

        obj = {**obj}

        try:
            mount_type = obj.pop("type")
        except KeyError:
            raise ValueError("mount should have at least `type` field")
        if not isinstance(mount_type, str):
            raise TypeError("mount's `type` field should be a string")

        # TODO: agent - `True` and `None` handling is changed, update docstring.
        options = {k: v for k, v in obj.items() if v is not None}
        if not all(
            isinstance(k, str) and isinstance(v, str | bool | None)
            for k, v in options.items()
        ):
            raise TypeError("mount options should be strings or nils")

        return cls(mount_type, options=options)

    @classmethod
    def from_argument(cls, arg: str) -> Self:
        """Parse from (type=TYPE,|TYPE:)TYPE-SPECIFIC-OPTION[,...] string"""
        parts = split_fields(arg, ":", 1)
        obj = {}
        match parts:
            case [mount_type, rest]:
                obj["type"] = mount_type
            case [rest]:
                pass

        parts = split_fields(rest, ",")

        for part in parts:
            key_val = split_fields(part, "=", 1)
            match key_val:
                case [key, val]:
                    obj[key] = val
                case [key]:
                    obj[key] = True

        return cls.from_object(obj)

    def to_object(self) -> dict[str, str | bool | None]:
        return {"type": self.mount_type, **self.options}

    def to_argument(self) -> str:
        """Convert to Podman --mount format: type=TYPE,TYPE-SPECIFIC-OPTION[,...]"""

        arg = f"type={self.mount_type}"
        # TODO: agent - `True` handling is changed, update docstring.
        for key, val in sorted(self.options.items()):
            if val is True:
                arg += f",{key}"
            elif val is False:
                arg += f",{key}=false"
            elif isinstance(val, str):
                arg += f",{key}={val}"
            # `None` values are omitted.

        return arg

    def substitute(self, variables: dict[str, str]) -> Self:
        return replace(
            self,
            options={
                k: (substitute(v, variables) if isinstance(v, str) else v)
                for k, v in self.options.items()
            },
        )
