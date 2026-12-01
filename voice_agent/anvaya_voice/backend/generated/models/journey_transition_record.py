from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.journey_state import JourneyState
from ..models.journey_transition_record_actor_type import JourneyTransitionRecordActorType
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="JourneyTransitionRecord")



@_attrs_define
class JourneyTransitionRecord:
    """ 
        Attributes:
            transition_id (UUID):
            from_state (JourneyState):
            to_state (JourneyState):
            actor_type (JourneyTransitionRecordActorType):
            occurred_at (datetime.datetime):
            call_id (None | Unset | UUID):
            reason (None | str | Unset):
     """

    transition_id: UUID
    from_state: JourneyState
    to_state: JourneyState
    actor_type: JourneyTransitionRecordActorType
    occurred_at: datetime.datetime
    call_id: None | Unset | UUID = UNSET
    reason: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        transition_id = str(self.transition_id)

        from_state = self.from_state.value

        to_state = self.to_state.value

        actor_type = self.actor_type.value

        occurred_at = self.occurred_at.isoformat()

        call_id: None | str | Unset
        if isinstance(self.call_id, Unset):
            call_id = UNSET
        elif isinstance(self.call_id, UUID):
            call_id = str(self.call_id)
        else:
            call_id = self.call_id

        reason: None | str | Unset
        if isinstance(self.reason, Unset):
            reason = UNSET
        else:
            reason = self.reason


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "transition_id": transition_id,
            "from_state": from_state,
            "to_state": to_state,
            "actor_type": actor_type,
            "occurred_at": occurred_at,
        })
        if call_id is not UNSET:
            field_dict["call_id"] = call_id
        if reason is not UNSET:
            field_dict["reason"] = reason

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        transition_id = UUID(d.pop("transition_id"))




        from_state = JourneyState(d.pop("from_state"))




        to_state = JourneyState(d.pop("to_state"))




        actor_type = JourneyTransitionRecordActorType(d.pop("actor_type"))




        occurred_at = datetime.datetime.fromisoformat(d.pop("occurred_at"))




        def _parse_call_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                call_id_type_0 = UUID(data)



                return call_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        call_id = _parse_call_id(d.pop("call_id", UNSET))


        def _parse_reason(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        reason = _parse_reason(d.pop("reason", UNSET))


        journey_transition_record = cls(
            transition_id=transition_id,
            from_state=from_state,
            to_state=to_state,
            actor_type=actor_type,
            occurred_at=occurred_at,
            call_id=call_id,
            reason=reason,
        )


        journey_transition_record.additional_properties = d
        return journey_transition_record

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
