from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.start_call_request_channel import StartCallRequestChannel
from ..types import UNSET, Unset






T = TypeVar("T", bound="StartCallRequest")



@_attrs_define
class StartCallRequest:
    """ 
        Attributes:
            external_call_sid (str): LiveKit room/SIP call identifier Example: lk-room-982341.
            channel (StartCallRequestChannel):
            caller_number (str | Unset): Unverified caller line ID metadata ONLY (never treated as verification) Example:
                +919876543210.
            dialed_number (str | Unset):  Example: +918040001100.
            language (str | Unset):  Default: 'en'. Example: en.
     """

    external_call_sid: str
    channel: StartCallRequestChannel
    caller_number: str | Unset = UNSET
    dialed_number: str | Unset = UNSET
    language: str | Unset = 'en'
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        external_call_sid = self.external_call_sid

        channel = self.channel.value

        caller_number = self.caller_number

        dialed_number = self.dialed_number

        language = self.language


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "external_call_sid": external_call_sid,
            "channel": channel,
        })
        if caller_number is not UNSET:
            field_dict["caller_number"] = caller_number
        if dialed_number is not UNSET:
            field_dict["dialed_number"] = dialed_number
        if language is not UNSET:
            field_dict["language"] = language

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        external_call_sid = d.pop("external_call_sid")

        channel = StartCallRequestChannel(d.pop("channel"))




        caller_number = d.pop("caller_number", UNSET)

        dialed_number = d.pop("dialed_number", UNSET)

        language = d.pop("language", UNSET)

        start_call_request = cls(
            external_call_sid=external_call_sid,
            channel=channel,
            caller_number=caller_number,
            dialed_number=dialed_number,
            language=language,
        )


        start_call_request.additional_properties = d
        return start_call_request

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
