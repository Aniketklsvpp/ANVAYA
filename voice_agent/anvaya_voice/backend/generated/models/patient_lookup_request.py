from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from uuid import UUID






T = TypeVar("T", bound="PatientLookupRequest")



@_attrs_define
class PatientLookupRequest:
    """ 
        Attributes:
            call_id (UUID):
            phone_number (str | Unset):  Example: +919876543210.
            mrn (str | Unset): Hospital Medical Record Number Example: MRN-2026-00412.
            email (str | Unset):
     """

    call_id: UUID
    phone_number: str | Unset = UNSET
    mrn: str | Unset = UNSET
    email: str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        phone_number = self.phone_number

        mrn = self.mrn

        email = self.email


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
        })
        if phone_number is not UNSET:
            field_dict["phone_number"] = phone_number
        if mrn is not UNSET:
            field_dict["mrn"] = mrn
        if email is not UNSET:
            field_dict["email"] = email

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        phone_number = d.pop("phone_number", UNSET)

        mrn = d.pop("mrn", UNSET)

        email = d.pop("email", UNSET)

        patient_lookup_request = cls(
            call_id=call_id,
            phone_number=phone_number,
            mrn=mrn,
            email=email,
        )


        patient_lookup_request.additional_properties = d
        return patient_lookup_request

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
