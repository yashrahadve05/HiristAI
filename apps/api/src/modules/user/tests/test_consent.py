from sqlalchemy import func, select

from hiristai_database.models import CandidateConsentEvent, Profile
from src.modules.user.consent import allows_candidate_ai, candidate_ai_grant, may_store_candidate_ai_result


def test_consent_is_owner_scoped_versioned_and_revocable(client, headers, monkeypatch):
    monkeypatch.setenv("HIRISTAI_AI_CONSENT_VERSION", "test-v1")
    owner = headers("user_consent_owner")
    other = headers("user_consent_other")
    path = "/profile/consent"
    grant = {"kind": "ai", "version": "test-v1", "granted": True}

    assert client.get(path, headers=owner).json()["policies"]["ai"]["granted"] is None
    assert client.put(path, headers=owner, json=grant).status_code == 200
    assert client.put(path, headers=owner, json=grant).status_code == 200
    assert client.get(path, headers=other).json()["policies"]["ai"]["granted"] is None
    with client.app.state.sessions.begin() as db:
        profile = db.scalar(select(Profile).where(Profile.clerk_id == "user_consent_owner"))
        assert allows_candidate_ai(db, profile.id)
        assert db.scalar(
            select(func.count()).select_from(CandidateConsentEvent)
            .where(CandidateConsentEvent.profile_id == profile.id)
        ) == 1

    monkeypatch.setenv("HIRISTAI_AI_CONSENT_VERSION", "test-v2")
    assert client.put(path, headers=owner, json=grant).status_code == 409
    assert client.get(path, headers=owner).json()["policies"]["ai"]["granted"] is None
    with client.app.state.sessions.begin() as db:
        assert not allows_candidate_ai(db, profile.id)
    assert client.put(path, headers=owner, json={**grant, "version": "test-v2"}).status_code == 200
    result = client.put(path, headers=owner, json={**grant, "version": "test-v2", "granted": False})
    assert result.json()["granted"] is False

    with client.app.state.sessions.begin() as db:
        assert not allows_candidate_ai(db, profile.id)
        assert db.scalar(
            select(func.count()).select_from(CandidateConsentEvent)
            .where(CandidateConsentEvent.profile_id == profile.id)
        ) == 3


def test_regrant_does_not_reauthorize_in_flight_work(client, headers, monkeypatch):
    monkeypatch.setenv("HIRISTAI_AI_CONSENT_VERSION", "test-version")
    auth = headers("user_consent_regrant")
    path = "/profile/consent"
    choice = {"kind": "ai", "version": "test-version"}
    assert client.put(path, headers=auth, json={**choice, "granted": True}).is_success
    with client.app.state.sessions.begin() as db:
        profile_id = db.scalar(select(Profile.id).where(Profile.clerk_id == "user_consent_regrant"))
        grant = candidate_ai_grant(db, profile_id)
        assert grant is not None
        assert client.put(path, headers=auth, json={**choice, "granted": False}).is_success
        assert client.put(path, headers=auth, json={**choice, "granted": True}).is_success
        assert not may_store_candidate_ai_result(db, profile_id, grant)
        replacement = candidate_ai_grant(db, profile_id)
        assert replacement is not None
        assert may_store_candidate_ai_result(db, profile_id, replacement)
