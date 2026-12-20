# Configuración SSH hacia el host Kali Linux (MCP)

Guía para crear la llave dedicada que usa el MCP `kali-linux` y habilitar
acceso SSH sin contraseña.

> Ajusta `KALI_USER`, `KALI_HOST` y el puerto a los valores de tu entorno.
> En los ejemplos se usa `kali@192.168.68.102` y el puerto `22`.

## 1. Generar la llave dedicada

```bash
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_kali -N "" -C "opencode-kali-mcp"
chmod 600 ~/.ssh/id_ed25519_kali
```

## 2. Copiar la llave pública al host Kali

```bash
ssh-copy-id -i ~/.ssh/id_ed25519_kali.pub -p 22 \
  -o StrictHostKeyChecking=yes \
  -o UpdateHostKeys=no \
  -o UserKnownHostsFile="$HOME/.config/bruceoffice/kali-known_hosts" \
  kali@192.168.68.102
```

## 3. Probar la conexión en modo no interactivo

```bash
ssh -i ~/.ssh/id_ed25519_kali -p 22 \
  -o BatchMode=yes \
  -o StrictHostKeyChecking=yes \
  -o UpdateHostKeys=no \
  -o UserKnownHostsFile="$HOME/.config/bruceoffice/kali-known_hosts" \
  kali@192.168.68.102 "uname -a && whoami"
```

## 4. Referencia en el entorno

Configura las variables en `.env` (nunca las subas al repositorio):

```dotenv
KALI_HOST=192.168.68.102
KALI_SSH_PORT=22
KALI_SSH_USER=kali
KALI_SSH_KEY_PATH=/home/tu_usuario/.ssh/id_ed25519_kali
```

Consulta `.env.example` para el resto de variables del proyecto.
