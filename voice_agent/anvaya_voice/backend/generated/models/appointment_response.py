from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.appointment_response_status import AppointmentResponseStatus
from ..models.consultation_type import ConsultationType
from ..models.journey_state import JourneyState
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="AppointmentResponse")



@_attrs_define
class AppointmentResponse:
    """ 
        Attributes:
            appointment_id (UUID):
            booking_reference (str):  Example: ANV-2026-88421.
            hospital_id (UUID):
            branch_id (UUID):
            patient_id (UUID):
            doctor_id (UUID):
            doctor_name (str):
            department_name (str):
            slot_id (UUID):
            start_time (datetime.datetime):
            end_time (datetime.datetime):
            status (AppointmentResponseStatus):
            journey_state (JourneyState):
            consultation_type (ConsultationType | Unset):
            preparation_required (bool | Unset):
            preparation_instructions (list[str] | Unset):
     """

    appointment_id: UUID
    booking_reference: str
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    doctor_id: UUID
    doctor_name: str
    department_name: str
    slot_id: UUID
    start_time: datetime.datetime
    end_time: datetime.datetime
    status: AppointmentResponseStatus
    journey_state: JourneyState
    consultation_type: ConsultationType | Unset = UNSET
    preparation_required: bool | Unset = UNSET
    preparation_instructions: list[str] | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        appointment_id = str(self.appointment_id)

        booking_reference = self.booking_reference

        hospital_id = str(self.hospital_id)

        branch_id = str(self.branch_id)

        patient_id = str(self.patient_id)

        doctor_id = str(self.doctor_id)

        doctor_name = self.doctor_name

        department_name = self.department_name

        slot_id = str(self.slot_id)

        start_time = self.start_time.isoformat()

        end_time = self.end_time.isoformat()

        status = self.status.value

        journey_state = self.journey_state.value

        consultation_type: str | Unset = UNSET
        if not isinstance(self.consultation_type, Unset):
            consultation_type = self.consultation_type.value


        preparation_required = self.preparation_required

        preparation_instructions: list[str] | Unset = UNSET
        if not isinstance(self.preparation_instructions, Unset):
            preparation_instructions = self.preparation_instructions




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "appointment_id": appointment_id,
            "booking_reference": booking_reference,
            "hospital_id": hospital_id,
            "branch_id": branch_id,
            "patient_id": patient_id,
            "doctor_id": doctor_id,
            "doctor_name": doctor_name,
            "department_name": department_name,
            "slot_id": slot_id,
            "start_time": start_time,
            "end_time": end_time,
            "status": status,
            "journey_state": journey_state,
        })
        if consultation_type is not UNSET:
            field_dict["consultation_type"] = consultation_type
        if preparation_required is not UNSET:
            field_dict["preparation_required"] = preparation_required
        if preparation_instructions is not UNSET:
            field_dict["preparation_instructions"] = preparation_instructions

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        appointment_id = UUID(d.pop("appointment_id"))




        booking_reference = d.pop("booking_reference")

        hospital_id = UUID(d.pop("hospital_id"))




        branch_id = UUID(d.pop("branch_id"))




        patient_id = UUID(d.pop("patient_id"))




        doctor_id = UUID(d.pop("doctor_id"))




        doctor_name = d.pop("doctor_name")

        department_name = d.pop("department_name")

        slot_id = UUID(d.pop("slot_id"))




        start_time = datetime.datetime.fromisoformat(d.pop("start_time"))




        end_time = datetime.datetime.fromisoformat(d.pop("end_time"))




        status = AppointmentResponseStatus(d.pop("status"))




        journey_state = JourneyState(d.pop("journey_state"))




        _consultation_type = d.pop("consultation_type", UNSET)
        consultation_type: ConsultationType | Unset
        if isinstance(_consultation_type,  Unset):
            consultation_type = UNSET
        else:
            consultation_type = ConsultationType(_consultation_type)




        preparation_required = d.pop("preparation_required", UNSET)

        preparation_instructions = cast(list[str], d.pop("preparation_instructions", UNSET))


        appointment_response = cls(
            appointment_id=appointment_id,
            booking_reference=booking_reference,
            hospital_id=hospital_id,
            branch_id=branch_id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            doctor_name=doctor_name,
            department_name=department_name,
            slot_id=slot_id,
            start_time=start_time,
            end_time=end_time,
            status=status,
            journey_state=journey_state,
            consultation_type=consultation_type,
            preparation_required=preparation_required,
            preparation_instructions=preparation_instructions,
        )


        appointment_response.additional_properties = d
        return appointment_response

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
