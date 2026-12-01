from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from uuid import UUID






T = TypeVar("T", bound="RescheduleAppointmentRequest")



@_attrs_define
class RescheduleAppointmentRequest:
    """ 
        Attributes:
            call_id (UUID):
            journey_id (UUID):
            new_slot_id (UUID):
            explicit_confirmation (bool):
            reason (str | Unset):
     """

    call_id: UUID
    journey_id: UUID
    new_slot_id: UUID
    explicit_confirmation: bool
    reason: str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        journey_id = str(self.journey_id)

        new_slot_id = str(self.new_slot_id)

        explicit_confirmation = self.explicit_confirmation

        reason = self.reason


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "journey_id": journey_id,
            "new_slot_id": new_slot_id,
            "explicit_confirmation": explicit_confirmation,
        })
        if reason is not UNSET:
            field_dict["reason"] = reason

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        journey_id = UUID(d.pop("journey_id"))




        new_slot_id = UUID(d.pop("new_slot_id"))




        explicit_confirmation = d.pop("explicit_confirmation")

        reason = d.pop("reason", UNSET)

        reschedule_appointment_request = cls(
            call_id=call_id,
            journey_id=journey_id,
            new_slot_id=new_slot_id,
            explicit_confirmation=explicit_confirmation,
            reason=reason,
        )


        reschedule_appointment_request.additional_properties = d
        return reschedule_appointment_request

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
