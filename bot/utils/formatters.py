from models.event import Event
from models.bet import Bet
from models.payout import Payout
from config.constants import EventStatus, BetStatus, PayoutStatus


def fmt_sats(sats: int) -> str:
    return f"{sats:,} sats"


def fmt_event_summary(event: Event) -> str:
    status_emoji = {
        EventStatus.OPEN: "🟢",
        EventStatus.CLOSED: "🔒",
        EventStatus.RESOLVED: "✅",
        EventStatus.CANCELLED: "❌",
    }.get(event.status, "❓")

    lines = [
        f"{status_emoji} *{event.title}*",
        f"💰 Apuesta: {fmt_sats(event.bet_amount_sats)}",
        f"💸 Comisión: {event.commission_pct:.0f}%",
    ]
    if event.description:
        lines.append(f"\n_{event.description}_")
    return "\n".join(lines)


def fmt_event_detail(event: Event) -> str:
    status_emoji = {
        EventStatus.OPEN: "🟢",
        EventStatus.CLOSED: "🔒",
        EventStatus.RESOLVED: "✅",
        EventStatus.CANCELLED: "❌",
    }.get(event.status, "❓")

    lines = [f"{status_emoji} *{event.title}*", ""]

    lines.append(f"📅 Inicio: {event.created_at.strftime('%d/%m/%Y %H:%M')}")
    if event.event_date:
        lines.append(f"📅 Cierre: {event.event_date.strftime('%d/%m/%Y %H:%M')}")
    lines.append(f"💰 Apuesta: {fmt_sats(event.bet_amount_sats)}")

    if event.description:
        lines.append(f"\n{event.description}")

    if event.options:
        total_pool = sum(o.total_sats for o in event.options)
        lines.append("\n📊 *Opciones:*\n")
        for opt in event.options:
            lines.append(f"• {opt.title}\n{opt.total_bets_count} predicción(es) | {fmt_sats(opt.total_sats)}")
        lines.append(f"\n🏦 Bote total: {fmt_sats(total_pool)}")

    lines.append(f"\n💸 Comisión admin: {event.commission_pct:.0f}%")

    return "\n".join(lines)


def fmt_bet_history_row(bet: Bet) -> str:
    status_map = {
        BetStatus.PENDING: "⏳ Pendiente",
        BetStatus.PAID: "💼 Activa",
        BetStatus.WON: "🏆 Ganada",
        BetStatus.LOST: "❌ Perdida",
        BetStatus.REFUNDED: "↩️ Reembolsada",
        BetStatus.EXPIRED: "⌛ Expirada",
    }
    status_label = status_map.get(bet.status, bet.status)
    event_title = bet.event.title if bet.event else "—"
    event_id = bet.event_id or "—"

    if bet.option is None and bet.prediction:
        opts = bet.event.options if bet.event else []
        team_a = opts[0].title if len(opts) > 0 else "Equipo A"
        team_b = opts[1].title if len(opts) > 1 else "Equipo B"
        parts = bet.prediction.split("-", 1)
        score_a = parts[0] if parts else "?"
        score_b = parts[1] if len(parts) > 1 else "?"
        option_display = f"{team_a} {score_a} | {team_b} {score_b}"
    else:
        option_display = bet.option.title if bet.option else "—"

    purchase_date = bet.paid_at or bet.created_at
    date_str = purchase_date.strftime("%d/%m/%Y %H:%M") if purchase_date else "—"

    return (
        f"• *{event_title} ID {event_id}*\n"
        f"  Opción: {option_display}\n"
        f"  Costo: {fmt_sats(bet.amount_sats)}\n"
        f"  Compra: {date_str}\n"
        f"  Estado: {status_label}"
    )


def fmt_payout_row(payout: Payout) -> str:
    event_title = payout.bet.event.title if payout.bet and payout.bet.event else "—"
    return f"🎁 {event_title} — {fmt_sats(payout.amount_sats)}"
