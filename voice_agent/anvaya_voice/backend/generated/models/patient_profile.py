from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.patient_profile_gender import PatientProfileGender
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="PatientProfile")



@_attrs_define
class PatientProfile:
    """ 
        Attributes:
            patient_id (UUID):
            hospital_id (UUID):
            mrn (str):
            full_name (str):
            phone_number (str):
            preferred_language (str):
            date_of_birth (datetime.date | Unset):
            gender (PatientProfileGender | Unset):
            email (None | str | Unset):
     """

    patient_id: UUID
    hospital_id: UUID
    mrn: str
    full_name: str
    phone_number: str
    preferred_language: str
    date_of_birth: datetime.date | Unset = UNSET
    gender: PatientProfileGender | Unset = UNSET
    email: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        patient_id = str(self.patient_id)

        hospital_id = str(self.hospital_id)

        mrn = self.mrn

        full_name = self.full_name

        phone_number = self.phone_number

        preferred_language = self.preferred_language

        date_of_birth: str | Unset = UNSET
        if not isinstance(self.date_of_birth, Unset):
            date_of_birth = self.date_of_birth.isoformat()

        gender: str | Unset = UNSET
        if not isinstance(self.gender, Unset):
            gender = self.gender.value


        email: None | str | Unset
        if isinstance(self.email, Unset):
            email = UNSET
        else:
            email = self.email


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "patient_id": patient_id,
            "hospital_id": hospital_id,
            "mrn": mrn,
            "full_name": full_name,
            "phone_number": phone_number,
            "preferred_language": preferred_language,
        })
        if date_of_birth is not UNSET:
            field_dict["date_of_birth"] = date_of_birth
        if gender is not UNSET:
            field_dict["gender"] = gender
        if email is not UNSET:
            field_dict["email"] = email

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        patient_id = UUID(d.pop("patient_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        mrn = d.pop("mrn")

        full_name = d.pop("full_name")

        phone_number = d.pop("phone_number")

        preferred_language = d.pop("preferred_language")

        _date_of_birth = d.pop("date_of_birth", UNSET)
        date_of_birth: datetime.date | Unset
        if isinstance(_date_of_birth,  Unset):
            date_of_birth = UNSET
        else:
            date_of_birth = datetime.date.fromisoformat(_date_of_birth)




        _gender = d.pop("gender", UNSET)
        gender: PatientProfileGender | Unset
        if isinstance(_gender,  Unset):
            gender = UNSET
        else:
            gender = PatientProfileGender(_gender)




        def _parse_email(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        email = _parse_email(d.pop("email", UNSET))


        patient_profile = cls(
            patient_id=patient_id,
            hospital_id=hospital_id,
            mrn=mrn,
            full_name=full_name,
            phone_number=phone_number,
            preferred_language=preferred_language,
            date_of_birth=date_of_birth,
            gender=gender,
            email=email,
        )


        patient_profile.additional_properties = d
        return patient_profile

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
