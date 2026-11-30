from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.realtime_event_type import RealtimeEventType
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime

if TYPE_CHECKING:
  from ..models.realtime_event_payload import RealtimeEventPayload





T = TypeVar("T", bound="RealtimeEvent")



@_attrs_define
class RealtimeEvent:
    """ 
        Attributes:
            event_id (str):  Example: evt_01JXYZ9988.
            event_type (RealtimeEventType):
            hospital_id (UUID):
            occurred_at (datetime.datetime):
            payload (RealtimeEventPayload):
            branch_id (None | Unset | UUID):
     """

    event_id: str
    event_type: RealtimeEventType
    hospital_id: UUID
    occurred_at: datetime.datetime
    payload: RealtimeEventPayload
    branch_id: None | Unset | UUID = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.realtime_event_payload import RealtimeEventPayload # noqa: PLC0415
        event_id = self.event_id

        event_type = self.event_type.value

        hospital_id = str(self.hospital_id)

        occurred_at = self.occurred_at.isoformat()

        payload = self.payload.to_dict()

        branch_id: None | str | Unset
        if isinstance(self.branch_id, Unset):
            branch_id = UNSET
        elif isinstance(self.branch_id, UUID):
            branch_id = str(self.branch_id)
        else:
            branch_id = self.branch_id


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "event_id": event_id,
            "event_type": event_type,
            "hospital_id": hospital_id,
            "occurred_at": occurred_at,
            "payload": payload,
        })
        if branch_id is not UNSET:
            field_dict["branch_id"] = branch_id

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.realtime_event_payload import RealtimeEventPayload # noqa: PLC0415
        d = dict(src_dict)
        event_id = d.pop("event_id")

        event_type = RealtimeEventType(d.pop("event_type"))




        hospital_id = UUID(d.pop("hospital_id"))




        occurred_at = datetime.datetime.fromisoformat(d.pop("occurred_at"))




        payload = RealtimeEventPayload.from_dict(d.pop("payload"))




        def _parse_branch_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                branch_id_type_0 = UUID(data)



                return branch_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        branch_id = _parse_branch_id(d.pop("branch_id", UNSET))


        realtime_event = cls(
            event_id=event_id,
            event_type=event_type,
            hospital_id=hospital_id,
            occurred_at=occurred_at,
            payload=payload,
            branch_id=branch_id,
        )


        realtime_event.additional_properties = d
        return realtime_event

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
