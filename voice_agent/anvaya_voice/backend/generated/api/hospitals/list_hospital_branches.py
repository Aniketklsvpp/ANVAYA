from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.branch_list_response import BranchListResponse
from ...models.error_response import ErrorResponse
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    hospital_id: UUID,
    *,
    active_only: bool | Unset = True,
    x_hospital_id: UUID,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id



    

    params: dict[str, Any] = {}

    params["active_only"] = active_only


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/hospitals/{hospital_id}/branches".format(hospital_id=quote(str(hospital_id), safe=""),),
        "params": params,
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> BranchListResponse | ErrorResponse | None:
    if response.status_code == 200:
        response_200 = BranchListResponse.from_dict(response.json())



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

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[BranchListResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    hospital_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    active_only: bool | Unset = True,
    x_hospital_id: UUID,

) -> Response[BranchListResponse | ErrorResponse]:
    """ List active branches for a hospital

    Args:
        hospital_id (UUID):
        active_only (bool | Unset):  Default: True.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BranchListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        hospital_id=hospital_id,
active_only=active_only,
x_hospital_id=x_hospital_id,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    hospital_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    active_only: bool | Unset = True,
    x_hospital_id: UUID,

) -> BranchListResponse | ErrorResponse | None:
    """ List active branches for a hospital

    Args:
        hospital_id (UUID):
        active_only (bool | Unset):  Default: True.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BranchListResponse | ErrorResponse
     """


    return sync_detailed(
        hospital_id=hospital_id,
client=client,
active_only=active_only,
x_hospital_id=x_hospital_id,

    ).parsed

async def asyncio_detailed(
    hospital_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    active_only: bool | Unset = True,
    x_hospital_id: UUID,

) -> Response[BranchListResponse | ErrorResponse]:
    """ List active branches for a hospital

    Args:
        hospital_id (UUID):
        active_only (bool | Unset):  Default: True.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[BranchListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        hospital_id=hospital_id,
active_only=active_only,
x_hospital_id=x_hospital_id,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    hospital_id: UUID,
    *,
    client: AuthenticatedClient | Client,
    active_only: bool | Unset = True,
    x_hospital_id: UUID,

) -> BranchListResponse | ErrorResponse | None:
    """ List active branches for a hospital

    Args:
        hospital_id (UUID):
        active_only (bool | Unset):  Default: True.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        BranchListResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        hospital_id=hospital_id,
client=client,
active_only=active_only,
x_hospital_id=x_hospital_id,

    )).parsed
