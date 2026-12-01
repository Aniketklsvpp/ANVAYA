from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.error_response import ErrorResponse
from ...models.escalation_response import EscalationResponse
from ...models.resolve_escalation_request import ResolveEscalationRequest
from typing import cast
from uuid import UUID



def _get_kwargs(
    escalation_id: UUID,
    *,
    body: ResolveEscalationRequest,
    x_hospital_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id



    

    

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/escalations/{escalation_id}/resolve".format(escalation_id=quote(str(escalation_id), safe=""),),
    }

    _kwargs["json"] = body.to_dict()

    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | EscalationResponse | None:
    if response.status_code == 200:
        response_200 = EscalationResponse.from_dict(response.json())



        return response_200

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 403:
        response_403 = ErrorResponse.from_dict(response.json())



        return response_403

    if response.status_code == 404:
        response_404 = ErrorResponse.from_dict(response.json())



        return response_404

    if response.status_code == 409:
        response_409 = ErrorResponse.from_dict(response.json())



        return response_409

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
    escalation_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    body: ResolveEscalationRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | EscalationResponse]:
    """ Supervisor claim or resolution of an escalation

     Used by supervisor staff to claim, resolve, or close an escalation, optionally resuming
    the patient journey to a specified safe state (`VERIFIED`, `APPOINTMENT_SELECTION`,
    `IN_HOSPITAL_COORDINATION`, or `COMPLETED`).

    Args:
        escalation_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (ResolveEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | EscalationResponse]
     """


    kwargs = _get_kwargs(
        escalation_id=escalation_id,
body=body,
x_hospital_id=x_hospital_id,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    escalation_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    body: ResolveEscalationRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | EscalationResponse | None:
    """ Supervisor claim or resolution of an escalation

     Used by supervisor staff to claim, resolve, or close an escalation, optionally resuming
    the patient journey to a specified safe state (`VERIFIED`, `APPOINTMENT_SELECTION`,
    `IN_HOSPITAL_COORDINATION`, or `COMPLETED`).

    Args:
        escalation_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (ResolveEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | EscalationResponse
     """


    return sync_detailed(
        escalation_id=escalation_id,
client=client,
body=body,
x_hospital_id=x_hospital_id,

    ).parsed

async def asyncio_detailed(
    escalation_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    body: ResolveEscalationRequest,
    x_hospital_id: UUID,

) -> Response[ErrorResponse | EscalationResponse]:
    """ Supervisor claim or resolution of an escalation

     Used by supervisor staff to claim, resolve, or close an escalation, optionally resuming
    the patient journey to a specified safe state (`VERIFIED`, `APPOINTMENT_SELECTION`,
    `IN_HOSPITAL_COORDINATION`, or `COMPLETED`).

    Args:
        escalation_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (ResolveEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | EscalationResponse]
     """


    kwargs = _get_kwargs(
        escalation_id=escalation_id,
body=body,
x_hospital_id=x_hospital_id,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    escalation_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    body: ResolveEscalationRequest,
    x_hospital_id: UUID,

) -> ErrorResponse | EscalationResponse | None:
    """ Supervisor claim or resolution of an escalation

     Used by supervisor staff to claim, resolve, or close an escalation, optionally resuming
    the patient journey to a specified safe state (`VERIFIED`, `APPOINTMENT_SELECTION`,
    `IN_HOSPITAL_COORDINATION`, or `COMPLETED`).

    Args:
        escalation_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        body (ResolveEscalationRequest):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | EscalationResponse
     """


    return (await asyncio_detailed(
        escalation_id=escalation_id,
client=client,
body=body,
x_hospital_id=x_hospital_id,

    )).parsed
