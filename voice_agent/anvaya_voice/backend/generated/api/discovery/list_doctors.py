from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.doctor_list_response import DoctorListResponse
from ...models.error_response import ErrorResponse
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    department_id: UUID | Unset = UNSET,
    language: str | Unset = UNSET,
    query: str | Unset = UNSET,
    accepting_new_patients: bool | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    if not isinstance(x_branch_id, Unset):
        headers["X-Branch-ID"] = x_branch_id



    

    params: dict[str, Any] = {}

    json_department_id: str | Unset = UNSET
    if not isinstance(department_id, Unset):
        json_department_id = str(department_id)
    params["department_id"] = json_department_id

    params["language"] = language

    params["query"] = query

    params["accepting_new_patients"] = accepting_new_patients


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/doctors",
        "params": params,
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> DoctorListResponse | ErrorResponse | None:
    if response.status_code == 200:
        response_200 = DoctorListResponse.from_dict(response.json())



        return response_200

    if response.status_code == 401:
        response_401 = ErrorResponse.from_dict(response.json())



        return response_401

    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[DoctorListResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    language: str | Unset = UNSET,
    query: str | Unset = UNSET,
    accepting_new_patients: bool | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> Response[DoctorListResponse | ErrorResponse]:
    """ Discover doctors by department, branch, or spoken language

    Args:
        department_id (UUID | Unset):
        language (str | Unset):  Example: hi.
        query (str | Unset):
        accepting_new_patients (bool | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DoctorListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        department_id=department_id,
language=language,
query=query,
accepting_new_patients=accepting_new_patients,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)

def sync(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    language: str | Unset = UNSET,
    query: str | Unset = UNSET,
    accepting_new_patients: bool | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> DoctorListResponse | ErrorResponse | None:
    """ Discover doctors by department, branch, or spoken language

    Args:
        department_id (UUID | Unset):
        language (str | Unset):  Example: hi.
        query (str | Unset):
        accepting_new_patients (bool | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DoctorListResponse | ErrorResponse
     """


    return sync_detailed(
        client=client,
department_id=department_id,
language=language,
query=query,
accepting_new_patients=accepting_new_patients,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    language: str | Unset = UNSET,
    query: str | Unset = UNSET,
    accepting_new_patients: bool | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> Response[DoctorListResponse | ErrorResponse]:
    """ Discover doctors by department, branch, or spoken language

    Args:
        department_id (UUID | Unset):
        language (str | Unset):  Example: hi.
        query (str | Unset):
        accepting_new_patients (bool | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DoctorListResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        department_id=department_id,
language=language,
query=query,
accepting_new_patients=accepting_new_patients,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    )

    response = await client.get_async_httpx_client().request(
        **kwargs
    )

    return _build_response(client=client, response=response)

async def asyncio(
    *,
    client: AuthenticatedClient | Client,
    department_id: UUID | Unset = UNSET,
    language: str | Unset = UNSET,
    query: str | Unset = UNSET,
    accepting_new_patients: bool | Unset = UNSET,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> DoctorListResponse | ErrorResponse | None:
    """ Discover doctors by department, branch, or spoken language

    Args:
        department_id (UUID | Unset):
        language (str | Unset):  Example: hi.
        query (str | Unset):
        accepting_new_patients (bool | Unset):
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DoctorListResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        client=client,
department_id=department_id,
language=language,
query=query,
accepting_new_patients=accepting_new_patients,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    )).parsed
