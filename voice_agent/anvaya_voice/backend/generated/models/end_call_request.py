from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.end_call_request_end_reason import EndCallRequestEndReason
from ..types import UNSET, Unset






T = TypeVar("T", bound="EndCallRequest")



@_attrs_define
class EndCallRequest:
    """ 
        Attributes:
            end_reason (EndCallRequestEndReason):
            duration_seconds (int | Unset):
            summary_note (str | Unset):
     """

    end_reason: EndCallRequestEndReason
    duration_seconds: int | Unset = UNSET
    summary_note: str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        end_reason = self.end_reason.value

        duration_seconds = self.duration_seconds

        summary_note = self.summary_note


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "end_reason": end_reason,
        })
        if duration_seconds is not UNSET:
            field_dict["duration_seconds"] = duration_seconds
        if summary_note is not UNSET:
            field_dict["summary_note"] = summary_note

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        end_reason = EndCallRequestEndReason(d.pop("end_reason"))




        duration_seconds = d.pop("duration_seconds", UNSET)

        summary_note = d.pop("summary_note", UNSET)

        end_call_request = cls(
            end_reason=end_reason,
            duration_seconds=duration_seconds,
            summary_note=summary_note,
        )


        end_call_request.additional_properties = d
        return end_call_request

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
