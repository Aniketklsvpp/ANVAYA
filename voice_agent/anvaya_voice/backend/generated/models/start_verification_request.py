from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.verification_method import VerificationMethod
from uuid import UUID






T = TypeVar("T", bound="StartVerificationRequest")



@_attrs_define
class StartVerificationRequest:
    """ 
        Attributes:
            call_id (UUID):
            candidate_ref (str):
            method (VerificationMethod):
     """

    call_id: UUID
    candidate_ref: str
    method: VerificationMethod
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        call_id = str(self.call_id)

        candidate_ref = self.candidate_ref

        method = self.method.value


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "candidate_ref": candidate_ref,
            "method": method,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        candidate_ref = d.pop("candidate_ref")

        method = VerificationMethod(d.pop("method"))




        start_verification_request = cls(
            call_id=call_id,
            candidate_ref=candidate_ref,
            method=method,
        )


        start_verification_request.additional_properties = d
        return start_verification_request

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
