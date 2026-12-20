# Security Review: {{ asset_identifier }}

| Campo | Detalle |
| :--- | :--- |
| **Engagement** | {{ engagement_code }} |
| **Activo** | `{{ asset_identifier }}` (asset #{{ asset_id }}) |
| **Fecha** | {{ review_date }} |
| **Versión** | {{ version }} |
| **Base de evidencias** | {{ evidence_base }} |

---

## 1. Resumen Ejecutivo

{{ executive_summary }}

**Riesgo global:** {{ overall_risk }}

---

## 2. Superficie de Ataque Observada

{{ attack_surface }}

---

## 3. Hallazgos y Referencias CVE Verificadas

| Hallazgo | Título | Severidad | CVSS v3.1 | CWE |
| :--- | :--- | :---: | :---: | :--- |
{% for f in findings %}
| {{ f.finding_code }} | {{ f.title_md }} | {{ f.severity }} | {{ f.cvss_display }} | {{ f.cwe_id or 'N/A' }} |
{% endfor %}

{% if cve_refs %}
### Referencias CVE

| CVE | Componente | Fuente | Verificado | Alcanzabilidad | CVSS | Notas |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
{% for c in cve_refs %}
| {{ c.cve_id }} | {{ c.component_md or 'N/A' }} | {{ c.verified_source }} | {{ c.verified_at or 'N/A' }} | {{ c.reachability }} | {{ c.cvss_display }} | {{ c.notes or '' }} |
{% endfor %}
{% else %}
_Sin referencias CVE verificadas._
{% endif %}

---

## 4. Cadena de Ataque Hipotética (Atacante Real)

{{ attack_chain }}

---

## 5. Controles Recomendados

{{ recommended_controls }}

---

## 6. Limitaciones y Autorización

{{ limitations }}

---

## 7. Evidencias

{% for e in evidence_index %}
- `{{ e.file_path }}` ({{ e.evidence_type }}) — SHA-256: `{{ e.sha256_hash or 'N/A' }}`
{% else %}
- Sin evidencias registradas.
{% endfor %}
