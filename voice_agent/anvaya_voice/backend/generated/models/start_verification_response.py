from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.start_verification_response_status import StartVerificationResponseStatus
from ..models.verification_method import VerificationMethod
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="StartVerificationResponse")



@_attrs_define
class StartVerificationResponse:
    """ 
        Attributes:
            verification_id (UUID):
            method (VerificationMethod):
            status (StartVerificationResponseStatus):
            expires_at (datetime.datetime):
            attempts_remaining (int):
            masked_destination (None | str | Unset):  Example: +91******3210.
     """

    verification_id: UUID
    method: VerificationMethod
    status: StartVerificationResponseStatus
    expires_at: datetime.datetime
    attempts_remaining: int
    masked_destination: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        verification_id = str(self.verification_id)

        method = self.method.value

        status = self.status.value

        expires_at = self.expires_at.isoformat()

        attempts_remaining = self.attempts_remaining

        masked_destination: None | str | Unset
        if isinstance(self.masked_destination, Unset):
            masked_destination = UNSET
        else:
            masked_destination = self.masked_destination


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "verification_id": verification_id,
            "method": method,
            "status": status,
            "expires_at": expires_at,
            "attempts_remaining": attempts_remaining,
        })
        if masked_destination is not UNSET:
            field_dict["masked_destination"] = masked_destination

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        verification_id = UUID(d.pop("verification_id"))




        method = VerificationMethod(d.pop("method"))




        status = StartVerificationResponseStatus(d.pop("status"))




        expires_at = datetime.datetime.fromisoformat(d.pop("expires_at"))




        attempts_remaining = d.pop("attempts_remaining")

        def _parse_masked_destination(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        masked_destination = _parse_masked_destination(d.pop("masked_destination", UNSET))


        start_verification_response = cls(
            verification_id=verification_id,
            method=method,
            status=status,
            expires_at=expires_at,
            attempts_remaining=attempts_remaining,
            masked_destination=masked_destination,
        )


        start_verification_response.additional_properties = d
        return start_verification_response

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
