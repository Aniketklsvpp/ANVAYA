from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..types import UNSET, Unset
from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.safety_evaluate_request_signals import SafetyEvaluateRequestSignals





T = TypeVar("T", bound="SafetyEvaluateRequest")



@_attrs_define
class SafetyEvaluateRequest:
    """ 
        Attributes:
            call_id (UUID):
            utterance_text (str):
            journey_id (None | Unset | UUID):
            language (str | Unset):  Default: 'en'.
            signals (SafetyEvaluateRequestSignals | Unset):
     """

    call_id: UUID
    utterance_text: str
    journey_id: None | Unset | UUID = UNSET
    language: str | Unset = 'en'
    signals: SafetyEvaluateRequestSignals | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.safety_evaluate_request_signals import SafetyEvaluateRequestSignals # noqa: PLC0415
        call_id = str(self.call_id)

        utterance_text = self.utterance_text

        journey_id: None | str | Unset
        if isinstance(self.journey_id, Unset):
            journey_id = UNSET
        elif isinstance(self.journey_id, UUID):
            journey_id = str(self.journey_id)
        else:
            journey_id = self.journey_id

        language = self.language

        signals: dict[str, Any] | Unset = UNSET
        if not isinstance(self.signals, Unset):
            signals = self.signals.to_dict()


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "utterance_text": utterance_text,
        })
        if journey_id is not UNSET:
            field_dict["journey_id"] = journey_id
        if language is not UNSET:
            field_dict["language"] = language
        if signals is not UNSET:
            field_dict["signals"] = signals

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.safety_evaluate_request_signals import SafetyEvaluateRequestSignals # noqa: PLC0415
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        utterance_text = d.pop("utterance_text")

        def _parse_journey_id(data: object) -> None | Unset | UUID:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            try:
                if not isinstance(data, str):
                    raise TypeError()
                journey_id_type_0 = UUID(data)



                return journey_id_type_0
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
            return cast(None | Unset | UUID, data)

        journey_id = _parse_journey_id(d.pop("journey_id", UNSET))


        language = d.pop("language", UNSET)

        _signals = d.pop("signals", UNSET)
        signals: SafetyEvaluateRequestSignals | Unset
        if isinstance(_signals,  Unset):
            signals = UNSET
        else:
            signals = SafetyEvaluateRequestSignals.from_dict(_signals)




        safety_evaluate_request = cls(
            call_id=call_id,
            utterance_text=utterance_text,
            journey_id=journey_id,
            language=language,
            signals=signals,
        )


        safety_evaluate_request.additional_properties = d
        return safety_evaluate_request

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
