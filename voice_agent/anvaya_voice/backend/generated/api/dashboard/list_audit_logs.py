from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.audit_log_list_response import AuditLogListResponse
from ...models.error_response import ErrorResponse
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    resource_type: str | Unset = UNSET,
    resource_id: str | Unset = UNSET,
    call_id: UUID | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id



    

    params: dict[str, Any] = {}

    params["resource_type"] = resource_type

    params["resource_id"] = resource_id

    json_call_id: str | Unset = UNSET
    if not isinstance(call_id, Unset):
        json_call_id = str(call_id)
    params["call_id"] = json_call_id

    params["limit"] = limit

    params["offset"] = offset


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/dashboard/audit-logs",
        "params": params,
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> AuditLogListResponse | ErrorResponse | None:
    if response.status_code == 200:
        response_200 = AuditLogListResponse.from_dict(response.json())



        return response_200

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 403:
        response_403 = ErrorResponse.from_dict(response.json())



        return response_403

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[AuditLogListResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    resource_type: str | Unset = UNSET,
    resource_id: str | Unset = UNSET,
    call_id: UUID | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,

) -> Response[AuditLogListResponse | ErrorResponse]:
    """ Query immutable operational audit logs

    Args:
        resource_type (str | Unset):  Example: appointment.
        resource_id (str | Unset):
        call_id (UUID | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AuditLogListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        resource_type=resource_type,
resource_id=resource_id,
call_id=call_id,
limit=limit,
offset=offset,
x_hospital_id=x_hospital_id,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    resource_type: str | Unset = UNSET,
    resource_id: str | Unset = UNSET,
    call_id: UUID | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,

) -> AuditLogListResponse | ErrorResponse | None:
    """ Query immutable operational audit logs

    Args:
        resource_type (str | Unset):  Example: appointment.
        resource_id (str | Unset):
        call_id (UUID | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AuditLogListResponse | ErrorResponse
     """


    return sync_detailed(
        client=client,
resource_type=resource_type,
resource_id=resource_id,
call_id=call_id,
limit=limit,
offset=offset,
x_hospital_id=x_hospital_id,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    resource_type: str | Unset = UNSET,
    resource_id: str | Unset = UNSET,
    call_id: UUID | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,

) -> Response[AuditLogListResponse | ErrorResponse]:
    """ Query immutable operational audit logs

    Args:
        resource_type (str | Unset):  Example: appointment.
        resource_id (str | Unset):
        call_id (UUID | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[AuditLogListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        resource_type=resource_type,
resource_id=resource_id,
call_id=call_id,
limit=limit,
offset=offset,
x_hospital_id=x_hospital_id,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    resource_type: str | Unset = UNSET,
    resource_id: str | Unset = UNSET,
    call_id: UUID | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,

) -> AuditLogListResponse | ErrorResponse | None:
    """ Query immutable operational audit logs

    Args:
        resource_type (str | Unset):  Example: appointment.
        resource_id (str | Unset):
        call_id (UUID | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        AuditLogListResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        client=client,
resource_type=resource_type,
resource_id=resource_id,
call_id=call_id,
limit=limit,
offset=offset,
x_hospital_id=x_hospital_id,

    )).parsed
