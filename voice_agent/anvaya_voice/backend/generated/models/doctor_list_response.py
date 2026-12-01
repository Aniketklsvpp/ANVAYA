from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.doctor_summary import DoctorSummary





T = TypeVar("T", bound="DoctorListResponse")



@_attrs_define
class DoctorListResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            doctors (list[DoctorSummary]):
     """

    hospital_id: UUID
    doctors: list[DoctorSummary]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.doctor_summary import DoctorSummary # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        doctors = []
        for doctors_item_data in self.doctors:
            doctors_item = doctors_item_data.to_dict()
            doctors.append(doctors_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "doctors": doctors,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.doctor_summary import DoctorSummary # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        doctors = []
        _doctors = d.pop("doctors")
        for doctors_item_data in (_doctors):
            doctors_item = DoctorSummary.from_dict(doctors_item_data)



            doctors.append(doctors_item)


        doctor_list_response = cls(
            hospital_id=hospital_id,
            doctors=doctors,
        )


        doctor_list_response.additional_properties = d
        return doctor_list_response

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
