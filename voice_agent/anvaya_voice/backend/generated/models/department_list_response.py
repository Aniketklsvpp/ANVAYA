from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.department_summary import DepartmentSummary





T = TypeVar("T", bound="DepartmentListResponse")



@_attrs_define
class DepartmentListResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            departments (list[DepartmentSummary]):
     """

    hospital_id: UUID
    departments: list[DepartmentSummary]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.department_summary import DepartmentSummary # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        departments = []
        for departments_item_data in self.departments:
            departments_item = departments_item_data.to_dict()
            departments.append(departments_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "departments": departments,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.department_summary import DepartmentSummary # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        departments = []
        _departments = d.pop("departments")
        for departments_item_data in (_departments):
            departments_item = DepartmentSummary.from_dict(departments_item_data)



            departments.append(departments_item)


        department_list_response = cls(
            hospital_id=hospital_id,
            departments=departments,
        )


        department_list_response.additional_properties = d
        return department_list_response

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
