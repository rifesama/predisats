-- Predisats: soporte para eventos deportivos con predicción de marcador

ALTER TABLE events
    ADD COLUMN IF NOT EXISTS event_type VARCHAR(16) NOT NULL DEFAULT 'standard';

ALTER TABLE bets
    ADD COLUMN IF NOT EXISTS prediction VARCHAR(16) NULL;

-- option_id pasa a nullable para apuestas deportivas (no seleccionan opción, predicen marcador)
ALTER TABLE bets
    ALTER COLUMN option_id DROP NOT NULL;
