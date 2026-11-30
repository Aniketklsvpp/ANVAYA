from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from typing import cast
from uuid import UUID






T = TypeVar("T", bound="DepartmentSummary")



@_attrs_define
class DepartmentSummary:
    """ 
        Attributes:
            department_id (UUID):
            hospital_id (UUID):
            name (str):  Example: Cardiology.
            code (str):  Example: CARD.
            branch_id (None | Unset | UUID):
            description (str | Unset):
            floor_location (str | Unset):
     """

    department_id: UUID
    hospital_id: UUID
    name: str
    code: str
    branch_id: None | Unset | UUID = UNSET
    description: str | Unset = UNSET
    floor_location: str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        department_id = str(self.department_id)

        hospital_id = str(self.hospital_id)

        name = self.name

        code = self.code

        branch_id: None | str | Unset
        if isinstance(self.branch_id, Unset):
            branch_id = UNSET
        elif isinstance(self.branch_id, UUID):
            branch_id = str(self.branch_id)
        else:
            branch_id = self.branch_id

        description = self.description

        floor_location = self.floor_location


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "department_id": department_id,
            "hospital_id": hospital_id,
            "name": name,
            "code": code,
        })
        if branch_id is not UNSET:
            field_dict["branch_id"] = branch_id
        if description is not UNSET:
            field_dict["description"] = description
        if floor_location is not UNSET:
            field_dict["floor_location"] = floor_location

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        department_id = UUID(d.pop("department_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        name = d.pop("name")

        code = d.pop("code")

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


        description = d.pop("description", UNSET)

        floor_location = d.pop("floor_location", UNSET)

        department_summary = cls(
            department_id=department_id,
            hospital_id=hospital_id,
            name=name,
            code=code,
            branch_id=branch_id,
            description=description,
            floor_location=floor_location,
        )


        department_summary.additional_properties = d
        return department_summary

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
