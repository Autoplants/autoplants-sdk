from __future__ import annotations

import builtins
import json
from collections.abc import Iterator
from typing import Optional, Union

from ._http import HttpClient, segment
from .models import Device, Invitation, Member, Organization, ReceivedInvitation

OrganizationRef = Union[Organization, str]


def _id(ref: Union[Organization, Member, str]) -> str:
    return segment(ref if isinstance(ref, str) else ref.id)


def _name_part(name: str) -> dict[str, tuple[None, str, str]]:
    # The API takes the JSON as a multipart part because a logo can travel next to it.
    return {"request": (None, json.dumps({"name": name}), "application/json")}


class Organizations:
    """Organizaciones, su gente y sus invitaciones. Se usa como ``client.organizations``.

    Los roles son ``OWNER``, ``AGRONOMIST`` y ``GUEST``. Modificar la organización o su gente requiere ``OWNER``.
    """

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    def list(self, *, search: Optional[str] = None, role: Optional[str] = None) -> Iterator[Organization]:
        """Organizaciones de las que formás parte. Pide las páginas a medida que se recorren."""
        for item in self._http.paginate("/organization/participant", params={"search": search, "role": role}):
            yield Organization.from_api(item)

    def get(self, organization: OrganizationRef) -> Organization:
        return Organization.from_api(self._http.request("GET", f"/organization/{_id(organization)}"))

    def create(self, name: str) -> Organization:
        """Crea una organización y te deja como ``OWNER``."""
        return Organization.from_api(self._http.request("POST", "/organization/create", files=_name_part(name)))

    def rename(self, organization: OrganizationRef, name: str) -> Organization:
        path = f"/organization/{_id(organization)}/edit"
        return Organization.from_api(self._http.request("PUT", path, files=_name_part(name)))

    def devices(self, organization: OrganizationRef) -> builtins.list[Device]:
        path = f"/organization/{_id(organization)}/devices"
        org_id = organization if isinstance(organization, str) else organization.id
        return [Device.from_summary(d, org_id) for d in self._http.request("GET", path)]

    # --- Gente ---

    def members(self, organization: OrganizationRef) -> Iterator[Member]:
        path = f"/organization/{_id(organization)}/members"
        for item in self._http.paginate(path, size_param="amount"):
            yield Member.from_api(item)

    def set_role(self, organization: OrganizationRef, member: Union[Member, str], role: str) -> Member:
        path = f"/organization/{_id(organization)}/member/{_id(member)}"
        return Member.from_api(self._http.request("PUT", path, json={"role": role}))

    def remove_member(self, organization: OrganizationRef, member: Union[Member, str]) -> None:
        self._http.request("DELETE", f"/organization/{_id(organization)}/member/{_id(member)}")

    # --- Invitaciones ---

    def invite(self, organization: OrganizationRef, email: str, role: str = "GUEST") -> None:
        """Manda un mail de invitación. La persona pasa a ser miembro recién cuando la acepta."""
        path = f"/organization/{_id(organization)}/send-invite"
        self._http.request("POST", path, json={"email": email, "role": role})

    def invitations(self, organization: OrganizationRef) -> builtins.list[Invitation]:
        """Invitaciones enviadas y todavía sin respuesta."""
        path = f"/organization/{_id(organization)}/invitations"
        return [Invitation.from_api(i) for i in self._http.request("GET", path)]

    def cancel_invitation(self, organization: OrganizationRef, invitation: Union[Invitation, int]) -> None:
        invitation_id = invitation.id if isinstance(invitation, Invitation) else invitation
        self._http.request("DELETE", f"/organization/{_id(organization)}/invitation/{segment(invitation_id)}")

    def received_invitations(self) -> builtins.list[ReceivedInvitation]:
        """Invitaciones que te mandaron a vos."""
        return [ReceivedInvitation.from_api(i) for i in self._http.request("GET", "/organization/my-invitations")]

    def accept_invitation(self, invitation: Union[ReceivedInvitation, str]) -> Organization:
        return Organization.from_api(
            self._http.request("POST", f"/organization/{self._invited_to(invitation)}/accept-invite")
        )

    def decline_invitation(self, invitation: Union[ReceivedInvitation, str]) -> None:
        self._http.request("POST", f"/organization/{self._invited_to(invitation)}/decline-invite")

    @staticmethod
    def _invited_to(invitation: Union[ReceivedInvitation, str]) -> str:
        return segment(invitation if isinstance(invitation, str) else invitation.organization_id)
