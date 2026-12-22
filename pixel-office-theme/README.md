# Pixel Office — Tema Cyberpunk 2077 (Night City)

Overlay visual versionado para **OpenCode Pixel Office**. El instalador copia
`pixel-office-theme/dist/` sobre `~/.opencode/pixel-office/client/dist/` después
de instalar el paquete npm `opencode-pixel-office`, de modo que el tema se aplica
en instalaciones nuevas sin depender de la copia local ignorada por Git.

## Paleta

| Uso | Color |
| --- | --- |
| Fondo / paneles | `#05060D`, `#0B0E1A`, `#111528` |
| Amarillo señal | `#FCEE0A` |
| Cian neón | `#00F0FF` |
| Magenta | `#FF2A6D` |
| Violeta | `#B026FF` |
| Naranja | `#FF9F1C` |
| Verde lima | `#A8FF3E` |

## Colores por agente

| Agente | Color |
| --- | --- |
| `operations-director` | `#FCEE0A` |
| `systems-engineer` | `#00F0FF` |
| `security-engineer` | `#FF2A6D` |
| `penetration-tester` | `#FF9F1C` |
| `database-engineer` | `#00E5A0` |
| `development-engineer` | `#2A7FFF` |
| `social-engineering-specialist` | `#A8FF3E` |
| `reporting-engineer` | `#B026FF` |
| `prompt-engineer` | `#FF5CC8` |
| `forensic-engineer` | `#D6D9E0` |
| `ir-engineer` | `#FF3B30` |
| `cloud-engineer` | `#5EEAD4` |
| `malware-analyst` | `#FFD166` |

Los mismos valores están en el front-matter `color` de `agents/*.md` y en
`opencode-pixel-office/client/src/displayLabels.ts` (`AGENT_COLORS`).

## Contenido

- `dist/`: build de producción de Pixel Office con el tema aplicado (HTML, CSS,
  JS y sprites).
- `tools/recolor_office.py`: script reproducible que recolorea `office.png`
  original a la paleta nocturna. Uso:
  `python3 tools/recolor_office.py <office-original.png> <office-cyber.png>`.

## Reconstrucción

El cliente se edita en la copia local `opencode-pixel-office/client/src/` y se
compila con:

```bash
cd opencode-pixel-office
npm run build:client
```

Después se sincroniza el resultado:

```bash
rm -rf pixel-office-theme/dist
cp -r opencode-pixel-office/client/dist pixel-office-theme/dist
```

El instalador (`scripts/install_office.mjs`, `scripts/install.sh` y
`scripts/install.ps1`) aplica este overlay automáticamente si existe.
