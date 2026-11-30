from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.error_response import ErrorResponse
from ...models.hospital_resolution_response import HospitalResolutionResponse
from ...types import UNSET, Unset
from typing import cast



def _get_kwargs(
    *,
    did_number: str | Unset = UNSET,
    hospital_code: str | Unset = UNSET,

) -> dict[str, Any]:
    

    

    params: dict[str, Any] = {}

    params["did_number"] = did_number

    params["hospital_code"] = hospital_code


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/hospitals/resolve",
        "params": params,
    }


    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> ErrorResponse | HospitalResolutionResponse | None:
    if response.status_code == 200:
        response_200 = HospitalResolutionResponse.from_dict(response.json())



        return response_200

    if response.status_code == 400:
        response_400 = ErrorResponse.from_dict(response.json())



        return response_400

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


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[ErrorResponse | HospitalResolutionResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    did_number: str | Unset = UNSET,
    hospital_code: str | Unset = UNSET,

) -> Response[ErrorResponse | HospitalResolutionResponse]:
    """ Resolve hospital and branch tenant metadata

     Pre-tenant-header discovery endpoint used at call start to resolve `hospital_id`
    and `branch_id` from an inbound dialed phone number (DID), hospital code, or tenant slug.

    Args:
        did_number (str | Unset):  Example: +918040001100.
        hospital_code (str | Unset):  Example: anvaya-blr.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | HospitalResolutionResponse]
     """


    kwargs = _get_kwargs(
        did_number=did_number,
hospital_code=hospital_code,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    did_number: str | Unset = UNSET,
    hospital_code: str | Unset = UNSET,

) -> ErrorResponse | HospitalResolutionResponse | None:
    """ Resolve hospital and branch tenant metadata

     Pre-tenant-header discovery endpoint used at call start to resolve `hospital_id`
    and `branch_id` from an inbound dialed phone number (DID), hospital code, or tenant slug.

    Args:
        did_number (str | Unset):  Example: +918040001100.
        hospital_code (str | Unset):  Example: anvaya-blr.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | HospitalResolutionResponse
     """


    return sync_detailed(
        client=client,
did_number=did_number,
hospital_code=hospital_code,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    did_number: str | Unset = UNSET,
    hospital_code: str | Unset = UNSET,

) -> Response[ErrorResponse | HospitalResolutionResponse]:
    """ Resolve hospital and branch tenant metadata

     Pre-tenant-header discovery endpoint used at call start to resolve `hospital_id`
    and `branch_id` from an inbound dialed phone number (DID), hospital code, or tenant slug.

    Args:
        did_number (str | Unset):  Example: +918040001100.
        hospital_code (str | Unset):  Example: anvaya-blr.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[ErrorResponse | HospitalResolutionResponse]
     """


    kwargs = _get_kwargs(
        did_number=did_number,
hospital_code=hospital_code,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    did_number: str | Unset = UNSET,
    hospital_code: str | Unset = UNSET,

) -> ErrorResponse | HospitalResolutionResponse | None:
    """ Resolve hospital and branch tenant metadata

     Pre-tenant-header discovery endpoint used at call start to resolve `hospital_id`
    and `branch_id` from an inbound dialed phone number (DID), hospital code, or tenant slug.

    Args:
        did_number (str | Unset):  Example: +918040001100.
        hospital_code (str | Unset):  Example: anvaya-blr.

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        ErrorResponse | HospitalResolutionResponse
     """


    return (await asyncio_detailed(
        client=client,
did_number=did_number,
hospital_code=hospital_code,

    )).parsed
