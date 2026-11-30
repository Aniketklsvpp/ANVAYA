from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.register_patient_request_gender import RegisterPatientRequestGender
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="RegisterPatientRequest")



@_attrs_define
class RegisterPatientRequest:
    """ 
        Attributes:
            call_id (UUID):
            full_name (str):
            date_of_birth (datetime.date):
            gender (RegisterPatientRequestGender):
            phone_number (str):
            consent_recorded (bool): Must be true confirming caller consented to registration
            email (str | Unset):
            preferred_language (str | Unset):  Default: 'en'.
     """

    call_id: UUID
    full_name: str
    date_of_birth: datetime.date
    gender: RegisterPatientRequestGender
    phone_number: str
    consent_recorded: bool
    email: str | Unset = UNSET
    preferred_language: str | Unset = 'en'
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        full_name = self.full_name

        date_of_birth = self.date_of_birth.isoformat()

        gender = self.gender.value

        phone_number = self.phone_number

        consent_recorded = self.consent_recorded

        email = self.email

        preferred_language = self.preferred_language


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "full_name": full_name,
            "date_of_birth": date_of_birth,
            "gender": gender,
            "phone_number": phone_number,
            "consent_recorded": consent_recorded,
        })
        if email is not UNSET:
            field_dict["email"] = email
        if preferred_language is not UNSET:
            field_dict["preferred_language"] = preferred_language

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        full_name = d.pop("full_name")

        date_of_birth = datetime.date.fromisoformat(d.pop("date_of_birth"))




        gender = RegisterPatientRequestGender(d.pop("gender"))




        phone_number = d.pop("phone_number")

        consent_recorded = d.pop("consent_recorded")

        email = d.pop("email", UNSET)

        preferred_language = d.pop("preferred_language", UNSET)

        register_patient_request = cls(
            call_id=call_id,
            full_name=full_name,
            date_of_birth=date_of_birth,
            gender=gender,
            phone_number=phone_number,
            consent_recorded=consent_recorded,
            email=email,
            preferred_language=preferred_language,
        )


        register_patient_request.additional_properties = d
        return register_patient_request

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
