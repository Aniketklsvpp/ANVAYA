from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.journey_state import JourneyState
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.journey_transition_request_metadata import JourneyTransitionRequestMetadata





T = TypeVar("T", bound="JourneyTransitionRequest")



@_attrs_define
class JourneyTransitionRequest:
    """ 
        Attributes:
            call_id (UUID):
            target_state (JourneyState):
            intent (None | str | Unset):
            reason (str | Unset):
            metadata (JourneyTransitionRequestMetadata | Unset):
     """

    call_id: UUID
    target_state: JourneyState
    intent: None | str | Unset = UNSET
    reason: str | Unset = UNSET
    metadata: JourneyTransitionRequestMetadata | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.journey_transition_request_metadata import JourneyTransitionRequestMetadata # noqa: PLC0415
        call_id = str(self.call_id)

        target_state = self.target_state.value

        intent: None | str | Unset
        if isinstance(self.intent, Unset):
            intent = UNSET
        else:
            intent = self.intent

        reason = self.reason

        metadata: dict[str, Any] | Unset = UNSET
        if not isinstance(self.metadata, Unset):
            metadata = self.metadata.to_dict()


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "call_id": call_id,
            "target_state": target_state,
        })
        if intent is not UNSET:
            field_dict["intent"] = intent
        if reason is not UNSET:
            field_dict["reason"] = reason
        if metadata is not UNSET:
            field_dict["metadata"] = metadata

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.journey_transition_request_metadata import JourneyTransitionRequestMetadata # noqa: PLC0415
        d = dict(src_dict)
        call_id = UUID(d.pop("call_id"))




        target_state = JourneyState(d.pop("target_state"))




        def _parse_intent(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        intent = _parse_intent(d.pop("intent", UNSET))


        reason = d.pop("reason", UNSET)

        _metadata = d.pop("metadata", UNSET)
        metadata: JourneyTransitionRequestMetadata | Unset
        if isinstance(_metadata,  Unset):
            metadata = UNSET
        else:
            metadata = JourneyTransitionRequestMetadata.from_dict(_metadata)




        journey_transition_request = cls(
            call_id=call_id,
            target_state=target_state,
            intent=intent,
            reason=reason,
            metadata=metadata,
        )


        journey_transition_request.additional_properties = d
        return journey_transition_request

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
