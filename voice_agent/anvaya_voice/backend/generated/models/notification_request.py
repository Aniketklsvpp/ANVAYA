from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.notification_request_channel import NotificationRequestChannel
from ..models.notification_request_template_code import NotificationRequestTemplateCode
from ..types import UNSET, Unset
from typing import cast
from uuid import UUID

if TYPE_CHECKING:
  from ..models.notification_request_template_variables import NotificationRequestTemplateVariables





T = TypeVar("T", bound="NotificationRequest")



@_attrs_define
class NotificationRequest:
    """ 
        Attributes:
            patient_id (UUID):
            channel (NotificationRequestChannel):
            template_code (NotificationRequestTemplateCode):
            call_id (None | Unset | UUID):
            journey_id (None | Unset | UUID):
            template_variables (NotificationRequestTemplateVariables | Unset):
            language (str | Unset):  Default: 'en'.
     """

    patient_id: UUID
    channel: NotificationRequestChannel
    template_code: NotificationRequestTemplateCode
    call_id: None | Unset | UUID = UNSET
    journey_id: None | Unset | UUID = UNSET
    template_variables: NotificationRequestTemplateVariables | Unset = UNSET
    language: str | Unset = 'en'
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.notification_request_template_variables import NotificationRequestTemplateVariables # noqa: PLC0415
        patient_id = str(self.patient_id)

        channel = self.channel.value

        template_code = self.template_code.value

        call_id: None | str | Unset
        if isinstance(self.call_id, Unset):
            call_id = UNSET
        elif isinstance(self.call_id, UUID):
            call_id = str(self.call_id)
        else:
            call_id = self.call_id

        journey_id: None | str | Unset
        if isinstance(self.journey_id, Unset):
            journey_id = UNSET
        elif isinstance(self.journey_id, UUID):
            journey_id = str(self.journey_id)
        else:
            journey_id = self.journey_id

        template_variables: dict[str, Any] | Unset = UNSET
        if not isinstance(self.template_variables, Unset):
            template_variables = self.template_variables.to_dict()

        language = self.language


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "patient_id": patient_id,
            "channel": channel,
            "template_code": template_code,
        })
        if call_id is not UNSET:
            field_dict["call_id"] = call_id
        if journey_id is not UNSET:
            field_dict["journey_id"] = journey_id
        if template_variables is not UNSET:
            field_dict["template_variables"] = template_variables
        if language is not UNSET:
            field_dict["language"] = language

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.notification_request_template_variables import NotificationRequestTemplateVariables # noqa: PLC0415
        d = dict(src_dict)
        patient_id = UUID(d.pop("patient_id"))




        channel = NotificationRequestChannel(d.pop("channel"))




        template_code = NotificationRequestTemplateCode(d.pop("template_code"))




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


        _template_variables = d.pop("template_variables", UNSET)
        template_variables: NotificationRequestTemplateVariables | Unset
        if isinstance(_template_variables,  Unset):
            template_variables = UNSET
        else:
            template_variables = NotificationRequestTemplateVariables.from_dict(_template_variables)




        language = d.pop("language", UNSET)

        notification_request = cls(
            patient_id=patient_id,
            channel=channel,
            template_code=template_code,
            call_id=call_id,
            journey_id=journey_id,
            template_variables=template_variables,
            language=language,
        )


        notification_request.additional_properties = d
        return notification_request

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
