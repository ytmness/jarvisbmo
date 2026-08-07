# Dispositivos de audio

## Enumeración

Backend `sounddevice` lista entradas/salidas con:

- `name`, `host_api`, canales, sample rate
- `signature` estable: hash corto + clave canónica
- `index_hint` solo como pista de apertura, nunca como identidad persistente

## Selección

1. Signature configurada / pedida
2. Fallback al primer dispositivo de entrada disponible

API: `GET /v1/audio/devices`, `POST /v1/audio/devices/select`  
CLI: `jarvis-diag audio-devices`, `audio-select`
