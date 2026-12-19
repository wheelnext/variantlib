"""
Variant property models
=======================

.. autoclass:: VariantDescription
   :members:
.. autoclass:: VariantFeature
   :members:
.. autoclass:: VariantProperty
   :members:
.. autoclass:: VariantValidationResult
   :members:
"""

from __future__ import annotations

import contextlib
import hashlib
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING

from variantlib._internal.models.base import BaseModel
from variantlib._internal.validators.base import (
    validate_list_all_unique,
    validate_matches_re,
    validate_type,
)
from variantlib._internal.validators.combining import validate_and
from variantlib.constants import (
    NULL_VARIANT_LABEL,
    VALIDATION_FEATURE_NAME_REGEX,
    VALIDATION_FEATURE_REGEX,
    VALIDATION_NAMESPACE_REGEX,
    VALIDATION_PROPERTY_REGEX,
    VALIDATION_VALUE_REGEX,
    VALIDATION_VARIANT_LABEL_REGEX,
)
from variantlib.errors import ValidationError
from variantlib.protocols import (
    VariantDescriptionDict,
    VariantFeatureName,
    VariantFeatureValue,
    VariantLabel,
    VariantNamespace,
)

if TYPE_CHECKING:
    from typing import Self

__all__ = [
    "VariantDescription",
    "VariantFeature",
    "VariantProperty",
    "VariantValidationResult",
]

VARIANT_HASH_LENGTH = 8


@dataclass(frozen=True, order=True)
class VariantFeature(BaseModel):
    """A data class encompassing a specific variant feature."""

    #: Variant namespace
    namespace: VariantNamespace = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, VariantNamespace),
                    lambda v: validate_matches_re(v, VALIDATION_NAMESPACE_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )
    #: Variant feature name
    feature: VariantFeatureName = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, VariantFeatureName),
                    lambda v: validate_matches_re(v, VALIDATION_FEATURE_NAME_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )

    @property
    def feature_hash(self) -> int:
        # __class__ is being added to guarantee the hash to be specific to this class
        # note: can't use `self.__class__` because of inheritance
        return hash((VariantFeature, self.namespace, self.feature))

    def to_str(self) -> str:
        """Get the canonical ``{namespace} :: {feature}`` string"""
        return f"{self.namespace} :: {self.feature}"

    @classmethod
    def from_str(cls, input_str: str) -> Self:
        """Create from the ``{namespace} :: {feature}`` string"""
        # Try matching the input string with the regex pattern
        match = VALIDATION_FEATURE_REGEX.fullmatch(input_str.strip())
        if match is None:
            raise ValidationError(
                f"Invalid format: `{input_str}`, expected format: "
                "'<namespace> :: <feature>'"
            )

        # Extract the namespace, feature, and value from the match groups
        namespace = match.group("namespace")
        feature = match.group("feature")

        # Return an instance of VariantFeature using the parsed values
        return cls(namespace=namespace, feature=feature)


@dataclass(frozen=True, order=True)
class VariantProperty(BaseModel):
    """
    A data class encompassing a specific variant property.
    """

    #: Variant namespace
    namespace: VariantNamespace = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, VariantNamespace),
                    lambda v: validate_matches_re(v, VALIDATION_NAMESPACE_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )
    #: Variant feature name
    feature: VariantFeatureName = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, VariantFeatureName),
                    lambda v: validate_matches_re(v, VALIDATION_FEATURE_NAME_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )

    #: Variant feature value
    value: VariantFeatureValue = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, VariantFeatureValue),
                    lambda v: validate_matches_re(v, VALIDATION_VALUE_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            )
        }
    )

    @property
    def feature_hash(self) -> int:
        # match the hash of matching VariantFeature
        return hash((VariantFeature, self.namespace, self.feature))

    @property
    def property_hash(self) -> int:
        # __class__ is being added to guarantee the hash to be specific to this class
        return hash((self.__class__, self.namespace, self.feature, self.value))

    @property
    def feature_object(self) -> VariantFeature:
        """Get the object for the variant feature"""
        return VariantFeature(namespace=self.namespace, feature=self.feature)

    def to_str(self) -> str:
        """Get the canonical ``{namespace} :: {feature} :: {value}`` string"""
        # Variant-Property: <namespace> :: <feature> :: <val>
        return f"{self.namespace} :: {self.feature} :: {self.value}"

    @classmethod
    def from_str(cls, input_str: str) -> Self:
        """Create from the ``{namespace} :: {feature} :: {value}`` string"""
        # Try matching the input string with the regex pattern
        match = VALIDATION_PROPERTY_REGEX.fullmatch(input_str.strip())

        if match is None:
            raise ValidationError(
                f"Invalid format: `{input_str}`, "
                "expected format: `<namespace> :: <feature> :: <value>`"
            )

        # Extract the namespace, feature, and value from the match groups
        namespace = match.group("namespace")
        feature = match.group("feature")
        value = match.group("value")

        # Return an instance of VariantProperty using the parsed values
        return cls(namespace=namespace, feature=feature, value=value)


@dataclass(frozen=True)
class VariantDescription(BaseModel):
    """
    A data class describing a single variant.

    A data class storing the list of properties and the label of a particular
    variant.
    """

    #: The list of properties, sorted lexically by namespace, feature name and value
    properties: list[VariantProperty] = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, list[VariantProperty]),
                    lambda v: validate_list_all_unique(
                        v, keys=["namespace", "feature", "value"]
                    ),
                ],
                value=val,
            ),
        },
        default_factory=list,
    )

    #: Variant label
    label: VariantLabel = field(
        metadata={
            "validator": lambda val: validate_and(
                [
                    lambda v: validate_type(v, str),
                    lambda v: validate_matches_re(v, VALIDATION_VARIANT_LABEL_REGEX),  # pyright: ignore[reportArgumentType]
                ],
                value=val,
            ),
        },
        default="",
    )

    def __post_init__(self) -> None:
        # We sort the data so that they always get displayed/hashed
        # in a consistent manner.
        # Note: We have to execute this before validation to guarantee hash consistency.

        with contextlib.suppress(AttributeError):
            # Only "legal way" to modify a frozen dataclass attribute post init.
            object.__setattr__(self, "properties", sorted(self.properties))

        # default the label to "null" or hexdigest
        if not self.label:
            with contextlib.suppress(AttributeError):
                object.__setattr__(
                    self,
                    "label",
                    NULL_VARIANT_LABEL if self.is_null_variant() else self.hexdigest,
                )
        elif self.is_null_variant():
            if self.label != NULL_VARIANT_LABEL:
                raise ValidationError(
                    f"Null variant must always use {NULL_VARIANT_LABEL!r} label"
                )
        elif self.label == NULL_VARIANT_LABEL:
            raise ValidationError(
                f"{NULL_VARIANT_LABEL!r} label can be used only for the null variant"
            )

        # Execute the validator
        super().__post_init__()

    def is_null_variant(self) -> bool:
        """
        Check if the variant is a null variant.

        A null variant is a variant with no properties.
        """
        return not self.properties

    @cached_property
    def hexdigest(self) -> str:
        """
        Compute the hash of the object.
        """
        hash_object = hashlib.sha256()
        # Append a newline to every serialized property to ensure that they
        # are separated from one another. Otherwise, two "adjacent" variants
        # such as:
        #     a :: b :: cx
        #     d :: e :: f
        # and:
        #     a :: b :: c
        #     xd :: e :: f
        # would serialize to the same hash.
        for vprop in self.properties:
            hash_object.update(f"{vprop.to_str()}\n".encode())

        # Like digest() except the digest is returned as a string object of double
        # length, containing only hexadecimal digits. This may be used to exchange the
        # value safely in email or other non-binary environments.
        # Source: https://docs.python.org/3/library/hashlib.html#hashlib.hash.hexdigest
        return hash_object.hexdigest()[:VARIANT_HASH_LENGTH]

    def to_dict(self) -> VariantDescriptionDict:
        data = asdict(self)

        result: defaultdict[str, dict[str, list[str]]] = defaultdict(
            lambda: defaultdict(list)
        )

        for vprop in data["properties"]:
            namespace = vprop["namespace"]
            feature = vprop["feature"]
            value = vprop["value"]
            result[namespace][feature].append(value)

        return dict(result)

    @classmethod
    def from_dict(cls, data: VariantDescriptionDict, label: VariantLabel) -> Self:
        vprops = [
            VariantProperty(namespace=namespace, feature=key, value=vprop_val)
            for namespace, vdata in data.items()
            for key, vprop_values in vdata.items()
            for vprop_val in vprop_values
        ]

        return cls(properties=vprops, label=label)


@dataclass(frozen=True)
class VariantValidationResult:
    """A data class used to store the validation result for variant properties"""

    #: A mapping from tested properties to validation results.
    #:
    #: The value is ``True`` for a valid property, ``False`` for an invalid property,
    #: or ``None`` if property could not be verified (the provider plugin was not
    #: available).
    results: dict[VariantProperty, bool | None]

    #: A set of variant features that violated the
    #: :class:`~variantlib.protocols.VariantFeatureConfigType.multi_value` constraints.
    #:
    #: A feature is included in the set if the variant wheel specified more than one
    #: value for it, while the corresponding ``multi_value`` field was ``False``.
    multi_value_violations: frozenset[VariantFeature]

    def is_valid(self, allow_unknown_plugins: bool = True) -> bool:
        """
        Determine whether the validation was successful.

        :param allow_unknown_plugins: Whether properties from unavailable plugins should
                                      be considered valid. If ``True``, validation will
                                      succeed even if some of the properties could not
                                      be validated. If ``False``, any missing plugin
                                      will result in a failure.
        :returns: ``True`` if validation succeeded, ``False`` otherwise.
        """

        return (
            not self.multi_value_violations
            and False not in self.results.values()
            and (allow_unknown_plugins or None not in self.results.values())
        )

    @property
    def invalid_properties(self) -> list[VariantProperty]:
        """List of properties declared invalid by plugins"""
        return [x for x, y in self.results.items() if y is False]

    @property
    def unknown_properties(self) -> list[VariantProperty]:
        """List of properties not in any recognized namespace"""
        return [x for x, y in self.results.items() if y is None]
