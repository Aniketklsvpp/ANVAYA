from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.resolve_escalation_request_action import ResolveEscalationRequestAction
from ..models.resolve_escalation_request_resume_journey_state import ResolveEscalationRequestResumeJourneyState
from ..types import UNSET, Unset






T = TypeVar("T", bound="ResolveEscalationRequest")



@_attrs_define
class ResolveEscalationRequest:
    """ 
        Attributes:
            action (ResolveEscalationRequestAction):
            staff_id (str):
            resolution_notes (str | Unset):
            resume_journey_state (ResolveEscalationRequestResumeJourneyState | Unset):
     """

    action: ResolveEscalationRequestAction
    staff_id: str
    resolution_notes: str | Unset = UNSET
    resume_journey_state: ResolveEscalationRequestResumeJourneyState | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        action = self.action.value

        staff_id = self.staff_id

        resolution_notes = self.resolution_notes

        resume_journey_state: str | Unset = UNSET
        if not isinstance(self.resume_journey_state, Unset):
            resume_journey_state = self.resume_journey_state.value



        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "action": action,
            "staff_id": staff_id,
        })
        if resolution_notes is not UNSET:
            field_dict["resolution_notes"] = resolution_notes
        if resume_journey_state is not UNSET:
            field_dict["resume_journey_state"] = resume_journey_state

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        action = ResolveEscalationRequestAction(d.pop("action"))




        staff_id = d.pop("staff_id")

        resolution_notes = d.pop("resolution_notes", UNSET)

        _resume_journey_state = d.pop("resume_journey_state", UNSET)
        resume_journey_state: ResolveEscalationRequestResumeJourneyState | Unset
        if isinstance(_resume_journey_state,  Unset):
            resume_journey_state = UNSET
        else:
            resume_journey_state = ResolveEscalationRequestResumeJourneyState(_resume_journey_state)




        resolve_escalation_request = cls(
            action=action,
            staff_id=staff_id,
            resolution_notes=resolution_notes,
            resume_journey_state=resume_journey_state,
        )


        resolve_escalation_request.additional_properties = d
        return resolve_escalation_request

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
