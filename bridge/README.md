# Puente OpenWebUI ↔ OpenCode

Permite chatear desde **OpenWebUI** con el agente **`admin-general`** de OpenCode,
que a su vez puede usar las herramientas del MCP `kali-linux`.

## Arquitectura

```text
Navegador
   │  http://127.0.0.1:8090
   ▼
OpenWebUI (contenedor, red host)
   │  OpenAI API compatible · http://localhost:5050/v1
   ▼
Bridge (Node.js, pm2)  ← este directorio
   │  API HTTP de OpenCode · http://127.0.0.1:<puerto dinámico>
   ▼
OpenCode · agente admin-general · modelo openrouter/z-ai/glm-5.3:free
   │  MCP (stdio por SSH)
   ▼
Kali Linux 192.168.68.102 · API 127.0.0.1:5000
```

OpenWebUI ya estaba configurado con:

```text
OPENAI_API_BASE_URL=http://localhost:5050/v1
OPENAI_API_KEY=<inyectada por entorno>
ENABLE_OPENAI_API=true
HOST=127.0.0.1
```

El bridge implementa los endpoints que OpenWebUI necesita:

| Endpoint | Uso |
|---|---|
| `GET /health` | Estado del bridge y de OpenCode |
| `GET /v1/models` | Expone el modelo `admin-general` |
| `POST /v1/chat/completions` | Chat con y sin streaming |

Cada conversación de OpenWebUI se mapea a una sesión de OpenCode en
`config/openwebui-sessions.json` (permisos `600`). Así el agente conserva el
contexto entre mensajes del mismo chat.

## Gestión con pm2

```bash
cd /ruta/a/BruceOfficeV1.0/bridge

pm2 start openwebui-opencode-bridge.mjs --name openwebui-opencode-bridge --time
pm2 restart openwebui-opencode-bridge
pm2 logs openwebui-opencode-bridge --lines 50
pm2 save
```

Pruebas locales del bridge (sin dependencias externas, Node ≥ 20):

```bash
cd /ruta/a/BruceOfficeV1.0/bridge
npm test            # equivale a: node --test test/bridge.test.mjs
npm run check       # equivale a: node --check openwebui-opencode-bridge.mjs
```

El arranque automático está cubierto por el servicio de usuario
`~/.config/systemd/user/pm2-soporte.service`, que ejecuta `pm2 resurrect`
al iniciar sesión/arrancar el equipo (linger activo).

```bash
systemctl --user status pm2-soporte
systemctl --user restart pm2-soporte
```

## Verificación rápida

```bash
curl -s http://127.0.0.1:5050/health
curl -s http://127.0.0.1:5050/v1/models \
  -H "Authorization: Bearer $BRIDGE_API_KEY"

curl -s http://127.0.0.1:5050/v1/chat/completions \
  -H "Authorization: Bearer $BRIDGE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"admin-general","messages":[{"role":"user","content":"Responde únicamente: OK"}],"stream":false}'

curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8090/
```

## Variables de entorno

| Variable | Default | Descripción |
|---|---|---|
| `BRIDGE_PORT` | `5050` | Puerto del bridge |
| `BRIDGE_HOST` | `127.0.0.1` | Interfaz de escucha |
| `BRIDGE_API_KEY` | requerida, ≥32 caracteres, sin default | Debe coincidir con `OPENAI_API_KEY` de OpenWebUI |
| `BRIDGE_CORS_ORIGINS` | `http://127.0.0.1:8090,http://localhost:8090` | Orígenes CORS permitidos exactos, separados por comas (vacío = ninguno) |
| `OPENCODE_AGENT` | `admin-general` | Agente que atiende el chat |
| `OPENCODE_MODEL_PROVIDER` | `openrouter` | Proveedor del modelo |
| `OPENCODE_MODEL_ID` | `z-ai/glm-5.3:free` | Modelo del agente |
| `OPENCODE_DIRECTORY` | raíz del repositorio (directorio padre de `bridge/`) | Directorio de trabajo |
| `OPENCODE_BASE_URL` | autodetectado | Fuerza la URL del servicio OpenCode |
| `OPENCODE_PASSWORD` | leído de `service.json` | Contraseña Basic de OpenCode |
| `OPENCODE_CLI` | `/opt/OpenCode/resources/opencode-cli` | Binario para `opencode service status` |
| `OPENCODE_SERVICE_JSON` | `~/.config/opencode/service.json` | Archivo con la contraseña de OpenCode |
| `SESSIONS_FILE` | `<OPENCODE_DIRECTORY>/config/openwebui-sessions.json` | Mapeo de chats OpenWebUI ↔ sesiones OpenCode (permisos 0600) |
| `WAIT_TIMEOUT_MS` | `600000` | Espera máxima por respuesta del agente |
| `ANSWER_RETRIES` | `20` | Reintentos al consultar la respuesta del agente |

## Notas

- El bridge escucha **solo en `127.0.0.1`**; no se expone a la red.
- OpenWebUI usa una cola de tareas en segundo plano. En respuestas muy largas
  (más de ~60 s) la interfaz puede no refrescar sola: recargar el chat muestra
  la respuesta, que sí quedó guardada.
- Las tareas de OpenWebUI (título, etiquetas, sugerencias) usan el mismo modelo
  expuesto, por lo que también pasan por `admin-general`.
- Si OpenCode devuelve `401 User not found`, la credencial guardada de OpenRouter
  es distinta de la API key válida. Revisar `opencode auth list` y el provider
  `openrouter` de `~/.config/opencode/opencode.json`.
- El puerto del servicio OpenCode es dinámico. El bridge lo descubre con
  `opencode service status` y reintenta si cambia.
