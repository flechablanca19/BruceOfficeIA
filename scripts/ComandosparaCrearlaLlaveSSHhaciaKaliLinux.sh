# 1. Generar la llave dedicada para el MCP de Kali
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_kali -N "" -C "opencode-kali-mcp"

# 2. Asegurar permisos estrictos sobre la llave privada
chmod 600 ~/.ssh/id_ed25519_kali

# 3. Copiar la llave pública a tu máquina Kali Linux (host alineado con la config efectiva)
ssh-copy-id -i ~/.ssh/id_ed25519_kali.pub -p 22 -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o UserKnownHostsFile=/home/soporte/.config/bruceoffice/kali-known_hosts kali@192.168.68.102

# 4. Probar conexión sin contraseña en modo no interactivo
ssh -i ~/.ssh/id_ed25519_kali -p 22 -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o UserKnownHostsFile=/home/soporte/.config/bruceoffice/kali-known_hosts kali@192.168.68.102 "uname -a && whoami"