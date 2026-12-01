from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.create_escalation_request import CreateEscalationRequest
from ...models.error_response import ErrorResponse
from ...models.escalation_response import EscalationResponse
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    body: CreateEscalationRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    idempotency_key: str,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    if not isinstance(x_branch_id, Unset):
        headers["X-Branch-ID"] = x_branch_id

    headers["Idempotency-Key"] = idempotency_key



    

    

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/escalations",
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | EscalationResponse | None:
    if response.status_code == 201:
        response_201 = EscalationResponse.from_dict(response.json())



        return response_201

    if response.status_code == 400:
        response_400 = ErrorResponse.from_dict(response.json())



        return response_400

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 404:
        response_404 = ErrorResponse.from_dict(response.json())



        return response_404

    if response.status_code == 422:
        response_422 = ErrorResponse.from_dict(response.json())



        return response_422

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[ErrorResponse | EscalationResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: CreateEscalationRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    idempotency_key: str,

) -> Response[ErrorResponse | EscalationResponse]:
    """ Create a structured human escalation handoff

     Transitions the linked journey to `ESCALATION`, records a structured clinical/operational
    handoff payload, writes an audit entry, and emits an `escalation.created` SSE alert.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (CreateEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | EscalationResponse]
     """


    kwargs = _get_kwargs(
        body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
idempotency_key=idempotency_key,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    body: CreateEscalationRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    idempotency_key: str,

) -> ErrorResponse | EscalationResponse | None:
    """ Create a structured human escalation handoff

     Transitions the linked journey to `ESCALATION`, records a structured clinical/operational
    handoff payload, writes an audit entry, and emits an `escalation.created` SSE alert.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (CreateEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | EscalationResponse
     """


    return sync_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
idempotency_key=idempotency_key,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    body: CreateEscalationRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    idempotency_key: str,

) -> Response[ErrorResponse | EscalationResponse]:
    """ Create a structured human escalation handoff

     Transitions the linked journey to `ESCALATION`, records a structured clinical/operational
    handoff payload, writes an audit entry, and emits an `escalation.created` SSE alert.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (CreateEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | EscalationResponse]
     """


    kwargs = _get_kwargs(
        body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
idempotency_key=idempotency_key,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    body: CreateEscalationRequest,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,
    idempotency_key: str,

) -> ErrorResponse | EscalationResponse | None:
    """ Create a structured human escalation handoff

     Transitions the linked journey to `ESCALATION`, records a structured clinical/operational
    handoff payload, writes an audit entry, and emits an `escalation.created` SSE alert.

    Args:
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):
        idempotency_key (str):  Example: idem-9f8c7b6a-1122-4455-8899-aabbccddeeff.
        body (CreateEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | EscalationResponse
     """


    return (await asyncio_detailed(
        client=client,
body=body,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,
idempotency_key=idempotency_key,

    )).parsed
