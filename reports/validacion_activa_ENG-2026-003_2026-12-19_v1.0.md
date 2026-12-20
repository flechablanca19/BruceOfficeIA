# INFORME DE VALIDACIÓN ACTIVA — ENG-2026-003

## 1. PORTADA

| Campo | Valor |
|---|---|
| Título | Validación activa no destructiva de exposición — 209.13.97.59 y 200.70.46.202 |
| Engagement | ENG-2026-003 |
| Autorizaciones | `AUTH-20261219-1cba78` (209.13.97.59) · `AUTH-20261219-0a3970` (200.70.46.202) |
| Fecha de ejecución | 2026-12-19 21:57–22:01 UTC |
| Analista | Equipo de Ciberseguridad — validación directa del Administrador General |
| Clasificación | Activa, no destructiva, alcance restringido |
| Versión del documento | 1.0 |
| SHA-256 del informe (cuerpo, excluyendo esta línea) | `77d5ed61bb781adeb99a8affa2ad9165b3af8ed349030052fde24cb9b0a8c637` |
| SHA-256 del archivo final | ver sidecar `validacion_activa_ENG-2026-003_2026-12-19_v1.0.md.sha256` |

### Tabla de contenido

1. Portada
2. Resumen ejecutivo
3. Alcance y autorización
4. Metodología y límites
5. Resultados — Activo A (209.13.97.59)
6. Resultados — Activo B (200.70.46.202)
7. Hallazgos
8. Correlación con el análisis OSINT y hallazgos previos
9. Limitaciones
10. Recomendaciones
11. Anexo — Evidencia, manifiestos y comandos
12. Declaración metodológica

## 2. RESUMEN EJECUTIVO

Se ejecutó una validación activa **no destructiva** sobre las dos IPs autorizadas, limitada a los puertos reportados por Shodan InternetDB y a dos pasadas por activo. **209.13.97.59 (Activo A)** respondió en 7 puertos HTTP: 80 (Apache 2.2.11/OpenSSL 0.9.8k/PHP 5.2.9), 7070 (Apache 2.4.7/PHP 5.5.9, con redirección a `/xampp/`) y 8080/8081/8082/8083/8086 (Oracle HTTP Server 1.3.19 Win32/PHP 5.3.5/OpenSSL 0.9.5a); 9090 apareció filtrado. Todas las pilas están fuera de soporte. La página raíz de 80 se identifica como **“Servidor en Línea — AGUAS RIONEGRINAS / ARSA – Subgerencia de Infraestructura”**, lo que vincula el activo con esa organización y coincide con el certificado autofirmado CN=ARSA reportado para B. **200.70.46.202 (Activo B)** apareció completamente filtrado desde nuestra ubicación: los cinco puertos no respondieron, curl agotó timeout y openssl no completó handshake; no se pudo confirmar ni descartar la exposición de terceros. No se ejecutaron exploits, fuerza bruta, fuzzing ni DoS. El riesgo de A se revisa a **Alto** por exposición confirmada de software EOL y panel XAMPP; B queda **no concluyente** desde esta vantage.

## 3. ALCANCE Y AUTORIZACIÓN

- **Objetivos:** únicamente `209.13.97.59` y `200.70.46.202`.
- **Puertos:** A `80,7070,8080,8081,8082,8083,8086,9090`; B `21,80,443,8080,12345` (solo los reportados por Shodan InternetDB).
- **Herramientas permitidas:** `nmap`, `curl`, `openssl`.
- **Autorización:** Operador en chat 2026-12-19: **“AUTORIZO FASE ACTIVA”**, tras presentar el plan concreto. Registrada en `authorizations` y `scope_manifests` con vigencia de 4 h.
- **Antecedente:** el análisis pasivo previo (sec-engineer) había dictaminado NO-GO por pool ISP compartido, posible IP dinámica y ToS ambiguo. La autorización explícita del Operador prevalece y limita la actividad a validación no destructiva. La titularidad declarada no fue verificada de forma independiente.

## 4. METODOLOGÍA Y LÍMITES

- `nmap -sT -Pn -n -T2 --max-retries 1` para verificación TCP; `-sV --version-light` y scripts seguros (`http-title`, `http-headers`, `ssl-cert`) solo en puertos abiertos.
- `curl` con `--max-time 8`, `--max-filesize 65536`, salida a `/dev/null` (solo cabeceras) y GET acotado a `/` para identificar la página raíz.
- `openssl s_client` en B:443 con timeout de 40 s.
- **Prohibido y no ejecutado:** exploits, `nikto`, `sqlmap`, Metasploit, fuerza bruta, fuzzing, directory busting, DoS, POST, seguimiento de redirecciones a IPs internas.
- **Dos pasadas máximo por activo.** La segunda pasada de B solo confirmó el estado filtrado con `--reason`.

## 5. RESULTADOS — ACTIVO A (209.13.97.59)

| Puerto | Estado | Servicio/versión observada | Evidencia |
|---|---|---|---|
| 80 | open | Apache 2.2.11 (Unix) DAV/2 mod_ssl/2.2.11 OpenSSL/0.9.8k PHP/5.2.9 mod_perl/2.0.4 | HTTP 200; ETag `205202b-544-63ff2c40bb100`; Last-Modified 2025-09-29 |
| 7070 | open | Apache 2.4.7 (Unix) OpenSSL/1.0.1f PHP/5.5.9 | HTTP 302 → `http://209.13.97.59:7070/xampp/` |
| 8080 | open | Oracle HTTP Server (Apache 1.3.19 Win32) PHP/5.3.5 mod_ssl/2.8.1 OpenSSL/0.9.5a | HTTP 200; página Oracle por defecto (copyright 2001) |
| 8081 | open | Ídem 8080 | HTTP 200; misma página/ETag |
| 8082 | open | Ídem 8080 | HTTP 200; misma página/ETag |
| 8083 | open | Ídem 8080 | HTTP 200; misma página/ETag |
| 8086 | open | Ídem 8080 | HTTP 200; misma página/ETag |
| 9090 | filtered | — | Sin respuesta en dos pasadas |

**Página raíz 80/tcp:** título `Servidor en Línea`; cuerpo con `Bienvenido a tu servidor AGUAS RIONEGRINAS` y pie `© 2025 - ARSA - Subgerencia de Infraestructura`. Es información servida por el propio activo; no se reprodujo contenido adicional.

**Página raíz 8080/tcp:** índice por defecto de Oracle HTTP Server con enlaces a documentación (`/jservdocs/`, `/jspdocs/`, `/pls/admin_/gateway.htm`, etc.). No se siguieron enlaces.

## 6. RESULTADOS — ACTIVO B (200.70.46.202)

| Puerto | Estado (2 pasadas) | Detalle |
|---|---|---|
| 21 | filtered | no-response |
| 80 | filtered | no-response; curl timeout 8 s |
| 443 | filtered | no-response; curl timeout 8 s; openssl sin handshake (timeout 40 s) |
| 8080 | filtered | no-response |
| 12345 | filtered | no-response |

**Conclusión:** sin superficie verificable desde la ubicación de prueba. Esto **no confirma ni descarta** la exposición reportada por Shodan InternetDB; el certificado CN=ARSA de VirusTotal sigue siendo un dato de terceros no verificado en esta fase.

## 7. HALLAZGOS

### FND-2026-011 — Confirmación activa de pila web EOL en 7 puertos (High)
- **Descripción:** Apache 2.2.11/OpenSSL 0.9.8k/PHP 5.2.9 (80), Apache 2.4.7/OpenSSL 1.0.1f/PHP 5.5.9 (7070) y Oracle HTTP Server 1.3.19 Win32/OpenSSL 0.9.5a/PHP 5.3.5 (8080–8083, 8086). Todas EOL.
- **Impacto:** superficie amplia con CVEs conocidos; riesgo de compromiso y pivote.
- **Recomendación:** actualizar/reemplazar pilas, retirar Oracle 1.3.19, restringir administración, revisar logs.
- **Evidencia:** runs `RUN-20261219T215737Z-860180`, `RUN-20261219T215805Z-8fa57a` y cabeceras curl asociadas.

### FND-2026-012 — Redirección 7070 → `/xampp/` (Medium)
- **Descripción:** `GET /` en 7070 devuelve 302 a `/xampp/`. No se siguió ni se probaron credenciales.
- **Impacto:** posible panel de administración XAMPP expuesto.
- **Recomendación:** retirar/restringir XAMPP; verificar credenciales y logs.
- **Evidencia:** `RUN-20261219T215938Z-e09bc0`.

### FND-2026-013 — Divulgación de identidad ARSA en página raíz 80 (Medium)
- **Descripción:** página “Servidor en Línea” con marca AGUAS RIONEGRINAS / ARSA – Subgerencia de Infraestructura.
- **Impacto:** facilita campañas dirigidas y reconocimiento organizacional.
- **Recomendación:** minimizar banners/metadatos; separar portales internos de Internet.
- **Evidencia:** `RUN-20261219T220057Z-051481`.

### FND-2026-014 — B sin superficie verificable desde esta vantage (Info)
- **Descripción:** 21/80/443/8080/12345 filtered; curl/openssl timeout. No concluyente.
- **Recomendación:** repetir desde otra vantage autorizada si se requiere confirmar; no asumir exposición ni ausencia.
- **Evidencia:** runs `RUN-20261219T215742Z-fcd269`, `RUN-20261219T215917Z-2df2ff`, `RUN-20261219T215939Z-954f00`, `RUN-20261219T215947Z-6dedf7`, `RUN-20261219T215956Z-735c64`.

### FND-2026-015 — ETag con metadatos de inodo (Low)
- **Descripción:** ETag `205202b-544-63ff2c40bb100` en 80/tcp expone inodo/tamaño/mtime (CVE-2003-1418).
- **Recomendación:** `FileETag MTime Size` o deshabilitar ETag basado en inodo.
- **Evidencia:** `RUN-20261219T215938Z-0678cc`.

## 8. CORRELACIÓN CON EL ANÁLISIS OSINT Y HALLAZGOS PREVIOS

- Los puertos y versiones observados en A coinciden con los CPE de Shodan InternetDB (Apache 2.2.11/2.4.7, PHP 5.x, OpenSSL 0.9.8k/1.0.1f/0.9.5a, Oracle HTTP Server 1.3.19). La validación activa **confirma** la exposición reportada por terceros.
- A y B comparten AS10834 (Telefónica Argentina) pero prefijos distintos. La página de A y el certificado de B apuntan ambos a **ARSA/Aguas Rionegrinas**, lo que sugiere un entorno de la misma organización sobre conectividad del ISP; B no fue verificable desde nuestra vantage.
- Hallazgos previos `FND-2026-003` a `FND-2026-008` (ENG-2026-002, 2026-12-16) describían la misma pila EOL, XAMPP, ETag y otros elementos, pero sus filas de evidencia ya no estaban presentes tras la limpieza. Esta fase aporta **evidencia nueva con manifiestos SHA-256** y re-valida los puntos principales.

## 9. LIMITACIONES

- B no respondió desde nuestra ubicación; no se pudo validar TLS ni certificado. El MCP de Kali devolvió 403 del guard al intentar una segunda vantage, por lo que no se sorteó.
- Solo se probaron los puertos reportados por Shodan; no se hizo descubrimiento de otros puertos.
- No se siguió la redirección a `/xampp/` ni a la IP interna `10.1.1.155` mencionada en hallazgos previos (fuera de alcance).
- No se ejecutaron pruebas de explotación ni de credenciales.
- La titularidad de las IPs sigue siendo una declaración del Operador no verificada de forma independiente; ambas pertenecen a un pool ISP.

## 10. RECOMENDACIONES

1. Tratar A como sistema crítico expuesto: actualizar Apache/PHP/OpenSSL, retirar Oracle HTTP Server 1.3.19 y XAMPP, y restringir administración a VPN/red interna.
2. Revisar `server-status`, `server-info`, `phpMyAdmin` y `webalizer` en 80 (referidos en hallazgos previos) y deshabilitarlos si no son necesarios.
3. Corregir la fuga de IP interna en redirecciones de 8080–8086 y deshabilitar TRACE.
4. Confirmar con ARSA la titularidad de A y B y la necesidad de exposición a Internet.
5. Repetir la validación de B desde otra vantage autorizada si se requiere confirmar la exposición de Shodan.
6. Mantener la monitorización pasiva y revisar logs de los servicios EOL.

## 11. ANEXO — EVIDENCIA, MANIFIESTOS Y COMANDOS

| Run | Herramienta | Target | Descripción | rc | manifest SHA-256 (prefijo) |
|---|---|---|---|---|---|
| RUN-20261219T215737Z-860180 | nmap | 209.13.97.59 | Pasada 1 TCP connect (8 puertos) | 0 | `cab149ef57a179ee…` |
| RUN-20261219T215805Z-8fa57a | nmap | 209.13.97.59 | Pasada 2 versiones/scripts seguros | 0 | `f8e7f069fc65638c…` |
| RUN-20261219T215742Z-fcd269 | nmap | 200.70.46.202 | Pasada 1 TCP connect (5 puertos) | 0 | `004bf17f52665716…` |
| RUN-20261219T215917Z-2df2ff | nmap | 200.70.46.202 | Pasada 2 confirmación --reason | 0 | `98bb2c4f7a38edc0…` |
| RUN-20261219T215938Z-0678cc | curl | 209.13.97.59 | Headers 80/tcp | 0 | `b77a160b598685c6…` |
| RUN-20261219T215938Z-e09bc0 | curl | 209.13.97.59 | Headers 7070/tcp (302 /xampp/) | 0 | `e1a02c0f871e16f5…` |
| RUN-20261219T215939Z-68495f | curl | 209.13.97.59 | Headers 8080/tcp | 0 | `b4deff4f938758bb…` |
| RUN-20261219T215939Z-b432e3 | curl | 209.13.97.59 | Headers 8081/tcp | 0 | `2e41d34f552f53d0…` |
| RUN-20261219T215939Z-0997d7 | curl | 209.13.97.59 | Headers 8082/tcp | 0 | `ad131df860bee3a6…` |
| RUN-20261219T215939Z-d5dc36 | curl | 209.13.97.59 | Headers 8083/tcp | 0 | `c9ab40044f87074b…` |
| RUN-20261219T215939Z-fbf199 | curl | 209.13.97.59 | Headers 8086/tcp | 0 | `a6fb5016e3d800e6…` |
| RUN-20261219T220057Z-051481 | curl | 209.13.97.59 | GET / 80/tcp (cuerpo) | 0 | `e8252d7b88d67a50…` |
| RUN-20261219T220057Z-d6f64d | curl | 209.13.97.59 | GET / 8080/tcp (cuerpo) | 0 | `6fdd549353c430da…` |
| RUN-20261219T215939Z-954f00 | curl | 200.70.46.202 | curl 80/tcp (timeout) | 28 | `f9da8b88f0a35e30…` |
| RUN-20261219T215947Z-6dedf7 | curl | 200.70.46.202 | curl 443/tcp (timeout) | 28 | `d2402de9240e2d6d…` |
| RUN-20261219T215956Z-735c64 | openssl | 200.70.46.202 | s_client 443/tcp (timeout) | 124 | `68c15bd98478ebf9…` |

**Evidencia:** `evidence/ENG-2026-003/runs/<RUN>/` con `stdout.txt`, `stderr.txt`, `meta.json` y `manifest.json`; hashes verificables con `verify_evidence.py`.
**Autorizaciones:** `AUTH-20261219-1cba78` y `AUTH-20261219-0a3970` (4 h; `scope_manifests`).
**Comandos principales (resumen):**

```
nmap -sT -Pn -n -T2 --max-retries 1 --host-timeout 120s -p 80,7070,8080,8081,8082,8083,8086,9090 209.13.97.59
nmap -sT -Pn -n -T2 --max-retries 1 --host-timeout 180s -sV --version-light --script http-title,http-headers,ssl-cert --script-timeout 20s -p 80,7070,8080,8081,8082,8083,8086 209.13.97.59
curl -sS --max-time 8 --max-filesize 65536 -D - -o /dev/null http://209.13.97.59:<puerto>/
nmap -sT -Pn -n -T2 --max-retries 1 --host-timeout 120s --reason -p 21,80,443,8080,12345 200.70.46.202
curl -k -sS --max-time 8 --max-filesize 65536 -D - -o /dev/null https://200.70.46.202/
openssl s_client -connect 200.70.46.202:443 -servername host202.advance.com.ar -showcerts
```

## 12. DECLARACIÓN METODOLÓGICA

La actividad se ejecutó bajo autorización explícita del Operador registrada en `ENG-2026-003`, con alcance limitado a dos IPs y a los puertos reportados por terceros. Fue no destructiva: sin explotación, sin fuerza bruta, sin fuzzing y sin DoS. Los resultados describen únicamente lo observado desde la vantage de prueba y no constituyen una evaluación completa de seguridad ni una prueba de intrusión.
