from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.slot_summary import SlotSummary





T = TypeVar("T", bound="AvailabilityResponse")



@_attrs_define
class AvailabilityResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            branch_id (UUID):
            timezone (str):
            slots (list[SlotSummary]):
     """

    hospital_id: UUID
    branch_id: UUID
    timezone: str
    slots: list[SlotSummary]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.slot_summary import SlotSummary # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        branch_id = str(self.branch_id)

        timezone = self.timezone

        slots = []
        for slots_item_data in self.slots:
            slots_item = slots_item_data.to_dict()
            slots.append(slots_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "branch_id": branch_id,
            "timezone": timezone,
            "slots": slots,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.slot_summary import SlotSummary # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        branch_id = UUID(d.pop("branch_id"))




        timezone = d.pop("timezone")

        slots = []
        _slots = d.pop("slots")
        for slots_item_data in (_slots):
            slots_item = SlotSummary.from_dict(slots_item_data)



            slots.append(slots_item)


        availability_response = cls(
            hospital_id=hospital_id,
            branch_id=branch_id,
            timezone=timezone,
            slots=slots,
        )


        availability_response.additional_properties = d
        return availability_response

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
