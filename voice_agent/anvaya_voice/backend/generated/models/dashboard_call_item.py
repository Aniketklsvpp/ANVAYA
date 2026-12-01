from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.call_status import CallStatus
from ..models.journey_state import JourneyState
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="DashboardCallItem")



@_attrs_define
class DashboardCallItem:
    """ 
        Attributes:
            call_id (UUID):
            status (CallStatus):
            journey_id (UUID):
            journey_state (JourneyState):
            is_patient_verified (bool):
            has_open_escalation (bool):
            started_at (datetime.datetime):
            branch_id (None | Unset | UUID):
            intent (None | str | Unset):
            language (str | Unset):
            ended_at (datetime.datetime | None | Unset):
     """

    call_id: UUID
    status: CallStatus
    journey_id: UUID
    journey_state: JourneyState
    is_patient_verified: bool
    has_open_escalation: bool
    started_at: datetime.datetime
    branch_id: None | Unset | UUID = UNSET
    intent: None | str | Unset = UNSET
    language: str | Unset = UNSET
    ended_at: datetime.datetime | None | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        status = self.status.value

        journey_id = str(self.journey_id)

        journey_state = self.journey_state.value

        is_patient_verified = self.is_patient_verified

        has_open_escalation = self.has_open_escalation

        started_at = self.started_at.isoformat()

        branch_id: None | str | Unset
        if isinstance(self.branch_id, Unset):
            branch_id = UNSET
        elif isinstance(self.branch_id, UUID):
            branch_id = str(self.branch_id)
        else:
            branch_id = self.branch_id

        intent: None | str | Unset
        if isinstance(self.intent, Unset):
            intent = UNSET
        else:
            intent = self.intent

        language = self.language

        ended_at: None | str | Unset
        if isinstance(self.ended_at, Unset):
            ended_at = UNSET
        elif isinstance(self.ended_at, datetime.datetime):
            ended_at = self.ended_at.isoformat()
        else:
            ended_at = self.ended_at


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "status": status,
            "journey_id": journey_id,
            "journey_state": journey_state,
            "is_patient_verified": is_patient_verified,
            "has_open_escalation": has_open_escalation,
            "started_at": started_at,
        })
        if branch_id is not UNSET:
            field_dict["branch_id"] = branch_id
        if intent is not UNSET:
            field_dict["intent"] = intent
        if language is not UNSET:
            field_dict["language"] = language
        if ended_at is not UNSET:
            field_dict["ended_at"] = ended_at

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        status = CallStatus(d.pop("status"))




        journey_id = UUID(d.pop("journey_id"))




        journey_state = JourneyState(d.pop("journey_state"))




        is_patient_verified = d.pop("is_patient_verified")

        has_open_escalation = d.pop("has_open_escalation")

        started_at = datetime.datetime.fromisoformat(d.pop("started_at"))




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


        def _parse_intent(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        intent = _parse_intent(d.pop("intent", UNSET))


        language = d.pop("language", UNSET)

        def _parse_ended_at(data: object) -> datetime.datetime | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                ended_at_type_0 = datetime.datetime.fromisoformat(data)



                return ended_at_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(datetime.datetime | None | Unset, data)

        ended_at = _parse_ended_at(d.pop("ended_at", UNSET))


        dashboard_call_item = cls(
            call_id=call_id,
            status=status,
            journey_id=journey_id,
            journey_state=journey_state,
            is_patient_verified=is_patient_verified,
            has_open_escalation=has_open_escalation,
            started_at=started_at,
            branch_id=branch_id,
            intent=intent,
            language=language,
            ended_at=ended_at,
        )


        dashboard_call_item.additional_properties = d
        return dashboard_call_item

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
