from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.consultation_type import ConsultationType
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="BookAppointmentRequest")



@_attrs_define
class BookAppointmentRequest:
    """ 
        Attributes:
            call_id (UUID):
            journey_id (UUID):
            patient_id (UUID):
            slot_id (UUID):
            consultation_type (ConsultationType):
            explicit_confirmation (bool): Must be true; backend rejects false with 422 CONFIRMATION_REQUIRED
            visit_reason (str | Unset):
            confirmation_timestamp (datetime.datetime | Unset):
     """

    call_id: UUID
    journey_id: UUID
    patient_id: UUID
    slot_id: UUID
    consultation_type: ConsultationType
    explicit_confirmation: bool
    visit_reason: str | Unset = UNSET
    confirmation_timestamp: datetime.datetime | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        journey_id = str(self.journey_id)

        patient_id = str(self.patient_id)

        slot_id = str(self.slot_id)

        consultation_type = self.consultation_type.value

        explicit_confirmation = self.explicit_confirmation

        visit_reason = self.visit_reason

        confirmation_timestamp: str | Unset = UNSET
        if not isinstance(self.confirmation_timestamp, Unset):
            confirmation_timestamp = self.confirmation_timestamp.isoformat()


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "journey_id": journey_id,
            "patient_id": patient_id,
            "slot_id": slot_id,
            "consultation_type": consultation_type,
            "explicit_confirmation": explicit_confirmation,
        })
        if visit_reason is not UNSET:
            field_dict["visit_reason"] = visit_reason
        if confirmation_timestamp is not UNSET:
            field_dict["confirmation_timestamp"] = confirmation_timestamp

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        journey_id = UUID(d.pop("journey_id"))




        patient_id = UUID(d.pop("patient_id"))




        slot_id = UUID(d.pop("slot_id"))




        consultation_type = ConsultationType(d.pop("consultation_type"))




        explicit_confirmation = d.pop("explicit_confirmation")

        visit_reason = d.pop("visit_reason", UNSET)

        _confirmation_timestamp = d.pop("confirmation_timestamp", UNSET)
        confirmation_timestamp: datetime.datetime | Unset
        if isinstance(_confirmation_timestamp,  Unset):
            confirmation_timestamp = UNSET
        else:
            confirmation_timestamp = datetime.datetime.fromisoformat(_confirmation_timestamp)




        book_appointment_request = cls(
            call_id=call_id,
            journey_id=journey_id,
            patient_id=patient_id,
            slot_id=slot_id,
            consultation_type=consultation_type,
            explicit_confirmation=explicit_confirmation,
            visit_reason=visit_reason,
            confirmation_timestamp=confirmation_timestamp,
        )


        book_appointment_request.additional_properties = d
        return book_appointment_request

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
