import pytest
from vetorial_agent.policy import Policy
from vetorial_agent.runtime import analysis_labels
from .test_runtime import rig, seed  # noqa: F401  (pytest fixture)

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
