import itertools
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from tinkerbox.system_shell import CalledProcessError, DependencyError, run_capture

logger = logging.getLogger(__name__)


def normalize_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        value = [value]
    if not all(isinstance(v, str) for v in value):
        raise TypeError("value should be either string or list of strings")
    return [w.strip() for w in itertools.chain(*(v.split(",") for v in value))]


def normalize_bool_value(value: str | int | bool) -> bool:
    if isinstance(value, str):
        if value.lower() in ["true", "yes", "y", "1"]:
            return True
        if value.lower() in ["false", "no", "n", "0"]:
            return False
    if isinstance(value, int):
        return bool(value)
    else:
        raise TypeError(f"can not convert value {value!r} to bool")


def split_fields(value: str, sep=":", max_splits=-1) -> list[str]:
    parts = []
    start = 0
    depth = 0

    for i, char in enumerate(value):
        if max_splits != -1 and len(parts) >= max_splits:
            break
        if char == "@" and i + 1 < len(value) and value[i + 1] == "{":
            depth += 1
        elif char == "}" and depth:
            depth -= 1
        elif char == sep and depth == 0:
            parts.append(value[start:i])
            start = i + 1

    parts.append(value[start:])
    return parts


_SUBSTITUTE_VAR = re.compile(r"@\{([A-Za-z_][A-Za-z0-9_]*)((\?|:-)([^}]*))?\}")


def substitute(text: str, variables: dict[str, str]) -> str:
    """
    Substitute variables in `text`.

    Variables use the following syntax:

        @{VAR}           Required variable. Raises ValueError if undefined.
        @{VAR?}          Optional variable. Substitutes an empty string if undefined.
        @{VAR:-default}  Substitutes `default` if the variable is undefined or empty.

    Variable names must start with a letter or underscore and contain only
    letters, digits, and underscores.

    Args:
        text: Text containing variable references.
        variables: Mapping of variable names to their values.

    Returns:
        The text with all variable references substituted.

    Raises:
        KeyError: If a required variable is not defined.
    """

    def replace(match: re.Match[str], visited) -> str:
        name = match.group(1)
        operator = match.group(3)
        default = match.group(4)

        if name in visited:
            raise RecursionError(f"variables {name!r} depends on itself")

        if name in variables:
            value = variables[name]
            return _SUBSTITUTE_VAR.sub(lambda x: replace(x, {name, *visited}), value)

        if operator == "?":
            return ""

        if operator == ":-" and default:
            return default

        # TODO: agent - ErrorType was changed from ValueError to TypeError. Walk through all call tree and update docstrings.
        raise KeyError(f"variable {name!r} is not defined")

    return _SUBSTITUTE_VAR.sub(lambda x: replace(x, set()), text)


@lru_cache
def timezone() -> str | None:
    try:
        timezone = run_capture(
            "timedatectl", "show", "--property=Timezone", "--value"
        ).strip()
    except (DependencyError, CalledProcessError) as exc:
        logger.warning("Failed to get timezone from timedatectl: %s", exc)
    else:
        return timezone

    try:
        zone_file = Path("/etc/localtime")
        if zone_file.is_symlink():
            timezone = zone_file.resolve().relative_to("/usr/share/zoneinfo")
            timezone = str(timezone)
            return timezone
    except (OSError, RuntimeError, ValueError) as exc:
        logger.warning("Can not determine timezone form `/etc/localtime`: %s", exc)

    logger.warning("Unable to detect the host's timezone")
    return None
