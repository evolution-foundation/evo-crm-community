"""Turning a conversation back on must never make the agent start it."""
from .test_runtime import rig, seed, event, POLICY  # noqa: F401  (pytest fixture)


def resume(w, c, version, messages):
    ev = event(version)
    ev.update(kind="resume")
    w.store.ingest(ev, POLICY, c())
    w.crm.context.update(version=version, messages=messages)


def test_nothing_is_sent_when_the_last_message_is_ours(rig):
    w, c = rig
    seed(w, c)
    resume(w, c, 2, [{"role": "user", "content": "Oi"}, {"role": "assistant", "content": "Segue a proposta"}])
    c.now += 31
    assert w.tick()
    assert w.model.calls == 0 and w.crm.sent == []
    assert w.store.get("conv")["done"] == 2


def test_a_waiting_contact_is_answered_after_turning_it_back_on(rig):
    w, c = rig
    seed(w, c)
    resume(w, c, 2, [{"role": "assistant", "content": "Oi"}, {"role": "user", "content": "Pode me ajudar?"}])
    c.now += 31
    w.tick()
    assert w.model.calls == 1 and w.crm.sent


def test_turning_back_on_does_not_queue_an_analysis(rig):
    w, c = rig
    seed(w, c)
    resume(w, c, 2, [])
    c.now += 301
    w.analyse()
    assert w.model.calls == 0


def test_an_empty_conversation_is_never_opened_by_the_agent(rig):
    w, c = rig
    seed(w, c)
    resume(w, c, 2, [])
    c.now += 31
    w.tick()
    assert w.model.calls == 0 and w.crm.sent == []
