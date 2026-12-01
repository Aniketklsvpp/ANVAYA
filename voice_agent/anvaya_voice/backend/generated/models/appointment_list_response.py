from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.appointment_response import AppointmentResponse





T = TypeVar("T", bound="AppointmentListResponse")



@_attrs_define
class AppointmentListResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            patient_id (UUID):
            appointments (list[AppointmentResponse]):
     """

    hospital_id: UUID
    patient_id: UUID
    appointments: list[AppointmentResponse]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.appointment_response import AppointmentResponse # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        patient_id = str(self.patient_id)

        appointments = []
        for appointments_item_data in self.appointments:
            appointments_item = appointments_item_data.to_dict()
            appointments.append(appointments_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "patient_id": patient_id,
            "appointments": appointments,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.appointment_response import AppointmentResponse # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        patient_id = UUID(d.pop("patient_id"))




        appointments = []
        _appointments = d.pop("appointments")
        for appointments_item_data in (_appointments):
            appointments_item = AppointmentResponse.from_dict(appointments_item_data)



            appointments.append(appointments_item)


        appointment_list_response = cls(
            hospital_id=hospital_id,
            patient_id=patient_id,
            appointments=appointments,
        )


        appointment_list_response.additional_properties = d
        return appointment_list_response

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
