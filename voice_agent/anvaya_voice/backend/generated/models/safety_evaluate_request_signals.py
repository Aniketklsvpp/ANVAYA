from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset






T = TypeVar("T", bound="SafetyEvaluateRequestSignals")



@_attrs_define
class SafetyEvaluateRequestSignals:
    """ 
        Attributes:
            failed_verification_attempts (int | Unset):
            caller_requested_human (bool | Unset):
            distress_detected (bool | Unset):
     """

    failed_verification_attempts: int | Unset = UNSET
    caller_requested_human: bool | Unset = UNSET
    distress_detected: bool | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        failed_verification_attempts = self.failed_verification_attempts

        caller_requested_human = self.caller_requested_human

        distress_detected = self.distress_detected


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
        })
        if failed_verification_attempts is not UNSET:
            field_dict["failed_verification_attempts"] = failed_verification_attempts
        if caller_requested_human is not UNSET:
            field_dict["caller_requested_human"] = caller_requested_human
        if distress_detected is not UNSET:
            field_dict["distress_detected"] = distress_detected

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        failed_verification_attempts = d.pop("failed_verification_attempts", UNSET)

        caller_requested_human = d.pop("caller_requested_human", UNSET)

        distress_detected = d.pop("distress_detected", UNSET)

        safety_evaluate_request_signals = cls(
            failed_verification_attempts=failed_verification_attempts,
            caller_requested_human=caller_requested_human,
            distress_detected=distress_detected,
        )


        safety_evaluate_request_signals.additional_properties = d
        return safety_evaluate_request_signals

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
