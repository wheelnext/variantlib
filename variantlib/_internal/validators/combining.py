from __future__ import annotations

import logging
from typing import TYPE_CHECKING, TypeVar

from variantlib.errors import ValidationError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from typing import Any

logger = logging.getLogger(__name__)

T = TypeVar("T")


def validate_or(validators: Sequence[Callable[[T], Any]], value: Any) -> None:
    """
    Validate a value using a list of validators. If any validator raises an
    exception, the next one is tried. If all validators fail, the last exception
    is raised.
    """
    if not validators:
        raise ValidationError("No validators provided.")

    exceptions = []
    for validator in validators:
        try:
            validator(value)
            break

        except ValidationError as e:
            exceptions.append(e)
            continue

    else:
        if exceptions:
            for exc in exceptions:
                logger.exception(
                    "Validator %(name)s failed for value `%(value)s`",
                    {
                        "name": getattr(validator, "__name__", "<unknown>"),
                        "value": value,
                    },
                    exc_info=exc,
                )
            raise exceptions[-1]


def validate_and(validators: Sequence[Callable[[T], Any]], value: Any) -> None:
    """
    Validate a value using a list of validators. If any validator raises an
    exception, the next one is tried. If all validators fail, the last exception
    is raised.
    """
    if not validators:
        raise ValueError("No validators provided.")

    try:
        for validator in validators:
            validator(value)

    except ValidationError:
        logger.exception(
            "Validator %(name)s failed for value `%(value)s`",
            {"name": getattr(validator, "__name__", "<unknown>"), "value": value},
        )
        raise
