from datetime import datetime, timedelta, timezone

from daily_reports.domain.services import tokens

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)


def test_generate_and_hash():
    plaintext, token_hash = tokens.generate()
    assert token_hash == tokens.hash_token(plaintext)
    assert len(token_hash) == 64
    assert tokens.generate()[0] != plaintext


async def test_issue_stores_only_hash(session):
    token, plaintext = await tokens.issue(session, "claude", NOW + timedelta(days=1))
    assert token.token_hash == tokens.hash_token(plaintext)
    assert token.token_hash != plaintext


async def test_verify_valid_sets_last_used(session):
    token, plaintext = await tokens.issue(session, "claude", NOW + timedelta(days=1))
    assert token.last_used_at is None
    verified = await tokens.verify(session, plaintext, NOW)
    assert verified.id == token.id
    assert verified.last_used_at == NOW


async def test_verify_expired(session):
    _, plaintext = await tokens.issue(session, "claude", NOW)
    assert await tokens.verify(session, plaintext, NOW) is None
    assert await tokens.verify(session, plaintext, NOW + timedelta(seconds=1)) is None
    assert await tokens.verify(session, plaintext, NOW - timedelta(seconds=1)) is not None


async def test_verify_revoked(session):
    token, plaintext = await tokens.issue(session, "claude", NOW + timedelta(days=1))
    await tokens.revoke(session, token.id, NOW)
    assert await tokens.verify(session, plaintext, NOW) is None


async def test_verify_unknown(session):
    assert await tokens.verify(session, "nope", NOW) is None


async def test_revoke_keeps_first_timestamp(session):
    token, _ = await tokens.issue(session, "claude", NOW + timedelta(days=1))
    await tokens.revoke(session, token.id, NOW)
    await tokens.revoke(session, token.id, NOW + timedelta(hours=1))
    assert token.revoked_at == NOW
    await tokens.revoke(session, 999, NOW)
