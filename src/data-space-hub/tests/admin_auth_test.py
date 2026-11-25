"""Script access to admin endpoints: the API key works only when configured, and never makes them public."""
from unittest.mock import patch

import pytest

from api.exceptions.registration_service_exceptions import UnauthorizedException
from api.services import helper


@pytest.mark.asyncio
async def test_configured_api_key_admits_a_script():
    with patch.object(helper.ProjectSettings, "dsh_api_key", "secret"):
        assert await helper.require_admin_or_api_key(authorization=None, x_api_key="secret") is None


@pytest.mark.asyncio
@pytest.mark.parametrize("configured, sent", [("secret", "wrong"), (None, "anything"), ("", "")])
async def test_without_a_valid_key_an_admin_token_is_required(configured, sent):
    with patch.object(helper.ProjectSettings, "dsh_api_key", configured):
        with pytest.raises(UnauthorizedException):
            await helper.require_admin_or_api_key(authorization=None, x_api_key=sent)


@pytest.mark.asyncio
async def test_an_admin_token_still_works():
    with patch.object(helper.ProjectSettings, "dsh_api_key", None), \
            patch.object(helper.keycloak_service, "require_admin") as require_admin:
        await helper.require_admin_or_api_key(authorization="Bearer admin-token", x_api_key=None)
    require_admin.assert_called_once_with("admin-token")
