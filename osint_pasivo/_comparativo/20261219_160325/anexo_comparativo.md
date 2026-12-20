# ANEXO COMPARATIVO — Activo A (209.13.97.59) + Activo B (200.70.46.202)

**Fecha de análisis:** 2026-12-19  
**Clasificación:** OSINT pasivo — sin contacto con los activos  
**Versión:** 1.0

## Tabla de contenido
1. Relación entre ambos activos
2. Diferencias de exposición
3. Hipótesis de arquitectura inferida
4. Riesgo agregado del conjunto
5. Recomendaciones defensivas conjuntas

## 1. Relación entre ambos activos

| Criterio | Activo A (209.13.97.59) | Activo B (200.70.46.202) | ¿Comparten? |
|---|---|---|---|
| ASN | AS10834 Telefonica de Argentina | AS10834 Telefonica de Argentina | **Sí** |
| Titular del rango | Telefonica de Argentina (LACNIC, AR) | Telefonica de Argentina (LACNIC, AR) | **Sí** |
| Prefijo | 209.13.0.0/16 | 200.70.0.0/16 | No |
| Tipo de red (terceros) | Fixed Line ISP | Fixed Line ISP | Sí |
| PTR | Sin PTR (NXDOMAIN) | host202.advance.com.ar | No |
| NS del rango | UL1/UN1.SATLINK.COM | NUSTAL05/08.ADVANCE.COM.AR | No |
| Puertos comunes | 80, 8080 (entre otros) | 80, 8080 (entre otros) | Parcial |
| Certificado | Sin datos | Autofirmado CN=ARSA (Aguas Rionegrinas) | No |
| Reputación | AbuseIPDB 0 / VT 0 maliciosos / OTX 0 | AbuseIPDB 0 / VT 0 maliciosos / OTX 0 | Neutra ambos |

**Conclusión:** ambos activos pertenecen a la misma red de acceso de Telefónica de Argentina (AS10834),
pero en prefijos /16 distintos y sin hostnames, certificados ni tecnologías comunes que sugieran una
aplicación compartida. La evidencia disponible es pasiva y de terceros (no verificada).

## 2. Diferencias de exposición

| Aspecto | Activo A | Activo B |
|---|---|---|
| Puertos reportados (Shodan InternetDB) | 80, 7070, 8080, 8081, 8082, 8083, 8086, 9090 | 21, 80, 443, 8080, 12345 |
| CPE detectados (terceros) | 20 (OpenSSL 1.0.1f, Apache 2.2.11/2.4.7, PHP 5.x, MySQL, etc.) | 8 (Apache 2.4.33, PHP 7.2.5, ProFTPD 1.3.4c, OpenSSL 1.0.2o, etc.) |
| CVE referenciados por InternetDB | 724 | 280 |
| Tags InternetDB | eol-product | eol-product, self-signed |
| Certificado HTTPS | No reportado | Autofirmado CN=ARSA, O=AGUAS RIONEGRINAS |
| PTR | No tiene | host202.advance.com.ar |

## 3. Hipótesis de arquitectura inferida

- **H1:** Ambas IPs corresponden a nodos finales de la red de acceso de Telefónica de Argentina (pool ISP).
- **H2:** A parece un equipo con administración web en varios puertos no estándar (7070, 8080-8086, 9090),
  compatible con CPE/servidor con panel de administración; sin identidad DNS inversa.
- **H3:** B expone FTP, HTTP y HTTPS, con un certificado autofirmado de **AGUAS RIONEGRINAS (ARSA)**
  (Viedma, Río Negro), lo que sugiere un servidor/equipo web de esa empresa detrás de conectividad Telefónica.
- **H4:** No se observa relación de arquitectura entre A y B (prefijos distintos, sin dominios/certificados comunes).
- *Estas hipótesis son inferencias sobre datos de terceros y NO están verificadas con escaneo propio.*

## 4. Riesgo agregado del conjunto

**Medio (inferido de fuentes de terceros, no verificado).** Ambos activos tienen reputación neutra
(AbuseIPDB 0, VirusTotal sin detecciones, OTX 0 pulsos, GreyNoise no observado), pero Shodan InternetDB
les atribuye servicios expuestos y numerosas referencias CVE con productos EOL. El riesgo agregado no
aumenta por una relación directa entre A y B, sino por la exposición individual no confirmada.

## 5. Recomendaciones defensivas conjuntas

1. Validar la exposición con una fase activa autorizada y no destructiva antes de actuar.
2. Revisar/cerrar servicios de administración web expuestos y actualizar productos EOL (OpenSSL, PHP, Apache, ProFTPD).
3. En B, verificar la titularidad del equipo con certificado "ARSA" y sustituir el certificado autofirmado.
4. No usar los datos de Shodan/Censys/crt.sh como prueba de intrusión: son inventarios de terceros.
5. Repetir la consulta pasiva en ~30 días para detectar cambios de exposición.
