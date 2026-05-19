# PrediSats 🎯⚡

Bot de Telegram para predicciones deportivas y de eventos con Bitcoin vía Lightning Network. Los usuarios predicen satoshis, los ganadores se reparten el bote proporcional a su predicción menos la comisión del administrador.

---

## Características

- **Dos tipos de eventos:**
  - ⚽ **Partido** — el usuario predice el marcador exacto (ej: 2-1)
  - 🎯 **Otros** — el usuario elige entre opciones predefinidas (ej: candidato ganador)
- Pagos vía **Lightning Network** con QR automático
- Panel de administración completo (crear, cerrar, resolver, cancelar eventos)
- Notificación automática al admin con lista de ganadores al resolver un evento
- Historial detallado de predicciones por usuario (últimas 10)
- Estadísticas de predicciones por evento (disponible en eventos tipo partido)
- Ranking de mejores predictores
- Reembolso automático si el evento es cancelado
- Términos y condiciones integrados (`/term`)

---

## Comandos de usuario

| Comando | Descripción |
|---------|-------------|
| `/start` | Menú principal |
| `/events` | Ver eventos abiertos y hacer una predicción |
| `/history` | Últimas 10 predicciones del usuario |
| `/ranking` | Top predictores |
| `/claim` | Cobrar premio pendiente vía Lightning |
| `/term` | Términos y condiciones |
| `/exit` | Salir del asistente de predicción (eventos tipo partido) |

---

## Comandos de administrador

| Comando | Descripción |
|---------|-------------|
| `/newevent` | Crear un nuevo evento (wizard paso a paso) |
| `/adminevents` | Panel de gestión: cerrar, resolver, cancelar eventos y ver estadísticas |

---

## Flujo principal

### Predicción estándar (Otros)
1. Usuario entra a `/events` → selecciona evento → elige opción
2. Bot genera factura Lightning → muestra bolt11 + QR
3. Usuario paga la factura en su billetera
4. El monitor de pagos confirma el pago cada 30 s
5. Al resolver el evento, el bot notifica a los ganadores y envía al admin la lista detallada de ganadores
6. Ganador usa `/claim` y pega su factura Lightning para cobrar

### Predicción tipo Partido
1. Usuario selecciona el evento → pulsa "⚽ Hacer predicción"
2. Bot pregunta goles del Equipo A (0–21) y luego del Equipo B  
   _(escribe `/exit` en cualquier momento para cancelar)_
3. Usuario confirma la predicción → bot genera factura Lightning
4. El monitor confirma el pago
5. Admin ingresa el resultado final → bot calcula ganadores por marcador exacto y notifica al admin con la lista de ganadores
6. Ganadores cobran con `/claim`

---

## Lógica del bote

```
bote_total     = suma de todas las predicciones pagadas
comisión       = bote_total × commission_pct / 100
bote_neto      = bote_total − comisión
pago_ganador   = bote_neto × (predicción_del_ganador / suma_predicciones_ganadoras)
```

Si nadie acierta → el bote queda en la casa (no se crean Payouts).

---

## Historial de predicciones (`/history`)

Muestra las últimas 10 predicciones del usuario con el siguiente formato:

```
• Presidencia colombia ID 17
  Opción: Abelardo
  Costo: 21 sats
  Compra: 18/05/2026 09:30
  Estado: 💼 Activa

• Primer partido mundial ID 15
  Opción: Barcelona 1 | Italia 2
  Costo: 21 sats
  Compra: 17/05/2026 14:00
  Estado: 🏆 Ganada
```

---

## Estructura del proyecto

```
predisats/
├── bot/
│   ├── handlers/
│   │   ├── admin/
│   │   │   ├── create_event.py     # Wizard para crear eventos
│   │   │   └── manage_events.py    # Panel admin: cerrar, resolver, stats
│   │   ├── claim.py                # Flujo de cobro de premios
│   │   ├── events.py               # Listado, detalle, predicciones y estadísticas
│   │   ├── history.py              # Historial del usuario
│   │   ├── ranking.py              # Ranking de usuarios
│   │   ├── start.py                # /start y menú principal
│   │   └── terms.py                # Términos y condiciones (/term)
│   ├── utils/
│   │   ├── decorators.py           # @require_user, @require_admin
│   │   ├── formatters.py           # Formateadores de mensajes
│   │   └── qr.py                   # Generador de QR para facturas
│   └── main.py                     # Entry point, registro de handlers
├── config/
│   ├── constants.py                # Enums: EventType, BetStatus, ConvStates…
│   └── settings.py                 # Variables de entorno (pydantic-settings)
├── infrastructure/
│   └── lnbits/
│       └── client.py               # Cliente REST para LNbits
├── models/
│   ├── base.py                     # SessionLocal, Base
│   ├── bet.py                      # Modelo Bet
│   ├── event.py                    # Modelo Event
│   ├── option.py                   # Modelo Option
│   ├── payout.py                   # Modelo Payout
│   └── user.py                     # Modelo User
├── monitoring/
│   └── payment_monitor.py          # APScheduler: confirmar pagos y expirar facturas
├── services/
│   ├── bet_service.py              # Crear predicción, confirmar pago, estadísticas
│   ├── event_service.py            # CRUD de eventos
│   └── payout_service.py           # Resolver eventos, calcular y pagar premios
├── scripts/
│   ├── init_db.py                  # Crear tablas en la base de datos
│   └── add_admin.py                # Registrar un usuario como administrador
└── requirements.txt
```

---

## Instalación

```bash
# 1. Clonar el repositorio
git clone <repo-url>
cd predisats

# 2. Crear entorno virtual
python3.11 -m venv venv
source venv/bin/activate

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar variables de entorno
cp .env.example .env
# Editar .env con tus valores

# 5. Crear la base de datos
createdb predisats_db
python scripts/init_db.py

# 6. Agregar administrador
python scripts/add_admin.py <TELEGRAM_ID>

# 7. Ejecutar el bot
python bot/main.py
```

---

## Variables de entorno

| Variable | Descripción |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | Token del bot de Telegram |
| `DATABASE_URL` | URL de conexión PostgreSQL |
| `LNBITS_URL` | URL de tu instancia LNbits |
| `LNBITS_ADMIN_KEY` | Admin key de LNbits |
| `LNBITS_INVOICE_KEY` | Invoice key de LNbits |
| `ADMIN_TELEGRAM_IDS` | IDs de Telegram de los administradores (separados por coma) |
| `DEFAULT_COMMISSION_PCT` | Comisión por defecto (%) |
| `INVOICE_EXPIRY_SECONDS` | Tiempo de expiración de facturas (default: 3600) |

---

## Base de datos

| Tabla | Descripción |
|-------|-------------|
| `users` | Usuarios registrados con stats acumuladas |
| `events` | Eventos de predicción (open → closed → resolved/cancelled) |
| `options` | Opciones de cada evento con contadores de predicciones |
| `bets` | Predicciones individuales (pending → paid → won/lost/expired) |
| `payouts` | Premios pendientes de cobro por los ganadores |

---

## Requisitos

- Python 3.11+
- PostgreSQL
- Instancia de [LNbits](https://lnbits.com) con acceso a admin key y invoice key
