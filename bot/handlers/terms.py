from telegram import Update
from telegram.ext import ContextTypes

TERMS_TEXT = """
📜 *Términos y Condiciones — PrediSats*

Al usar este bot aceptas los siguientes términos:

─────────────────────────────
*1. Naturaleza del servicio*
PrediSats es un bot de predicciones P2P con Bitcoin (satoshis) vía Lightning Network. No somos una entidad financiera regulada. Las apuestas son voluntarias y entre usuarios.

─────────────────────────────
*2. Apuestas y pagos*
• Cada apuesta requiere el pago de una factura Lightning dentro del tiempo límite (1 hora).
• Las transacciones Lightning son irreversibles. Una vez pagada la factura, la apuesta queda registrada.
• El monto de cada apuesta es fijo por evento y definido por el administrador.

─────────────────────────────
*3. Distribución del bote*
• El bote total se distribuye proporcionalmente entre los ganadores según su apuesta.
• El administrador cobra una comisión fija (visible en cada evento) antes de repartir el premio.
• Si ningún usuario acierta el resultado, el bote queda en poder de la casa.

─────────────────────────────
*4. Resolución de eventos*
• Los resultados son ingresados manualmente por el administrador.
• El bot no verifica resultados con fuentes externas. El administrador es responsable de la veracidad del resultado.
• Una vez resuelto el evento, la decisión es definitiva e irreversible.

─────────────────────────────
*5. Cancelaciones y reembolsos*
• Si el administrador cancela un evento, todas las apuestas pagadas serán reembolsadas automáticamente.
• No se emiten reembolsos por predicciones incorrectas ni por eventos ya resueltos.

─────────────────────────────
*6. Cobro de premios*
• Los ganadores deben reclamar su premio con el comando /claim.
• El pago se realiza vía Lightning Network. Debes proporcionar una factura válida por el monto exacto del premio.
• El bot no se hace responsable si el usuario no reclama su premio a tiempo.

─────────────────────────────
*7. Riesgos*
• Las transacciones en Lightning Network son irreversibles.
• El resultado de los eventos es incierto. Participa solo con fondos que estés dispuesto a perder.
• El servicio puede presentar interrupciones técnicas ajenas a nuestra voluntad.

─────────────────────────────
*8. Responsabilidades del usuario*
• No usar el bot para actividades ilegales o fraudulentas.
• Proporcionar facturas Lightning válidas al reclamar premios.
• El usuario es responsable de la custodia de su billetera Lightning.

─────────────────────────────
*9. Limitación de responsabilidad*
El equipo detrás de este bot no se hace responsable por pérdidas derivadas del uso del sistema, fallos técnicos de la red Lightning, ni por resultados desfavorables en las predicciones.

─────────────────────────────
*10. Modificaciones*
Nos reservamos el derecho de modificar estos términos en cualquier momento. El uso continuado del bot implica aceptación de los términos vigentes.

─────────────────────────────
_Al usar este bot confirmas que has leído, entendido y aceptado estos términos._
"""


async def terms_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(TERMS_TEXT, parse_mode="Markdown")
