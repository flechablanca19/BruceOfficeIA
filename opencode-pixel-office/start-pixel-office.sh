#!/bin/bash
export PATH="/home/soporte/.config/nvm/versions/node/v22.23.4/bin:$PATH"
export PORT=5100
exec /home/soporte/Escritorio/BruceOfficeV1.0/opencode-pixel-office/node_modules/.bin/tsx server/index.ts
