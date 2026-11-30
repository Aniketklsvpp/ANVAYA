from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.audit_log_entry_actor_type import AuditLogEntryActorType
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime

if TYPE_CHECKING:
  from ..models.audit_log_entry_metadata import AuditLogEntryMetadata





T = TypeVar("T", bound="AuditLogEntry")



@_attrs_define
class AuditLogEntry:
    """ 
        Attributes:
            audit_id (UUID):
            hospital_id (UUID):
            actor_type (AuditLogEntryActorType):
            actor_id (str):
            action (str):  Example: APPOINTMENT_BOOKED.
            resource_type (str):  Example: appointment.
            resource_id (str):
            occurred_at (datetime.datetime):
            call_id (None | Unset | UUID):
            metadata (AuditLogEntryMetadata | Unset):
     """

    audit_id: UUID
    hospital_id: UUID
    actor_type: AuditLogEntryActorType
    actor_id: str
    action: str
    resource_type: str
    resource_id: str
    occurred_at: datetime.datetime
    call_id: None | Unset | UUID = UNSET
    metadata: AuditLogEntryMetadata | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.audit_log_entry_metadata import AuditLogEntryMetadata # noqa: PLC0415
        audit_id = str(self.audit_id)

        hospital_id = str(self.hospital_id)

        actor_type = self.actor_type.value

        actor_id = self.actor_id

        action = self.action

        resource_type = self.resource_type

        resource_id = self.resource_id

        occurred_at = self.occurred_at.isoformat()

        call_id: None | str | Unset
        if isinstance(self.call_id, Unset):
            call_id = UNSET
        elif isinstance(self.call_id, UUID):
            call_id = str(self.call_id)
        else:
            call_id = self.call_id

        metadata: dict[str, Any] | Unset = UNSET
        if not isinstance(self.metadata, Unset):
            metadata = self.metadata.to_dict()


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "audit_id": audit_id,
            "hospital_id": hospital_id,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "occurred_at": occurred_at,
        })
        if call_id is not UNSET:
            field_dict["call_id"] = call_id
        if metadata is not UNSET:
            field_dict["metadata"] = metadata

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.audit_log_entry_metadata import AuditLogEntryMetadata # noqa: PLC0415
        d = dict(src_dict)
        audit_id = UUID(d.pop("audit_id"))




        hospital_id = UUID(d.pop("hospital_id"))




        actor_type = AuditLogEntryActorType(d.pop("actor_type"))




        actor_id = d.pop("actor_id")

        action = d.pop("action")

        resource_type = d.pop("resource_type")

        resource_id = d.pop("resource_id")

        occurred_at = datetime.datetime.fromisoformat(d.pop("occurred_at"))




        def _parse_call_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                call_id_type_0 = UUID(data)



                return call_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        call_id = _parse_call_id(d.pop("call_id", UNSET))


        _metadata = d.pop("metadata", UNSET)
        metadata: AuditLogEntryMetadata | Unset
        if isinstance(_metadata,  Unset):
            metadata = UNSET
        else:
            metadata = AuditLogEntryMetadata.from_dict(_metadata)




        audit_log_entry = cls(
            audit_id=audit_id,
            hospital_id=hospital_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            occurred_at=occurred_at,
            call_id=call_id,
            metadata=metadata,
        )


        audit_log_entry.additional_properties = d
        return audit_log_entry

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
