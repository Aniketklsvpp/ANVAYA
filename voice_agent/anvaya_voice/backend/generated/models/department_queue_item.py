from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from typing import cast
from uuid import UUID






T = TypeVar("T", bound="DepartmentQueueItem")



@_attrs_define
class DepartmentQueueItem:
    """ 
        Attributes:
            department_id (UUID):
            department_name (str):
            current_token (str):  Example: CARD-014.
            waiting_count (int):
            estimated_wait_minutes (int):
            doctor_id (None | Unset | UUID):
            doctor_name (None | str | Unset):
            patient_token (None | str | Unset): Included ONLY when verified patient_id is provided
            patients_ahead_of_caller (int | None | Unset):
     """

    department_id: UUID
    department_name: str
    current_token: str
    waiting_count: int
    estimated_wait_minutes: int
    doctor_id: None | Unset | UUID = UNSET
    doctor_name: None | str | Unset = UNSET
    patient_token: None | str | Unset = UNSET
    patients_ahead_of_caller: int | None | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        department_id = str(self.department_id)

        department_name = self.department_name

        current_token = self.current_token

        waiting_count = self.waiting_count

        estimated_wait_minutes = self.estimated_wait_minutes

        doctor_id: None | str | Unset
        if isinstance(self.doctor_id, Unset):
            doctor_id = UNSET
        elif isinstance(self.doctor_id, UUID):
            doctor_id = str(self.doctor_id)
        else:
            doctor_id = self.doctor_id

        doctor_name: None | str | Unset
        if isinstance(self.doctor_name, Unset):
            doctor_name = UNSET
        else:
            doctor_name = self.doctor_name

        patient_token: None | str | Unset
        if isinstance(self.patient_token, Unset):
            patient_token = UNSET
        else:
            patient_token = self.patient_token

        patients_ahead_of_caller: int | None | Unset
        if isinstance(self.patients_ahead_of_caller, Unset):
            patients_ahead_of_caller = UNSET
        else:
            patients_ahead_of_caller = self.patients_ahead_of_caller


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "department_id": department_id,
            "department_name": department_name,
            "current_token": current_token,
            "waiting_count": waiting_count,
            "estimated_wait_minutes": estimated_wait_minutes,
        })
        if doctor_id is not UNSET:
            field_dict["doctor_id"] = doctor_id
        if doctor_name is not UNSET:
            field_dict["doctor_name"] = doctor_name
        if patient_token is not UNSET:
            field_dict["patient_token"] = patient_token
        if patients_ahead_of_caller is not UNSET:
            field_dict["patients_ahead_of_caller"] = patients_ahead_of_caller

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        department_id = UUID(d.pop("department_id"))




        department_name = d.pop("department_name")

        current_token = d.pop("current_token")

        waiting_count = d.pop("waiting_count")

        estimated_wait_minutes = d.pop("estimated_wait_minutes")

        def _parse_doctor_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                doctor_id_type_0 = UUID(data)



                return doctor_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        doctor_id = _parse_doctor_id(d.pop("doctor_id", UNSET))


        def _parse_doctor_name(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        doctor_name = _parse_doctor_name(d.pop("doctor_name", UNSET))


        def _parse_patient_token(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        patient_token = _parse_patient_token(d.pop("patient_token", UNSET))


        def _parse_patients_ahead_of_caller(data: object) -> int | None | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(int | None | Unset, data)

        patients_ahead_of_caller = _parse_patients_ahead_of_caller(d.pop("patients_ahead_of_caller", UNSET))


        department_queue_item = cls(
            department_id=department_id,
            department_name=department_name,
            current_token=current_token,
            waiting_count=waiting_count,
            estimated_wait_minutes=estimated_wait_minutes,
            doctor_id=doctor_id,
            doctor_name=doctor_name,
            patient_token=patient_token,
            patients_ahead_of_caller=patients_ahead_of_caller,
        )


        department_queue_item.additional_properties = d
        return department_queue_item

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
