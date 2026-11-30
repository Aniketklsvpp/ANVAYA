from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from uuid import UUID






T = TypeVar("T", bound="VerifyChallengeRequest")



@_attrs_define
class VerifyChallengeRequest:
    """ 
        Attributes:
            call_id (UUID):
            verification_id (UUID):
            otp_code (str):  Example: 482910.
     """

    call_id: UUID
    verification_id: UUID
    otp_code: str
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        verification_id = str(self.verification_id)

        otp_code = self.otp_code


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "verification_id": verification_id,
            "otp_code": otp_code,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        verification_id = UUID(d.pop("verification_id"))




        otp_code = d.pop("otp_code")

        verify_challenge_request = cls(
            call_id=call_id,
            verification_id=verification_id,
            otp_code=otp_code,
        )


        verify_challenge_request.additional_properties = d
        return verify_challenge_request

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
