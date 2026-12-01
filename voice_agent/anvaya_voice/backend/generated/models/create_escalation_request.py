from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.create_escalation_request_reason_code import CreateEscalationRequestReasonCode
from ..models.safety_risk_level import SafetyRiskLevel
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID






T = TypeVar("T", bound="CreateEscalationRequest")



@_attrs_define
class CreateEscalationRequest:
    """ 
        Attributes:
            call_id (UUID):
            journey_id (UUID):
            is_patient_verified (bool): Explicit verification status at time of escalation
            reason_code (CreateEscalationRequestReasonCode):
            severity (SafetyRiskLevel):
            summary (str):
            recommended_next_action (str):
            patient_id (None | Unset | UUID):
            safety_evaluation_id (None | Unset | UUID):
            transcript_excerpt (str | Unset):
            language (str | Unset):  Default: 'en'.
     """

    call_id: UUID
    journey_id: UUID
    is_patient_verified: bool
    reason_code: CreateEscalationRequestReasonCode
    severity: SafetyRiskLevel
    summary: str
    recommended_next_action: str
    patient_id: None | Unset | UUID = UNSET
    safety_evaluation_id: None | Unset | UUID = UNSET
    transcript_excerpt: str | Unset = UNSET
    language: str | Unset = 'en'
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        journey_id = str(self.journey_id)

        is_patient_verified = self.is_patient_verified

        reason_code = self.reason_code.value

        severity = self.severity.value

        summary = self.summary

        recommended_next_action = self.recommended_next_action

        patient_id: None | str | Unset
        if isinstance(self.patient_id, Unset):
            patient_id = UNSET
        elif isinstance(self.patient_id, UUID):
            patient_id = str(self.patient_id)
        else:
            patient_id = self.patient_id

        safety_evaluation_id: None | str | Unset
        if isinstance(self.safety_evaluation_id, Unset):
            safety_evaluation_id = UNSET
        elif isinstance(self.safety_evaluation_id, UUID):
            safety_evaluation_id = str(self.safety_evaluation_id)
        else:
            safety_evaluation_id = self.safety_evaluation_id

        transcript_excerpt = self.transcript_excerpt

        language = self.language


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "journey_id": journey_id,
            "is_patient_verified": is_patient_verified,
            "reason_code": reason_code,
            "severity": severity,
            "summary": summary,
            "recommended_next_action": recommended_next_action,
        })
        if patient_id is not UNSET:
            field_dict["patient_id"] = patient_id
        if safety_evaluation_id is not UNSET:
            field_dict["safety_evaluation_id"] = safety_evaluation_id
        if transcript_excerpt is not UNSET:
            field_dict["transcript_excerpt"] = transcript_excerpt
        if language is not UNSET:
            field_dict["language"] = language

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        journey_id = UUID(d.pop("journey_id"))




        is_patient_verified = d.pop("is_patient_verified")

        reason_code = CreateEscalationRequestReasonCode(d.pop("reason_code"))




        severity = SafetyRiskLevel(d.pop("severity"))




        summary = d.pop("summary")

        recommended_next_action = d.pop("recommended_next_action")

        def _parse_patient_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                patient_id_type_0 = UUID(data)



                return patient_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        patient_id = _parse_patient_id(d.pop("patient_id", UNSET))


        def _parse_safety_evaluation_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                safety_evaluation_id_type_0 = UUID(data)



                return safety_evaluation_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        safety_evaluation_id = _parse_safety_evaluation_id(d.pop("safety_evaluation_id", UNSET))


        transcript_excerpt = d.pop("transcript_excerpt", UNSET)

        language = d.pop("language", UNSET)

        create_escalation_request = cls(
            call_id=call_id,
            journey_id=journey_id,
            is_patient_verified=is_patient_verified,
            reason_code=reason_code,
            severity=severity,
            summary=summary,
            recommended_next_action=recommended_next_action,
            patient_id=patient_id,
            safety_evaluation_id=safety_evaluation_id,
            transcript_excerpt=transcript_excerpt,
            language=language,
        )


        create_escalation_request.additional_properties = d
        return create_escalation_request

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
