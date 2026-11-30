from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.consultation_type import ConsultationType
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="SlotSummary")



@_attrs_define
class SlotSummary:
    """ 
        Attributes:
            slot_id (UUID):
            doctor_id (UUID):
            doctor_name (str):
            department_id (UUID):
            branch_id (UUID):
            start_time (datetime.datetime):
            end_time (datetime.datetime):
            consultation_type (ConsultationType):
            available (bool):
            local_date (datetime.date | Unset):
            local_start_time (str | Unset):  Example: 10:30.
     """

    slot_id: UUID
    doctor_id: UUID
    doctor_name: str
    department_id: UUID
    branch_id: UUID
    start_time: datetime.datetime
    end_time: datetime.datetime
    consultation_type: ConsultationType
    available: bool
    local_date: datetime.date | Unset = UNSET
    local_start_time: str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        slot_id = str(self.slot_id)

        doctor_id = str(self.doctor_id)

        doctor_name = self.doctor_name

        department_id = str(self.department_id)

        branch_id = str(self.branch_id)

        start_time = self.start_time.isoformat()

        end_time = self.end_time.isoformat()

        consultation_type = self.consultation_type.value

        available = self.available

        local_date: str | Unset = UNSET
        if not isinstance(self.local_date, Unset):
            local_date = self.local_date.isoformat()

        local_start_time = self.local_start_time


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "slot_id": slot_id,
            "doctor_id": doctor_id,
            "doctor_name": doctor_name,
            "department_id": department_id,
            "branch_id": branch_id,
            "start_time": start_time,
            "end_time": end_time,
            "consultation_type": consultation_type,
            "available": available,
        })
        if local_date is not UNSET:
            field_dict["local_date"] = local_date
        if local_start_time is not UNSET:
            field_dict["local_start_time"] = local_start_time

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        slot_id = UUID(d.pop("slot_id"))




        doctor_id = UUID(d.pop("doctor_id"))




        doctor_name = d.pop("doctor_name")

        department_id = UUID(d.pop("department_id"))




        branch_id = UUID(d.pop("branch_id"))




        start_time = datetime.datetime.fromisoformat(d.pop("start_time"))




        end_time = datetime.datetime.fromisoformat(d.pop("end_time"))




        consultation_type = ConsultationType(d.pop("consultation_type"))




        available = d.pop("available")

        _local_date = d.pop("local_date", UNSET)
        local_date: datetime.date | Unset
        if isinstance(_local_date,  Unset):
            local_date = UNSET
        else:
            local_date = datetime.date.fromisoformat(_local_date)




        local_start_time = d.pop("local_start_time", UNSET)

        slot_summary = cls(
            slot_id=slot_id,
            doctor_id=doctor_id,
            doctor_name=doctor_name,
            department_id=department_id,
            branch_id=branch_id,
            start_time=start_time,
            end_time=end_time,
            consultation_type=consultation_type,
            available=available,
            local_date=local_date,
            local_start_time=local_start_time,
        )


        slot_summary.additional_properties = d
        return slot_summary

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
