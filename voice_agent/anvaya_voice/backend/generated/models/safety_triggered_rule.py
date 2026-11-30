from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.safety_risk_level import SafetyRiskLevel
from ..models.safety_triggered_rule_category import SafetyTriggeredRuleCategory






T = TypeVar("T", bound="SafetyTriggeredRule")



@_attrs_define
class SafetyTriggeredRule:
    """ 
        Attributes:
            rule_id (str):  Example: RED_FLAG_CHEST_PAIN.
            category (SafetyTriggeredRuleCategory):
            severity (SafetyRiskLevel):
            matched_signal (str):
     """

    rule_id: str
    category: SafetyTriggeredRuleCategory
    severity: SafetyRiskLevel
    matched_signal: str
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        rule_id = self.rule_id

        category = self.category.value

        severity = self.severity.value

        matched_signal = self.matched_signal


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "rule_id": rule_id,
            "category": category,
            "severity": severity,
            "matched_signal": matched_signal,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        rule_id = d.pop("rule_id")

        category = SafetyTriggeredRuleCategory(d.pop("category"))




        severity = SafetyRiskLevel(d.pop("severity"))




        matched_signal = d.pop("matched_signal")

        safety_triggered_rule = cls(
            rule_id=rule_id,
            category=category,
            severity=severity,
            matched_signal=matched_signal,
        )


        safety_triggered_rule.additional_properties = d
        return safety_triggered_rule

    @property
    def additional_keys(self) -> list[str]:
        return list(self.additional_properties.keys())

    def __getitem__(self, key: str) -> Any:
        return self.additional_properties[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.additional_properties[key] = value

    def __delitem__(self, key: str) -> None:
        del self.additional_properties[key]

    def __contains__(self, key: str) -> bool:
        return key in self.additional_properties
