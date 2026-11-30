from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from typing import cast
from uuid import UUID






T = TypeVar("T", bound="BranchSummary")



@_attrs_define
class BranchSummary:
    """ 
        Attributes:
            branch_id (UUID):
            hospital_id (UUID):
            name (str):  Example: Bannerghatta Road Campus.
            code (str):  Example: BLR-BGR.
            timezone (str):  Example: Asia/Kolkata.
            is_active (bool):
            address (str | Unset):
            phone (str | Unset):
            supported_languages (list[str] | Unset):  Example: ['en', 'hi', 'kn'].
     """

    branch_id: UUID
    hospital_id: UUID
    name: str
    code: str
    timezone: str
    is_active: bool
    address: str | Unset = UNSET
    phone: str | Unset = UNSET
    supported_languages: list[str] | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        branch_id = str(self.branch_id)

        hospital_id = str(self.hospital_id)

        name = self.name

        code = self.code

        timezone = self.timezone

        is_active = self.is_active

        address = self.address

        phone = self.phone

        supported_languages: list[str] | Unset = UNSET
        if not isinstance(self.supported_languages, Unset):
            supported_languages = self.supported_languages




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "branch_id": branch_id,
            "hospital_id": hospital_id,
            "name": name,
            "code": code,
            "timezone": timezone,
            "is_active": is_active,
        })
        if address is not UNSET:
            field_dict["address"] = address
        if phone is not UNSET:
            field_dict["phone"] = phone
        if supported_languages is not UNSET:
            field_dict["supported_languages"] = supported_languages

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        branch_id = UUID(d.pop("branch_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        name = d.pop("name")

        code = d.pop("code")

        timezone = d.pop("timezone")

        is_active = d.pop("is_active")

        address = d.pop("address", UNSET)

        phone = d.pop("phone", UNSET)

        supported_languages = cast(list[str], d.pop("supported_languages", UNSET))


        branch_summary = cls(
            branch_id=branch_id,
            hospital_id=hospital_id,
            name=name,
            code=code,
            timezone=timezone,
            is_active=is_active,
            address=address,
            phone=phone,
            supported_languages=supported_languages,
        )


        branch_summary.additional_properties = d
        return branch_summary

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
