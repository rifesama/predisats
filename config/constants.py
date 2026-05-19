class EventType:
    STANDARD = "standard"
    SPORTS = "sports"


class EventStatus:
    OPEN = "open"
    CLOSED = "closed"
    RESOLVED = "resolved"
    CANCELLED = "cancelled"


class BetStatus:
    PENDING = "pending"
    PAID = "paid"
    WON = "won"
    LOST = "lost"
    REFUNDED = "refunded"
    EXPIRED = "expired"


class PayoutStatus:
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ConvStates:
    # Admin: crear evento
    EVENT_TYPE = 0
    TITLE = 1
    DESCRIPTION = 2
    BET_AMOUNT = 3
    COMMISSION = 4
    ADD_OPTION = 5       # solo para 'standard'
    CONFIRM_EVENT = 6
    TEAM_A_NAME = 7      # solo para 'sports'
    TEAM_B_NAME = 8      # solo para 'sports'
    EVENT_DATE = 9

    # Admin: resolver evento deportivo
    ENTER_FINAL_SCORE = 50
    CONFIRM_SPORTS_RESULT = 51

    # User: apuesta deportiva
    SCORE_TEAM_A = 40
    SCORE_TEAM_B = 41
    SPORTS_CONFIRM = 42

    # Admin: cerrar / resultado
    SELECT_EVENT_CLOSE = 20
    SELECT_EVENT_RESULT = 21
    SELECT_WINNING_OPTION = 22

    # User: claim
    SELECT_PAYOUT = 30
    AWAITING_INVOICE = 31
