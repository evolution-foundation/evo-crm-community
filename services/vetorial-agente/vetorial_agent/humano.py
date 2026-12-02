"""Regras determinísticas da conversa: nada disto fica no prompt.

O prompt cuida de julgamento e voz. Tudo o que é regra (saudação por horário,
como se fala uma data, quais horários vale oferecer) mora aqui, em um lugar só.
A regra de saudação é a mesma do Typebot do material AMH (04–11, 12–17, 18–03).
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

SAUDACOES = ((4, 12, "Bom dia"), (12, 18, "Boa tarde"))
SAUDACAO_NOITE = "Boa noite"
PARTES_DO_DIA = ((0, 12, "manhã"), (12, 18, "tarde"), (18, 24, "noite"))
SEMANA = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")
OPCOES_MAXIMAS = 3
FOLGA_ENTRE_OPCOES = timedelta(hours=2)


def saudacao(agora):
    for inicio, fim, texto in SAUDACOES:
        if inicio <= agora.hour < fim:
            return texto
    return SAUDACAO_NOITE


def parte_do_dia(dt):
    return next(nome for inicio, fim, nome in PARTES_DO_DIA if inicio <= dt.hour < fim)


def hora_falada(dt):
    return f"{dt.hour}h" if dt.minute == 0 else f"{dt.hour}h{dt.minute:02d}"


def dia_falado(dt, hoje):
    """'hoje', 'amanhã (02/12)', 'quinta-feira (03/12)'."""
    dias = (dt.date() - hoje.date()).days
    if dias == 0:
        return "hoje"
    data = f"{dt.day:02d}/{dt.month:02d}"
    if dias == 1:
        return f"amanhã ({data})"
    return f"{SEMANA[dt.weekday()]} ({data})"


def quando(dt, hoje):
    return f"{dia_falado(dt, hoje)} às {hora_falada(dt)}"


def _local(iso, tz):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZoneInfo(tz))


def filtrar_parte_do_dia(slots, parte, tz):
    if parte is None:
        return list(slots)
    return [s for s in slots if parte_do_dia(_local(s, tz)) == parte]


def escolher_opcoes(slots, tz, maximo=OPCOES_MAXIMAS):
    """Poucas opções com formas diferentes (outro dia ou outro período), nunca horários colados.

    Primeiro um horário de cada dia e período, na ordem. Se não houver variedade
    (um dia só, um período só), completa com horários separados por pelo menos 2h.
    """
    locais = sorted((_local(s, tz), s) for s in slots)
    escolhidos, vistos = [], set()
    for dt, s in locais:
        grupo = (dt.date(), parte_do_dia(dt))
        if grupo not in vistos and len(escolhidos) < maximo:
            vistos.add(grupo)
            escolhidos.append((dt, s))
    if len(escolhidos) < 2:
        for dt, s in locais:
            if len(escolhidos) >= 2:
                break
            if all(abs(dt - o) >= FOLGA_ENTRE_OPCOES for o, _ in escolhidos):
                escolhidos.append((dt, s))
    return [s for _, s in sorted(escolhidos)]


def descrever(iso, tz, agora):
    dt, hoje = _local(iso, tz), agora.astimezone(ZoneInfo(tz))
    return {"dia": dia_falado(dt, hoje), "hora": hora_falada(dt), "periodo_do_dia": parte_do_dia(dt), "quando": quando(dt, hoje)}
