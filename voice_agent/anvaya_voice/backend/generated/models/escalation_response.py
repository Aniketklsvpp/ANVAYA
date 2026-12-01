from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.escalation_status import EscalationStatus
from ..models.safety_risk_level import SafetyRiskLevel
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="EscalationResponse")



@_attrs_define
class EscalationResponse:
    """ 
        Attributes:
            escalation_id (UUID):
            hospital_id (UUID):
            call_id (UUID):
            journey_id (UUID):
            is_patient_verified (bool):
            status (EscalationStatus):
            reason_code (str):
            severity (SafetyRiskLevel):
            summary (str):
            recommended_next_action (str):
            created_at (datetime.datetime):
            branch_id (None | Unset | UUID):
            patient_id (None | Unset | UUID):
            transcript_excerpt (None | str | Unset):
            assigned_staff_id (None | str | Unset):
            resolution_notes (None | str | Unset):
            resolved_at (datetime.datetime | None | Unset):
     """

    escalation_id: UUID
    hospital_id: UUID
    call_id: UUID
    journey_id: UUID
    is_patient_verified: bool
    status: EscalationStatus
    reason_code: str
    severity: SafetyRiskLevel
    summary: str
    recommended_next_action: str
    created_at: datetime.datetime
    branch_id: None | Unset | UUID = UNSET
    patient_id: None | Unset | UUID = UNSET
    transcript_excerpt: None | str | Unset = UNSET
    assigned_staff_id: None | str | Unset = UNSET
    resolution_notes: None | str | Unset = UNSET
    resolved_at: datetime.datetime | None | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        escalation_id = str(self.escalation_id)

        hospital_id = str(self.hospital_id)

        call_id = str(self.call_id)

        journey_id = str(self.journey_id)

        is_patient_verified = self.is_patient_verified

        status = self.status.value

        reason_code = self.reason_code

        severity = self.severity.value

        summary = self.summary

        recommended_next_action = self.recommended_next_action

        created_at = self.created_at.isoformat()

        branch_id: None | str | Unset
        if isinstance(self.branch_id, Unset):
            branch_id = UNSET
        elif isinstance(self.branch_id, UUID):
            branch_id = str(self.branch_id)
        else:
            branch_id = self.branch_id

        patient_id: None | str | Unset
        if isinstance(self.patient_id, Unset):
            patient_id = UNSET
        elif isinstance(self.patient_id, UUID):
            patient_id = str(self.patient_id)
        else:
            patient_id = self.patient_id

        transcript_excerpt: None | str | Unset
        if isinstance(self.transcript_excerpt, Unset):
            transcript_excerpt = UNSET
        else:
            transcript_excerpt = self.transcript_excerpt

        assigned_staff_id: None | str | Unset
        if isinstance(self.assigned_staff_id, Unset):
            assigned_staff_id = UNSET
        else:
            assigned_staff_id = self.assigned_staff_id

        resolution_notes: None | str | Unset
        if isinstance(self.resolution_notes, Unset):
            resolution_notes = UNSET
        else:
            resolution_notes = self.resolution_notes

        resolved_at: None | str | Unset
        if isinstance(self.resolved_at, Unset):
            resolved_at = UNSET
        elif isinstance(self.resolved_at, datetime.datetime):
            resolved_at = self.resolved_at.isoformat()
        else:
            resolved_at = self.resolved_at


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "escalation_id": escalation_id,
            "hospital_id": hospital_id,
            "call_id": call_id,
            "journey_id": journey_id,
            "is_patient_verified": is_patient_verified,
            "status": status,
            "reason_code": reason_code,
            "severity": severity,
            "summary": summary,
            "recommended_next_action": recommended_next_action,
            "created_at": created_at,
        })
        if branch_id is not UNSET:
            field_dict["branch_id"] = branch_id
        if patient_id is not UNSET:
            field_dict["patient_id"] = patient_id
        if transcript_excerpt is not UNSET:
            field_dict["transcript_excerpt"] = transcript_excerpt
        if assigned_staff_id is not UNSET:
            field_dict["assigned_staff_id"] = assigned_staff_id
        if resolution_notes is not UNSET:
            field_dict["resolution_notes"] = resolution_notes
        if resolved_at is not UNSET:
            field_dict["resolved_at"] = resolved_at

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        escalation_id = UUID(d.pop("escalation_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        call_id = UUID(d.pop("call_id"))




        journey_id = UUID(d.pop("journey_id"))




        is_patient_verified = d.pop("is_patient_verified")

        status = EscalationStatus(d.pop("status"))




        reason_code = d.pop("reason_code")

        severity = SafetyRiskLevel(d.pop("severity"))




        summary = d.pop("summary")

        recommended_next_action = d.pop("recommended_next_action")

        created_at = datetime.datetime.fromisoformat(d.pop("created_at"))




        def _parse_branch_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                branch_id_type_0 = UUID(data)



                return branch_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        branch_id = _parse_branch_id(d.pop("branch_id", UNSET))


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


        def _parse_transcript_excerpt(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        transcript_excerpt = _parse_transcript_excerpt(d.pop("transcript_excerpt", UNSET))


        def _parse_assigned_staff_id(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        assigned_staff_id = _parse_assigned_staff_id(d.pop("assigned_staff_id", UNSET))


        def _parse_resolution_notes(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        resolution_notes = _parse_resolution_notes(d.pop("resolution_notes", UNSET))


        def _parse_resolved_at(data: object) -> datetime.datetime | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                resolved_at_type_0 = datetime.datetime.fromisoformat(data)



                return resolved_at_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(datetime.datetime | None | Unset, data)

        resolved_at = _parse_resolved_at(d.pop("resolved_at", UNSET))


        escalation_response = cls(
            escalation_id=escalation_id,
            hospital_id=hospital_id,
            call_id=call_id,
            journey_id=journey_id,
            is_patient_verified=is_patient_verified,
            status=status,
            reason_code=reason_code,
            severity=severity,
            summary=summary,
            recommended_next_action=recommended_next_action,
            created_at=created_at,
            branch_id=branch_id,
            patient_id=patient_id,
            transcript_excerpt=transcript_excerpt,
            assigned_staff_id=assigned_staff_id,
            resolution_notes=resolution_notes,
            resolved_at=resolved_at,
        )


        escalation_response.additional_properties = d
        return escalation_response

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
