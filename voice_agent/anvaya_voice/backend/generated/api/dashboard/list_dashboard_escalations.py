from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote

import httpx2

from ...client import AuthenticatedClient, Client
from ...types import Response, UNSET
from ... import errors

from ...models.dashboard_escalations_response import DashboardEscalationsResponse
from ...models.error_response import ErrorResponse
from ...models.escalation_status import EscalationStatus
from ...models.safety_risk_level import SafetyRiskLevel
from ...types import UNSET, Unset
from typing import cast
from uuid import UUID



def _get_kwargs(
    *,
    status: EscalationStatus | Unset = UNSET,
    severity: SafetyRiskLevel | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    headers["X-Hospital-ID"] = x_hospital_id

    if not isinstance(x_branch_id, Unset):
        headers["X-Branch-ID"] = x_branch_id



    

    params: dict[str, Any] = {}

    json_status: str | Unset = UNSET
    if not isinstance(status, Unset):
        json_status = status.value

    params["status"] = json_status

    json_severity: str | Unset = UNSET
    if not isinstance(severity, Unset):
        json_severity = severity.value

    params["severity"] = json_severity

    params["limit"] = limit

    params["offset"] = offset


    params = {k: v for k, v in params.items() if v is not UNSET and v is not None}


    _kwargs: dict[str, Any] = {
        "method": "get",
        "url": "/dashboard/escalations",
        "params": params,
    }


    _kwargs["headers"] = headers
    return _kwargs



def _parse_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> DashboardEscalationsResponse | ErrorResponse | None:
    if response.status_code == 200:
        response_200 = DashboardEscalationsResponse.from_dict(response.json())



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


def _build_response(*, client: AuthenticatedClient | Client, response: httpx2.Response) -> Response[DashboardEscalationsResponse | ErrorResponse]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    *,
    client: AuthenticatedClient | Client,
    status: EscalationStatus | Unset = UNSET,
    severity: SafetyRiskLevel | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> Response[DashboardEscalationsResponse | ErrorResponse]:
    """ List escalations for supervisor triage

    Args:
        status (EscalationStatus | Unset):
        severity (SafetyRiskLevel | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DashboardEscalationsResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        status=status,
severity=severity,
limit=limit,
offset=offset,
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
    status: EscalationStatus | Unset = UNSET,
    severity: SafetyRiskLevel | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> DashboardEscalationsResponse | ErrorResponse | None:
    """ List escalations for supervisor triage

    Args:
        status (EscalationStatus | Unset):
        severity (SafetyRiskLevel | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DashboardEscalationsResponse | ErrorResponse
     """


    return sync_detailed(
        client=client,
status=status,
severity=severity,
limit=limit,
offset=offset,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    ).parsed

async def asyncio_detailed(
    *,
    client: AuthenticatedClient | Client,
    status: EscalationStatus | Unset = UNSET,
    severity: SafetyRiskLevel | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> Response[DashboardEscalationsResponse | ErrorResponse]:
    """ List escalations for supervisor triage

    Args:
        status (EscalationStatus | Unset):
        severity (SafetyRiskLevel | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[DashboardEscalationsResponse | ErrorResponse]
     """


    kwargs = _get_kwargs(
        status=status,
severity=severity,
limit=limit,
offset=offset,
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
    status: EscalationStatus | Unset = UNSET,
    severity: SafetyRiskLevel | Unset = UNSET,
    limit: int | Unset = 20,
    offset: int | Unset = 0,
    x_hospital_id: UUID,
    x_branch_id: UUID | Unset = UNSET,

) -> DashboardEscalationsResponse | ErrorResponse | None:
    """ List escalations for supervisor triage

    Args:
        status (EscalationStatus | Unset):
        severity (SafetyRiskLevel | Unset):
        limit (int | Unset):  Default: 20.
        offset (int | Unset):  Default: 0.
        x_hospital_id (UUID):  Example: 11111111-1111-1111-1111-111111111111.
        x_branch_id (UUID | Unset):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx2.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        DashboardEscalationsResponse | ErrorResponse
     """


    return (await asyncio_detailed(
        client=client,
status=status,
severity=severity,
limit=limit,
offset=offset,
x_hospital_id=x_hospital_id,
x_branch_id=x_branch_id,

    )).parsed
