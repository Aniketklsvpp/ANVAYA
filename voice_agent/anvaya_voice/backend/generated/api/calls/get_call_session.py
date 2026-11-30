from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.call_session_response import CallSessionResponse
from ...models.error_response import ErrorResponse
from typing import cast
from uuid import UUID



def _get_kwargs(
    call_id: UUID,
    *,
    x_hospital_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id



    

    

    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/calls/{call_id}".format(call_id=quote(str(call_id), safe=""),),
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> CallSessionResponse | ErrorResponse | None:
    if response.status_code == 200:
        response_200 = CallSessionResponse.from_dict(response.json())



        return response_200

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if response.status_code == 404:
        response_404 = ErrorResponse.from_dict(response.json())



        return response_404

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[CallSessionResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    call_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,

) -> Response[CallSessionResponse | ErrorResponse]:
    """ Get call session details

    Args:
        call_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[CallSessionResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        call_id=call_id,
x_hospital_id=x_hospital_id,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    call_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,

) -> CallSessionResponse | ErrorResponse | None:
    """ Get call session details

    Args:
        call_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        CallSessionResponse | ErrorResponse
     """


    return sync_detailed(
        call_id=call_id,
client=client,
x_hospital_id=x_hospital_id,

    ).parsed

async def asyncio_detailed(
    call_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,

) -> Response[CallSessionResponse | ErrorResponse]:
    """ Get call session details

    Args:
        call_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[CallSessionResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        call_id=call_id,
x_hospital_id=x_hospital_id,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    call_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    x_hospital_id: UUID,

) -> CallSessionResponse | ErrorResponse | None:
    """ Get call session details

    Args:
        call_id (UUID):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        CallSessionResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        call_id=call_id,
client=client,
x_hospital_id=x_hospital_id,

    )).parsed
