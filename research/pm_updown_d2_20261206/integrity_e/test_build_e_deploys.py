import build_e_deploys as b

DEP = [
    {"commit": {"id": "A"}, "startedAt": "2026-12-05T07:15:07Z", "finishedAt": "2026-12-05T07:15:53Z", "status": "deactivated"},
    {"commit": {"id": "B"}, "startedAt": "2026-12-10T10:00:00Z", "finishedAt": "2026-12-10T10:01:00Z", "status": "deactivated"},
    {"commit": {"id": "A"}, "startedAt": "2026-12-12T10:00:00Z", "finishedAt": "2026-12-12T10:01:00Z", "status": "live"},
]
EV = [
    {"id": "1", "type": "deploy_started", "timestamp": "2026-12-07T22:59:59Z"},  # mimo E0-1h
    {"id": "2", "type": "deploy_started", "timestamp": "2026-12-07T23:00:00Z"},  # hranice
    {"id": "3", "type": "zero_downtime_redeploy_started", "timestamp": "2026-12-13T12:00:00.123456789Z"},
    {"id": "4", "type": "build_started", "timestamp": "2026-12-13T12:00:00Z"},  # nepočítá se
    {"id": "5", "type": "server_restarted", "timestamp": "2026-12-15T01:00:01Z"},  # mimo E1+1h
]


def diff(a, b, repo):
    return a != b


def test_rollback_masks_change_but_intermediate_catches_it():
    r = b.build(EV, DEP, "2026-12-15T01:00:00Z", differ=diff)
    assert r["commit_start"] == "A" and r["commit_end"] == "A"
    assert r["instant_pair_code_changed"] is False
    assert r["any_intermediate_code_change"] is True
    assert r["integrity_verdict"] == "INVALID_RUN"


def test_window_bounds_and_types():
    r = b.build(EV, DEP, "2026-12-15T01:00:00Z", differ=diff)
    assert [e["id"] for e in r["events"]] == ["2", "3"]
    assert r["complete"] is True


def test_preliminary_flag():
    r = b.build(EV, DEP, "2026-12-14T23:04:21Z", differ=diff)
    assert r["complete"] is False


def test_no_change_ok():
    r = b.build([], DEP[:1], "2026-12-15T02:00:00Z", differ=diff)
    assert r["integrity_verdict"] == "OK" and r["deploy_ts"] == []
