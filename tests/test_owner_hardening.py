import asyncio
from dataclasses import replace

import pytest

from youtube_studio_mcp.api.client import ApiClient
from youtube_studio_mcp.config import SCOPE_PROFILES
from youtube_studio_mcp.errors import YouTubeStudioError
from youtube_studio_mcp.mcp_server import READ_ONLY_TOOLS, build_server
from youtube_studio_mcp.quota import QuotaLedger


def test_owner_profile_is_nonfinancial():
    assert not any("monetary" in s for s in SCOPE_PROFILES["captions-analytics"])
    assert "https://www.googleapis.com/auth/youtube.force-ssl" in SCOPE_PROFILES["captions"]


def test_read_only_surface_excludes_mutating_tools(settings):
    server = build_server(replace(settings, read_only=True))

    async def tools():
        return {tool.name for tool in await server.list_tools()}

    assert asyncio.run(tools()) == READ_ONLY_TOOLS


def test_daily_limit_blocks_before_call(settings):
    s = replace(settings, read_only=True, daily_general_limit=250)
    ledger = QuotaLedger(s.quota_db_path)
    ledger.record("general", "captions.list", 50)
    ledger.record("general", "captions.download", 200)
    api = ApiClient(s, ledger)

    class Never:
        def execute(self, **_kw):
            raise AssertionError("request must not execute")

    with pytest.raises(YouTubeStudioError, match="quota safety limit"):
        api.execute("videos.list", Never())


def test_caption_and_video_ownership(settings, monkeypatch):
    s = replace(settings, read_only=True)
    api = ApiClient(s, QuotaLedger(s.quota_db_path))
    monkeypatch.setattr(api, "channel_id", lambda: "own-channel")
    monkeypatch.setattr(
        api, "fetch_videos", lambda _: [{"id": "video", "snippet": {"channelId": "other-channel"}}]
    )
    with pytest.raises(YouTubeStudioError, match="does not belong"):
        api.require_owned_video("video")
    monkeypatch.setattr(
        api, "fetch_videos", lambda _: [{"id": "video", "snippet": {"channelId": "own-channel"}}]
    )
    assert api.require_owned_video("video")["id"] == "video"
