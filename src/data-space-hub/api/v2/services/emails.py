"""The hub's emails. Values from applications and decisions are escaped."""
from html import escape

from api.core.settings import ProjectSettings
from api.v2.profile import profile


def _page(*paragraphs: str) -> str:
    return "".join(f"<p>{p}</p>" for p in paragraphs)


def notice(contact_name: str, subject: str, *paragraphs: str) -> tuple[str, str]:
    portal = escape(ProjectSettings.frontend_url)
    data_space = escape(profile().data_space.name)
    signed = f"Data Space Hub of the {data_space}, <a href=\"{portal}\">{portal}</a>"
    # The subject is a header: a name must not end it.
    return " ".join(subject.split()), _page(f"Dear {escape(contact_name)},", *(escape(p) for p in paragraphs), signed)


def confirmation(contact_name: str, reference: str, token: str) -> tuple[str, str]:
    data_space = escape(profile().data_space.name)
    link = f"{ProjectSettings.frontend_url.rstrip('/')}/apply/confirm?token={token}"
    return (
        f"Confirm your email address for application {reference}",
        _page(
            f"Dear {escape(contact_name)},",
            f"An application to join the {data_space} was submitted with this email address under the reference {escape(reference)}.",
            f'To confirm the address and continue the application, open <a href="{escape(link)}">{escape(link)}</a>.',
            "If you did not submit this application, ignore this email.",
        ),
    )


def applicant_account(contact_name: str, reference: str, email: str, temporary_password: str, *, active: bool = False) -> tuple[str, str]:
    """`active` for the first issuer, which is admitted before it has an account."""
    portal = escape(ProjectSettings.frontend_url)
    return (
        f"Your account for application {reference}",
        _page(
            f"Dear {escape(contact_name)},",
            f"{'' if active else 'Your email address is confirmed. '}An account has been created with which you can follow application {escape(reference)}.",
            f"Sign in at <a href=\"{portal}\">{portal}</a> as {escape(email)} with the temporary password "
            f"<code>{escape(temporary_password)}</code>. You will be asked to choose a new password.",
            "The organisation has been admitted and appointed as the issuer of the data space."
            if active
            else "Next, accept the accession agreement in the portal. The application is complete once the agreement is accepted.",
        ),
    )


def hosted_connector(contact_name: str, dashboard_url: str, username: str, temporary_password: str) -> tuple[str, str]:
    dashboard = escape(dashboard_url)
    return (
        "Your hosted connector",
        _page(
            f"Dear {escape(contact_name)},",
            "Your hosted connector has been created, together with your decentralised identifier and your wallet.",
            f"Sign in to its dashboard at <a href=\"{dashboard}\">{dashboard}</a> as {escape(username)} with the temporary password "
            f"<code>{escape(temporary_password)}</code>. You will be asked to choose a new password.",
        ),
    )
