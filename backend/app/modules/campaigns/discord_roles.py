"""Discord guild-role check shared by campaign join and MCP consent.

Maps a Discord member's guild roles onto an app role for one campaign (see
resolve_campaign_role). Roles are read with the user's own OAuth token when there is one,
so the campaign's server does not need the bot.
"""
from typing import List, Optional, Set

import httpx


class GuildMemberNotFound(Exception):
    """The user is not a member of the campaign's Discord server."""


class GuildLookupFailed(Exception):
    """Discord did not answer the membership lookup."""


def parse_admin_role_names(raw) -> Set[str]:
    """Turns the comma-separated ADMIN_DISCORD_ROLE_NAMES setting into a lowercase set."""
    if not isinstance(raw, str):
        return set()
    return {name.strip().lower() for name in raw.split(",") if name.strip()}


async def roles_contain_admin_name(
    client: httpx.AsyncClient,
    guild_id: str,
    member_role_ids: List[str],
    bot_token: str,
    admin_role_names: Set[str],
) -> bool:
    """True if any of the member's roles has one of the configured admin role names."""
    if not member_role_ids or not bot_token or not admin_role_names:
        return False
    roles_res = await client.get(
        f"https://discord.com/api/guilds/{guild_id}/roles",
        headers={"Authorization": f"Bot {bot_token}"},
    )
    if roles_res.status_code != 200:
        return False
    member_role_set = set(member_role_ids)
    for role in roles_res.json():
        if role.get("id") in member_role_set and role.get("name", "").strip().lower() in admin_role_names:
            return True
    return False


def parse_discord_ids(raw) -> Set[str]:
    """Turns the comma-separated ADMIN_DISCORD_IDS setting into a set."""
    if not isinstance(raw, str):
        return set()
    return {i.strip() for i in raw.split(",") if i.strip()}


async def fetch_member_roles(
    client: httpx.AsyncClient,
    guild_id: str,
    discord_id: str,
    *,
    user_token: Optional[str] = None,
    bot_token: Optional[str] = None,
) -> List[str]:
    """The user's role IDs in the guild.

    With ``user_token`` (the user's own OAuth token, scope ``guilds.members.read``) no bot has to be
    in the server; otherwise the bot looks the member up. Raises GuildMemberNotFound when Discord says
    the user isn't in the server, and GuildLookupFailed for any other non-200 answer.
    """
    if user_token:
        url = f"https://discord.com/api/users/@me/guilds/{guild_id}/member"
        headers = {"Authorization": f"Bearer {user_token}"}
    elif isinstance(bot_token, str) and bot_token.strip():
        url = f"https://discord.com/api/guilds/{guild_id}/members/{discord_id}"
        headers = {"Authorization": f"Bot {bot_token}"}
    else:
        raise GuildLookupFailed()
    response = await client.get(url, headers=headers)
    if response.status_code == 404:
        raise GuildMemberNotFound()
    if response.status_code != 200:
        raise GuildLookupFailed()
    return response.json().get("roles", [])


async def resolve_campaign_role(
    client: httpx.AsyncClient,
    campaign,
    discord_id: str,
    bot_token,
    admin_role_names: Set[str],
    *,
    user_token: Optional[str] = None,
    site_admin_ids: Set[str] = frozenset(),
) -> Optional[str]:
    """Returns ``"admin"``, ``"player"`` or None for this user in this campaign.

    - admin: a site admin (ADMIN_DISCORD_IDS), a holder of ``dm_role_id``, or, when ``dm_role_id`` is
      unset and a bot is configured, a holder of a role named in ADMIN_DISCORD_ROLE_NAMES.
    - player: a holder of ``player_role_id``; when ``player_role_id`` is unset, any server member.

    Membership is always checked live (see fetch_member_roles). The caller owns ``client``.
    """
    roles = await fetch_member_roles(
        client, campaign.discord_guild_id, discord_id, user_token=user_token, bot_token=bot_token
    )

    if discord_id in site_admin_ids:
        return "admin"
    if campaign.dm_role_id and campaign.dm_role_id in roles:
        return "admin"
    if not campaign.dm_role_id and isinstance(bot_token, str) and bot_token.strip():
        if await roles_contain_admin_name(
            client, campaign.discord_guild_id, roles, bot_token, admin_role_names
        ):
            return "admin"
    if not campaign.player_role_id or campaign.player_role_id in roles:
        return "player"
    return None
