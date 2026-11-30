from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID
import datetime

if TYPE_CHECKING:
  from ..models.department_queue_item import DepartmentQueueItem





T = TypeVar("T", bound="QueueStatusResponse")



@_attrs_define
class QueueStatusResponse:
    """ 
        Attributes:
            hospital_id (UUID):
            branch_id (UUID):
            updated_at (datetime.datetime):
            queues (list[DepartmentQueueItem]):
     """

    hospital_id: UUID
    branch_id: UUID
    updated_at: datetime.datetime
    queues: list[DepartmentQueueItem]
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.department_queue_item import DepartmentQueueItem # noqa: PLC0415
        hospital_id = str(self.hospital_id)

        branch_id = str(self.branch_id)

        updated_at = self.updated_at.isoformat()

        queues = []
        for queues_item_data in self.queues:
            queues_item = queues_item_data.to_dict()
            queues.append(queues_item)




        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "hospital_id": hospital_id,
            "branch_id": branch_id,
            "updated_at": updated_at,
            "queues": queues,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.department_queue_item import DepartmentQueueItem # noqa: PLC0415
        d = dict(src_dict)
        hospital_id = UUID(d.pop("hospital_id"))




        branch_id = UUID(d.pop("branch_id"))




        updated_at = datetime.datetime.fromisoformat(d.pop("updated_at"))




        queues = []
        _queues = d.pop("queues")
        for queues_item_data in (_queues):
            queues_item = DepartmentQueueItem.from_dict(queues_item_data)



            queues.append(queues_item)


        queue_status_response = cls(
            hospital_id=hospital_id,
            branch_id=branch_id,
            updated_at=updated_at,
            queues=queues,
        )


        queue_status_response.additional_properties = d
        return queue_status_response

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
