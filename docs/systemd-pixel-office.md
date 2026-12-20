# Servicio `systemd` para OpenCode Pixel Office

Usar un servicio de usuario (`--user`) evita correr el servidor web como `root` y lo mantiene activo en segundo plano con reinicio automático en caso de fallo.

> **Nota:** en esta instalación el proceso se administra actualmente con **pm2**
> (`pm2 list` → `opencode-pixel-office`). Usa una de las dos opciones, no ambas.

## 1. Crear el archivo de servicio

```bash
mkdir -p ~/.config/systemd/user
nano ~/.config/systemd/user/opencode-pixel-office.service
```

Contenido del unit:

```ini
[Unit]
Description=OpenCode Pixel Office
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=%h/Escritorio/BruceOfficeV1.0/opencode-pixel-office
Environment=NODE_ENV=production
Environment=PORT=5100
ExecStart=/usr/bin/npm run start
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
```

## 2. Activar y arrancar

```bash
systemctl --user daemon-reload
systemctl --user enable --now opencode-pixel-office.service
systemctl --user status opencode-pixel-office.service
```

## 3. Mantenerlo activo sin sesión iniciada

```bash
sudo loginctl enable-linger "$USER"
```

## 4. Verificación

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5100/
```

Debe devolver `200`.
