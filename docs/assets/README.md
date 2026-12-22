# Recursos gráficos — BruceOfficeV1.0

Imágenes y diagramas de la documentación. Los archivos **SVG** son la fuente de
verdad (vectorial, tipografía Lato + DejaVu Sans Mono, paleta slate con acentos
semánticos); los **PNG @2x** se generan a partir de ellos para visores que no
renderizan SVG.

## Contenido

| Archivo | Tamaño | Uso |
| :--- | :--- | :--- |
| `banner.svg` | 1600×420 | Cabecera de `README.md` |
| `diagrams/system-overview.svg` | 1600×880 | Arquitectura general (README, `ARCHITECTURE.md`) |
| `diagrams/workflow-phases.svg` | 1600×860 | Flujo operativo por fases (README, `ARCHITECTURE.md`, `OPERACIONES.md`, `TUTORIAL.md`) |
| `diagrams/agent-team.svg` | 1600×1080 | Organigrama de los 13 agentes (README, `AGENTS.md`) |
| `diagrams/authorization-gate.svg` | 1600×850 | Gate HITL y ciclo de vida de autorizaciones (`ARCHITECTURE.md`, `SECURITY.md`, `TUTORIAL.md`) |
| `diagrams/evidence-integrity.svg` | 1600×780 | Cadena de custodia y verificación SHA-256 (`ARCHITECTURE.md`) |
| `diagrams/osint-flow.svg` | 1600×760 | OSINT pasivo y frontera de confianza (`OPERACIONES.md`) |
| `diagrams/reporting-pipeline.svg` | 1600×780 | Generación, validación y retención de informes (`ARCHITECTURE.md`, `OPERACIONES.md`) |
| `diagrams/data-model.svg` | 1800×1320 | Modelo relacional SQLite v2 (`DATABASE.md`) |
| `diagrams/quality-pipeline.svg` | 1600×790 | Calidad local, CI y cadena de suministro (`CONTRIBUTING.md`) |
| `diagrams/bridge-architecture.svg` | 1600×790 | Puente OpenWebUI ↔ OpenCode (`bridge/README.md`) |

## Convenciones visuales

- **Colores por dominio:** red `#DC2626` (HITL/seguridad), amber `#D97706`
  (ejecución/evidencia), cyan `#0891B2` (datos/OSINT), emerald `#059669`
  (verificación/informes), violet `#7C3AED` (agentes/BD), blue `#2563EB`
  (desarrollo/bridge).
- **Colores de agentes:** tomados del front-matter `color` de `agents/*.md`.
- **Formas:** tarjetas con sombra suave para componentes; rombos para decisiones;
  chinchetas (chips) para etiquetas; líneas discontinuas para relaciones
  opcionales o referencias lógicas.
- **Pie de página:** cada SVG indica su propia ruta y el módulo al que pertenece.

## Regenerar

```bash
python3 docs/assets/generator/build.py   # reescribe todos los SVG
bash docs/assets/generator/render_svg.sh # SVG → PNG @2x + optimización
```

`render_svg.sh` detecta `google-chrome`, `chromium` o `chromium-browser`; si no
está en el `PATH`, exporta `CHROME_BIN=/ruta/al/binario`. Al terminar ejecuta
`optimize_png.py`: cuantiza cada PNG a 256 colores adaptativos sin tramado
(~70 % menos de peso, de ~6,2 MB a ~1,9 MB) si Pillow está instalado; si no,
conserva el PNG de 24 bits y avisa por `stderr`.

El generador (`generator/`) es Python estándar sin dependencias externas
(`optimize_png.py` usa Pillow de forma opcional):

| Archivo | Responsabilidad |
| :--- | :--- |
| `diagram_lib.py` | Paleta, tipografía, primitivas SVG y marcadores |
| `gen_core.py` | Banner, arquitectura general y flujo por fases |
| `gen_agents_sec.py` | Agentes, gate de autorización, evidencia y OSINT |
| `gen_data_flows.py` | Modelo relacional, informes, calidad y bridge |
| `build.py` | Ejecuta los tres generadores en orden |
| `render_svg.sh` | Render headless Chrome a PNG 2× y optimización |
| `optimize_png.py` | Cuantización adaptativa de PNG (Pillow opcional) |

Los diagramas son código: si cambia un script, una tabla o un flujo, actualiza el
generador correspondiente y regenera ambos formatos (SVG y PNG).
