# Informe OSINT — {{ asset_identifier }}

| Campo | Detalle |
| :--- | :--- |
| **Engagement** | {{ engagement_code }} |
| **Activo** | `{{ asset_identifier }}` (asset #{{ asset_id }}) |
| **Fecha de generación** | {{ generated_at }} |
| **Versión** | {{ version }} |
| **Clasificación** | CONFIDENCIAL |
| **Tipo de fuentes** | Solo consultas pasivas a servicios de terceros |

---

## 1. Resumen Ejecutivo

{{ executive_summary }}

- **Fuentes registradas:** {{ total_sources }}
- **Afirmaciones OSINT:** {{ total_findings }}
- **Fuentes pasivas:** {{ passive_sources }} | **Activas:** {{ active_sources }}

---

## 2. Alcance y Autorización

{{ scope_block }}

---

## 3. Metodología

- Recolección pasiva mediante servicios de terceros (RDAP, RIPEstat, DNS inverso, Shodan InternetDB, certificados, listas DNSBL), sin enviar tráfico al activo objetivo.
- Cada consulta registra fuente, URL, fecha UTC, confianza, archivo crudo y SHA-256 en `osint_sources`.
- Las afirmaciones derivadas se guardan en `osint_findings` con `verified = 0` (no verificadas) y **no** se mezclan con hallazgos de pentesting.
- Los datos de inventario pasivo de un rango/ASN **no** prueban servicios ni vulnerabilidades en esta IP.

---

## 4. Procedencia de Fuentes

{% if sources %}
| # | Fuente | Tipo | Consulta | Fecha (UTC) | Confianza | Archivo crudo | SHA-256 |
| :---: | :--- | :---: | :--- | :--- | :---: | :--- | :--- |
{% for s in sources %}
| {{ s.id }} | {{ s.source_name }} | {{ s.source_type }} | `{{ s.query or '' }}` | {{ s.retrieved_at }} | {{ s.confidence }} | `{{ s.raw_file_path or 'N/A' }}` | `{{ s.raw_sha256 or 'N/A' }}` |
{% endfor %}
{% else %}
_Sin fuentes registradas._
{% endif %}

---

## 5. Afirmaciones OSINT Registradas

{% if findings %}
| Categoría | Afirmación | Valor | Confianza | Verificado | Fuente |
| :--- | :--- | :--- | :---: | :---: | :--- |
{% for f in findings %}
| {{ f.category }} | {{ f.claim }} | {{ f.value or 'N/A' }} | {{ f.confidence }} | {{ 'Sí' if f.verified else 'No' }} | {{ f.source_name }} |
{% endfor %}
{% else %}
_Sin afirmaciones OSINT registradas._
{% endif %}

---

## 6. Limitaciones

- Los datos de geolocalización, reputación y servicios reportados por terceros pueden ser imprecisos o estar desactualizados.
- La ausencia de datos pasivos no implica ausencia de exposición; requiere validación activa autorizada.
- Un resultado de DNSBL o inventario de ASN no atribuye el servicio al activo evaluado.
- Las fuentes deben re-consultarse antes de tomar decisiones: se indica fecha UTC de cada consulta.
- No se registraron credenciales ni secretos en este informe.

---

## 7. Recomendaciones

{{ recommendations }}

---

## 8. Anexo — Evidencia Cruda

{% if sources %}
{% for s in sources %}
- `{{ s.raw_file_path or 'N/A' }}` — SHA-256: `{{ s.raw_sha256 or 'N/A' }}` ({{ s.source_name }}, {{ s.retrieved_at }})
{% endfor %}
{% else %}
- Sin archivos crudos registrados.
{% endif %}

---

## 9. Historial de Versiones

{% if version_history %}
| Versión | Fecha | Archivo | Formato | SHA-256 | Notas |
| :---: | :--- | :--- | :---: | :--- | :--- |
{% for v in version_history %}
| {{ v.version }} | {{ v.generated_at }} | `{{ v.report_path }}` | {{ v.report_format }} | `{{ v.sha256 }}` | {{ v.notes or '' }} |
{% endfor %}
{% else %}
- **{{ version }}** — {{ generated_at }} — generado por `scripts/generate_osint_report.py`.
{% endif %}
