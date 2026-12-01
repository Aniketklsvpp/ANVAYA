from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.safety_evaluate_response_evaluated_by import SafetyEvaluateResponseEvaluatedBy
from ..models.safety_evaluate_response_recommended_action import SafetyEvaluateResponseRecommendedAction
from ..models.safety_risk_level import SafetyRiskLevel
from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.safety_triggered_rule import SafetyTriggeredRule





T = TypeVar("T", bound="SafetyEvaluateResponse")



@_attrs_define
class SafetyEvaluateResponse:
    """ 
        Attributes:
            evaluation_id (UUID):
            risk_level (SafetyRiskLevel):
            requires_escalation (bool):
            recommended_action (SafetyEvaluateResponseRecommendedAction):
            triggered_rules (list[SafetyTriggeredRule]):
            safe_response_guidance (str): Deterministic non-diagnostic guidance string for the voice agent
            evaluated_by (SafetyEvaluateResponseEvaluatedBy):
     """

    evaluation_id: UUID
    risk_level: SafetyRiskLevel
    requires_escalation: bool
    recommended_action: SafetyEvaluateResponseRecommendedAction
    triggered_rules: list[SafetyTriggeredRule]
    safe_response_guidance: str
    evaluated_by: SafetyEvaluateResponseEvaluatedBy
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.safety_triggered_rule import SafetyTriggeredRule # noqa: PLC0415
        evaluation_id = str(self.evaluation_id)

        risk_level = self.risk_level.value

        requires_escalation = self.requires_escalation

        recommended_action = self.recommended_action.value

        triggered_rules = []
        for triggered_rules_item_data in self.triggered_rules:
            triggered_rules_item = triggered_rules_item_data.to_dict()
            triggered_rules.append(triggered_rules_item)



        safe_response_guidance = self.safe_response_guidance

        evaluated_by = self.evaluated_by.value


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "evaluation_id": evaluation_id,
            "risk_level": risk_level,
            "requires_escalation": requires_escalation,
            "recommended_action": recommended_action,
            "triggered_rules": triggered_rules,
            "safe_response_guidance": safe_response_guidance,
            "evaluated_by": evaluated_by,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.safety_triggered_rule import SafetyTriggeredRule # noqa: PLC0415
        d = dict(src_dict)
        evaluation_id = UUID(d.pop("evaluation_id"))




        risk_level = SafetyRiskLevel(d.pop("risk_level"))




        requires_escalation = d.pop("requires_escalation")

        recommended_action = SafetyEvaluateResponseRecommendedAction(d.pop("recommended_action"))




        triggered_rules = []
        _triggered_rules = d.pop("triggered_rules")
        for triggered_rules_item_data in (_triggered_rules):
            triggered_rules_item = SafetyTriggeredRule.from_dict(triggered_rules_item_data)



            triggered_rules.append(triggered_rules_item)


        safe_response_guidance = d.pop("safe_response_guidance")

        evaluated_by = SafetyEvaluateResponseEvaluatedBy(d.pop("evaluated_by"))




        safety_evaluate_response = cls(
            evaluation_id=evaluation_id,
            risk_level=risk_level,
            requires_escalation=requires_escalation,
            recommended_action=recommended_action,
            triggered_rules=triggered_rules,
            safe_response_guidance=safe_response_guidance,
            evaluated_by=evaluated_by,
        )


        safety_evaluate_response.additional_properties = d
        return safety_evaluate_response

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
