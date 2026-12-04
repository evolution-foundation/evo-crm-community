import pytest
from vetorial_agent.adapters import OpenAI
from vetorial_agent.policy import Policy
from vetorial_agent.runtime import analysis_labels
from .test_runtime import POLICY, event, rig, seed  # noqa: F401  (pytest fixture)

SLOT = "2026-11-18T17:00:00Z"
OTHER = "2026-11-19T17:00:00Z"
EMAIL = "lead@example.invalid"


def conversation(w, last):
    w.crm.context["messages"] = [
        {"role": "user", "content": "Quero agendar uma reunião, " + EMAIL},
        {"role": "assistant", "content": "Posso agendar a reunião neste horário? Convite para " + EMAIL},
        {"role": "user", "content": last},
    ]


def meetings(w):
    return [(x["status"], x["slot"]) for x in w.crm.commands if x["kind"] == "meeting"]


def book(w, c):
    seed(w, c)
    row = w.store.get("conv")
    w.calendar.slots = [SLOT, OTHER]
    w.action(row, "consultar_horarios", {"periodo": "próxima semana"})
    conversation(w, "Sim, pode agendar")
    return row, w.action(row, "agendar", {"horario": SLOT, "nome": "Lead", "email": EMAIL})


def test_booking_is_recorded_in_the_crm_once(rig):
    w, c = rig
    row, result = book(w, c)
    assert result["sucesso"]
    w.action(row, "agendar", {"horario": SLOT, "nome": "Lead", "email": EMAIL})
    assert meetings(w) == [("booked", SLOT)]


def test_reschedule_and_cancel_are_recorded(rig):
    w, c = rig
    row, _ = book(w, c)
    w.action(row, "consultar_horarios", {"periodo": "próxima semana"})
    conversation(w, "Sim, pode remarcar para o outro horário")
    assert w.action(row, "remarcar", {"email": EMAIL, "novo_horario": OTHER})["sucesso"]
    w.crm.context["messages"] = [
        {"role": "user", "content": EMAIL},
        {"role": "assistant", "content": "Posso cancelar a reunião? Tem certeza?"},
        {"role": "user", "content": "Sim, pode cancelar"},
    ]
    assert w.action(row, "cancelar", {"email": EMAIL})["sucesso"]
    assert meetings(w) == [("booked", SLOT), ("rescheduled", OTHER), ("cancelled", None)]


def test_failed_booking_records_nothing(rig):
    w, c = rig
    seed(w, c)
    conversation(w, "Sim, pode agendar")
    assert not w.action(w.store.get("conv"), "agendar", {"horario": SLOT, "nome": "L", "email": EMAIL})["sucesso"]
    assert meetings(w) == []


def test_analysis_outside_policy_is_closed_without_calling_the_model(rig):
    w, c = rig
    seed(w, c)
    w.policy = Policy("box")
    c.now += 301
    w.analyse()
    row = w.store.get("conv")
    assert w.model.calls == 0 and row["analysed"] == row["version"]


@pytest.mark.parametrize("label", ["mql-declarado", "reuniao-agendada"])
def test_analyst_never_sets_labels_that_need_proof(label):
    assert analysis_labels({"etiquetas": [label, "aguardando-lead"]}) == ["aguardando-lead"]


def audio_turn(w, c, mime="audio/opus"):
    seed(w, c, audio=True)
    w.crm.context["messages"] = [
        {"role": "assistant", "content": "Gostaria de participar?"},
        {"role": "user", "content": "", "attachments": [{"id": "a1", "mime": mime, "bytes": 10}]},
    ]
    c.now += 30


def test_unheard_audio_goes_to_a_person_and_never_asks_the_contact(rig):
    w, c = rig
    audio_turn(w, c)

    def fail(mime, data):
        raise RuntimeError("groq_status_500")

    w.model.media = fail
    for _ in range(3):
        assert w.tick()
        c.now += 20
    assert w.crm.sent == [] and w.model.calls == 0
    (handoff,) = [x for x in w.crm.commands if x["kind"] == "handoff"]
    assert "áudio" in handoff["note"]
    assert w.store.get("conv")["paused"]


def test_audio_recovers_on_retry(rig):
    w, c = rig
    audio_turn(w, c)
    answers = iter([RuntimeError("groq_status_500"), "não tenho interesse"])

    def media(mime, data):
        value = next(answers)
        if isinstance(value, Exception):
            raise value
        return value

    w.model.media = media
    w.tick()
    c.now += 20
    w.tick()
    assert w.model.contexts[-1]["messages"][-1]["media_text"] == ["não tenho interesse"]
    assert w.crm.sent


@pytest.mark.parametrize("mime", ["audio/opus", "audio/ogg; codecs=opus", "audio/ogg"])
def test_whatsapp_voice_note_types_are_transcribed(mime):
    seen = []

    class Speech:
        def transcribe(self, kind, raw):
            seen.append(kind)
            return "oi"

    model = OpenAI("k" * 40, "m", project="proj_test", transcription=Speech())
    assert model.media(mime, "T2dnUw==") == "oi"
    assert seen == ["audio/ogg"]


def mid_send(w, c, kind="incoming", floor=1):
    """Something happens right after the first block of the reply goes out."""
    seed(w, c)
    w.crm.context["messages"] = [{"id": "u1", "role": "user", "content": "Sou ginecologista"}]
    original = w.crm.command

    def command(ident, version, key, k, **payload):
        # The real CRM accepts the older version while only the contact wrote.
        current, hook = w.crm.context["version"], w.crm.hook
        w.crm.context["version"], w.crm.hook = version, None
        result = original(ident, version, key, k, **payload)
        w.crm.context["version"], w.crm.hook = current, hook
        if hook:
            hook(k)
        return result

    w.crm.command = command

    def hook(k):
        if k == "send" and len(w.crm.sent) == 1:
            w.crm.context["messages"] += [
                {"id": "a1", "role": "assistant", "content": "Olá"},
                {"id": "u2", "role": "user", "content": "Em São Paulo"},
            ]
            w.crm.context.update(version=2, reply_floor=floor, paused=kind == "human")
            w.store.ingest(event(2, kind=kind), POLICY, c())

    w.crm.hook = hook
    c.now += 20
    assert w.tick()


def test_new_message_during_sending_waits_for_the_rest_then_gets_its_own_reply(rig):
    w, c = rig
    mid_send(w, c)
    assert w.crm.sent == ["Olá", "Como está a captação?"]
    w.crm.context["messages"].append({"id": "a2", "role": "assistant", "content": "Como está a captação?"})
    w.model.output = {"acao": "responder", "mensagens": ["São Paulo, ótimo"], "motivo_interno": "t"}
    c.now += 20
    assert w.tick()
    assert w.model.contexts[-1]["messages"][-1]["id"] == "u2"
    assert w.crm.sent[-1] == "São Paulo, ótimo"
    c.now += 60
    assert not w.tick() and w.model.calls == 2


def test_a_person_taking_over_still_stops_the_remaining_blocks(rig):
    w, c = rig
    mid_send(w, c, kind="human", floor=2)
    assert w.crm.sent == ["Olá"]
    c.now += 60
    assert not w.tick()


def test_crm_refusing_the_older_reply_drops_it_and_answers_the_new_message(rig):
    w, c = rig
    mid_send(w, c, floor=2)
    assert w.crm.sent == ["Olá"]
    assert w.store.get("conv")["draft"] is None
