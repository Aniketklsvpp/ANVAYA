from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from ..models.knowledge_query_response_answer_policy import KnowledgeQueryResponseAnswerPolicy
from ..types import UNSET, Unset
from typing import cast

if TYPE_CHECKING:
  from ..models.knowledge_snippet import KnowledgeSnippet





T = TypeVar("T", bound="KnowledgeQueryResponse")



@_attrs_define
class KnowledgeQueryResponse:
    """ 
        Attributes:
            found (bool):
            answer_policy (KnowledgeQueryResponseAnswerPolicy):
            snippets (list[KnowledgeSnippet]):
            fallback_message (None | str | Unset):  Example: No approved hospital policy found for this query; offer human
                desk transfer..
     """

    found: bool
    answer_policy: KnowledgeQueryResponseAnswerPolicy
    snippets: list[KnowledgeSnippet]
    fallback_message: None | str | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        from ..models.knowledge_snippet import KnowledgeSnippet # noqa: PLC0415
        found = self.found

        answer_policy = self.answer_policy.value

        snippets = []
        for snippets_item_data in self.snippets:
            snippets_item = snippets_item_data.to_dict()
            snippets.append(snippets_item)



        fallback_message: None | str | Unset
        if isinstance(self.fallback_message, Unset):
            fallback_message = UNSET
        else:
            fallback_message = self.fallback_message


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "found": found,
            "answer_policy": answer_policy,
            "snippets": snippets,
        })
        if fallback_message is not UNSET:
            field_dict["fallback_message"] = fallback_message

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        from ..models.knowledge_snippet import KnowledgeSnippet # noqa: PLC0415
        d = dict(src_dict)
        found = d.pop("found")

        answer_policy = KnowledgeQueryResponseAnswerPolicy(d.pop("answer_policy"))




        snippets = []
        _snippets = d.pop("snippets")
        for snippets_item_data in (_snippets):
            snippets_item = KnowledgeSnippet.from_dict(snippets_item_data)



            snippets.append(snippets_item)


        def _parse_fallback_message(data: object) -> None | str | Unset:
            if data is None:
                return data
            if isinstance(data, Unset):
                return data
            return cast(None | str | Unset, data)

        fallback_message = _parse_fallback_message(d.pop("fallback_message", UNSET))


        knowledge_query_response = cls(
            found=found,
            answer_policy=answer_policy,
            snippets=snippets,
            fallback_message=fallback_message,
        )


        knowledge_query_response.additional_properties = d
        return knowledge_query_response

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
