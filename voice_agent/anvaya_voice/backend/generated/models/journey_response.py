from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.journey_state import JourneyState
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime

if TYPE_CHECKING:
  from ..models.journey_response_checkpoint import JourneyResponseCheckpoint





T = TypeVar("T", bound="JourneyResponse")



@_attrs_define
class JourneyResponse:
    """ 
        Attributes:
            journey_id (UUID):
            hospital_id (UUID):
            current_state (JourneyState):
            allowed_next_states (list[JourneyState]):
            updated_at (datetime.datetime):
            branch_id (None | Unset | UUID):
            patient_id (None | Unset | UUID): Redacted (null) until session is verified
            active_call_id (None | Unset | UUID):
            previous_state (JourneyState | Unset):
            intent (None | str | Unset):  Example: BOOK_APPOINTMENT.
            checkpoint (JourneyResponseCheckpoint | Unset): Safe, non-PHI operational checkpoint (PHI omitted unless
                verified)
     """

    journey_id: UUID
    hospital_id: UUID
    current_state: JourneyState
    allowed_next_states: list[JourneyState]
    updated_at: datetime.datetime
    branch_id: None | Unset | UUID = UNSET
    patient_id: None | Unset | UUID = UNSET
    active_call_id: None | Unset | UUID = UNSET
    previous_state: JourneyState | Unset = UNSET
    intent: None | str | Unset = UNSET
    checkpoint: JourneyResponseCheckpoint | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.journey_response_checkpoint import JourneyResponseCheckpoint # noqa: PLC0415
        journey_id = str(self.journey_id)

        hospital_id = str(self.hospital_id)

        current_state = self.current_state.value

        allowed_next_states = []
        for allowed_next_states_item_data in self.allowed_next_states:
            allowed_next_states_item = allowed_next_states_item_data.value
            allowed_next_states.append(allowed_next_states_item)



        updated_at = self.updated_at.isoformat()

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

        active_call_id: None | str | Unset
        if isinstance(self.active_call_id, Unset):
            active_call_id = UNSET
        elif isinstance(self.active_call_id, UUID):
            active_call_id = str(self.active_call_id)
        else:
            active_call_id = self.active_call_id

        previous_state: str | Unset = UNSET
        if not isinstance(self.previous_state, Unset):
            previous_state = self.previous_state.value


        intent: None | str | Unset
        if isinstance(self.intent, Unset):
            intent = UNSET
        else:
            intent = self.intent

        checkpoint: dict[str, Any] | Unset = UNSET
        if not isinstance(self.checkpoint, Unset):
            checkpoint = self.checkpoint.to_dict()


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "journey_id": journey_id,
            "hospital_id": hospital_id,
            "current_state": current_state,
            "allowed_next_states": allowed_next_states,
            "updated_at": updated_at,
        })
        if branch_id is not UNSET:
            field_dict["branch_id"] = branch_id
        if patient_id is not UNSET:
            field_dict["patient_id"] = patient_id
        if active_call_id is not UNSET:
            field_dict["active_call_id"] = active_call_id
        if previous_state is not UNSET:
            field_dict["previous_state"] = previous_state
        if intent is not UNSET:
            field_dict["intent"] = intent
        if checkpoint is not UNSET:
            field_dict["checkpoint"] = checkpoint

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.journey_response_checkpoint import JourneyResponseCheckpoint # noqa: PLC0415
        d = dict(src_dict)
        journey_id = UUID(d.pop("journey_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        current_state = JourneyState(d.pop("current_state"))




        allowed_next_states = []
        _allowed_next_states = d.pop("allowed_next_states")
        for allowed_next_states_item_data in (_allowed_next_states):
            allowed_next_states_item = JourneyState(allowed_next_states_item_data)



            allowed_next_states.append(allowed_next_states_item)


        updated_at = datetime.datetime.fromisoformat(d.pop("updated_at"))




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


        def _parse_active_call_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                active_call_id_type_0 = UUID(data)



                return active_call_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        active_call_id = _parse_active_call_id(d.pop("active_call_id", UNSET))


        _previous_state = d.pop("previous_state", UNSET)
        previous_state: JourneyState | Unset
        if isinstance(_previous_state,  Unset):
            previous_state = UNSET
        else:
            previous_state = JourneyState(_previous_state)




        def _parse_intent(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        intent = _parse_intent(d.pop("intent", UNSET))


        _checkpoint = d.pop("checkpoint", UNSET)
        checkpoint: JourneyResponseCheckpoint | Unset
        if isinstance(_checkpoint,  Unset):
            checkpoint = UNSET
        else:
            checkpoint = JourneyResponseCheckpoint.from_dict(_checkpoint)




        journey_response = cls(
            journey_id=journey_id,
            hospital_id=hospital_id,
            current_state=current_state,
            allowed_next_states=allowed_next_states,
            updated_at=updated_at,
            branch_id=branch_id,
            patient_id=patient_id,
            active_call_id=active_call_id,
            previous_state=previous_state,
            intent=intent,
            checkpoint=checkpoint,
        )


        journey_response.additional_properties = d
        return journey_response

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
