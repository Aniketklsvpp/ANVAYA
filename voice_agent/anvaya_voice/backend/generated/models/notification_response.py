from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.notification_response_channel import NotificationResponseChannel
from ..models.notification_response_status import NotificationResponseStatus
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="NotificationResponse")



@_attrs_define
class NotificationResponse:
    """ 
        Attributes:
            notification_id (UUID):
            hospital_id (UUID):
            patient_id (UUID):
            channel (NotificationResponseChannel):
            status (NotificationResponseStatus):
            created_at (datetime.datetime):
     """

    notification_id: UUID
    hospital_id: UUID
    patient_id: UUID
    channel: NotificationResponseChannel
    status: NotificationResponseStatus
    created_at: datetime.datetime
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        notification_id = str(self.notification_id)

        hospital_id = str(self.hospital_id)

        patient_id = str(self.patient_id)

        channel = self.channel.value

        status = self.status.value

        created_at = self.created_at.isoformat()


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "notification_id": notification_id,
            "hospital_id": hospital_id,
            "patient_id": patient_id,
            "channel": channel,
            "status": status,
            "created_at": created_at,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        notification_id = UUID(d.pop("notification_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        patient_id = UUID(d.pop("patient_id"))




        channel = NotificationResponseChannel(d.pop("channel"))




        status = NotificationResponseStatus(d.pop("status"))




        created_at = datetime.datetime.fromisoformat(d.pop("created_at"))




        notification_response = cls(
            notification_id=notification_id,
            hospital_id=hospital_id,
            patient_id=patient_id,
            channel=channel,
            status=status,
            created_at=created_at,
        )


        notification_response.additional_properties = d
        return notification_response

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
