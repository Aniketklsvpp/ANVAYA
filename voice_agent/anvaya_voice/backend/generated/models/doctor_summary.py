from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from typing import cast
from uuid import UUID






T = TypeVar("T", bound="DoctorSummary")



@_attrs_define
class DoctorSummary:
    """ 
        Attributes:
            doctor_id (UUID):
            hospital_id (UUID):
            full_name (str):  Example: Dr. Meenakshi Rao.
            department_id (UUID):
            department_name (str):
            accepting_new_patients (bool):
            branch_id (UUID | Unset):
            specialty (str | Unset):
            qualifications (str | Unset):
            languages (list[str] | Unset):
            consultation_fee (float | Unset):
            currency (str | Unset):  Example: INR.
     """

    doctor_id: UUID
    hospital_id: UUID
    full_name: str
    department_id: UUID
    department_name: str
    accepting_new_patients: bool
    branch_id: UUID | Unset = UNSET
    specialty: str | Unset = UNSET
    qualifications: str | Unset = UNSET
    languages: list[str] | Unset = UNSET
    consultation_fee: float | Unset = UNSET
    currency: str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        doctor_id = str(self.doctor_id)

        hospital_id = str(self.hospital_id)

        full_name = self.full_name

        department_id = str(self.department_id)

        department_name = self.department_name

        accepting_new_patients = self.accepting_new_patients

        branch_id: str | Unset = UNSET
        if not isinstance(self.branch_id, Unset):
            branch_id = str(self.branch_id)

        specialty = self.specialty

        qualifications = self.qualifications

        languages: list[str] | Unset = UNSET
        if not isinstance(self.languages, Unset):
            languages = self.languages



        consultation_fee = self.consultation_fee

        currency = self.currency


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "doctor_id": doctor_id,
            "hospital_id": hospital_id,
            "full_name": full_name,
            "department_id": department_id,
            "department_name": department_name,
            "accepting_new_patients": accepting_new_patients,
        })
        if branch_id is not UNSET:
            field_dict["branch_id"] = branch_id
        if specialty is not UNSET:
            field_dict["specialty"] = specialty
        if qualifications is not UNSET:
            field_dict["qualifications"] = qualifications
        if languages is not UNSET:
            field_dict["languages"] = languages
        if consultation_fee is not UNSET:
            field_dict["consultation_fee"] = consultation_fee
        if currency is not UNSET:
            field_dict["currency"] = currency

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        doctor_id = UUID(d.pop("doctor_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        full_name = d.pop("full_name")

        department_id = UUID(d.pop("department_id"))




        department_name = d.pop("department_name")

        accepting_new_patients = d.pop("accepting_new_patients")

        _branch_id = d.pop("branch_id", UNSET)
        branch_id: UUID | Unset
        if isinstance(_branch_id,  Unset):
            branch_id = UNSET
        else:
            branch_id = UUID(_branch_id)




        specialty = d.pop("specialty", UNSET)

        qualifications = d.pop("qualifications", UNSET)

        languages = cast(list[str], d.pop("languages", UNSET))


        consultation_fee = d.pop("consultation_fee", UNSET)

        currency = d.pop("currency", UNSET)

        doctor_summary = cls(
            doctor_id=doctor_id,
            hospital_id=hospital_id,
            full_name=full_name,
            department_id=department_id,
            department_name=department_name,
            accepting_new_patients=accepting_new_patients,
            branch_id=branch_id,
            specialty=specialty,
            qualifications=qualifications,
            languages=languages,
            consultation_fee=consultation_fee,
            currency=currency,
        )


        doctor_summary.additional_properties = d
        return doctor_summary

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
