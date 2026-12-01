from __future__ import annotations

from collections.abc import Mapping
from typing import Any, TypeVar, BinaryIO, TextIO, TYPE_CHECKING, Generator

from attrs import define as _attrs_define
from attrs import field as _attrs_field

from ..types import UNSET, Unset

from typing import cast
from uuid import UUID
import datetime






T = TypeVar("T", bound="KnowledgeSnippet")



@_attrs_define
class KnowledgeSnippet:
    """ 
        Attributes:
            document_id (UUID):
            title (str):
            category (str):
            content (str):
            confidence (float):
            last_verified_at (datetime.datetime):
     """

    document_id: UUID
    title: str
    category: str
    content: str
    confidence: float
    last_verified_at: datetime.datetime
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)





    def to_dict(self) -> dict[str, Any]:
        document_id = str(self.document_id)

        title = self.title

        category = self.category

        content = self.content

        confidence = self.confidence

        last_verified_at = self.last_verified_at.isoformat()


        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update({
            "document_id": document_id,
            "title": title,
            "category": category,
            "content": content,
            "confidence": confidence,
            "last_verified_at": last_verified_at,
        })

        return field_dict



    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        document_id = UUID(d.pop("document_id"))




        title = d.pop("title")

        category = d.pop("category")

        content = d.pop("content")

        confidence = d.pop("confidence")

        last_verified_at = datetime.datetime.fromisoformat(d.pop("last_verified_at"))




        knowledge_snippet = cls(
            document_id=document_id,
            title=title,
            category=category,
            content=content,
            confidence=confidence,
            last_verified_at=last_verified_at,
        )


        knowledge_snippet.additional_properties = d
        return knowledge_snippet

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
