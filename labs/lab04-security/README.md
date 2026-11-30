# Laboratorio 4 — Security: Secure Channel

**Arquitectura de Software II — 2026-II**

| Campo | Detalle |
|---|---|
| Proyecto | Kanasta (tienda de barrio) |
| Equipo | 3-C |
| Integrantes | Rene Alejandro Barrero Gonzalez · Cristian Alejandro Sanabria Pinzon · Juan Mateo Rozo Torres · Daniel Esteban López Guaca |
| Patrón | **Secure Channel** (canal seguro extremo a extremo con TLS) |
| Repositorio | https://github.com/csanabriap07/swarch-3c-prototype-2--_-- |

> Evidencia de pruebas en `evidence/verification.txt` (12/12 correctas).

## 1. Equipo y alcance

Kanasta es un sistema distribuido de 14 contenedores. Antes de este laboratorio, el navegador, Kanasta Web, Kanasta Admin y el API Gateway se comunicaban en **HTTP plano**: las credenciales, las cookies de sesión y los datos del cliente viajaban legibles por la red.

El laboratorio implementa el patrón **Secure Channel** sobre el **borde** del sistema real:

- Navegador del cliente → Kanasta Web (HTTPS, puerto 8443).
- Kanasta Web → API Gateway (HTTPS, puerto interno 8443, publicado como 9443).
- Kanasta Admin → API Gateway (HTTPS, validando la CA local).

El tráfico interno entre el gateway y los servicios (catálogo, pedidos, cuentas, etc.) queda en la red `backend` de Docker y está fuera del alcance de este patrón; la segmentación de red es la mitigación complementaria.

## 2. Escenario de calidad (6 partes)

| Elemento | Definición |
|---|---|
| **Fuente** | Atacante en la red local o en Internet, o un observador pasivo de la red. |
| **Estímulo** | Intento de leer o modificar el tráfico entre el cliente y la tienda, o de hacerse pasar por el servidor. |
| **Artefacto** | Conectores navegador→web, web→gateway y admin→gateway, más las cookies de sesión. |
| **Entorno** | Red local de la tienda, Internet abierto, navegador estándar, aplicación de escritorio instalada. |
| **Respuesta** | El canal cifra y autentica; el servidor presenta un certificado emitido por la CA local de Kanasta; las cookies solo viajan por HTTPS y las respuestas anuncian HSTS. |
| **Medida de respuesta** | 100 % de las peticiones al borde se sirven por HTTPS; 0 cookies de sesión sin `Secure`; el navegador rechaza un certificado que no esté firmado por la CA local o cuyo nombre no coincida. |

## 3. Vista arquitectónica (antes / después)

### Antes

```
Navegador --HTTP--> Kanasta Web --HTTP--> API Gateway --HTTP--> servicios
Kanasta Admin --HTTP--> API Gateway
cookies: kanasta_token sin Secure
```

### Después

```
Navegador --HTTPS (TLS 1.2/1.3)--> Kanasta Web --HTTPS--> API Gateway --HTTP--> servicios (red backend)
Kanasta Admin --HTTPS (valida CA local)--> API Gateway
cookies: kanasta_token con Secure + HttpOnly
```

Diagramas actualizados: `documentacion/arquitectura/vista-cc.png` y `vista-despliegue.png`. La vista de despliegue añade el contenedor `cert-service` (one-shot) y los puertos 8443 (web) y 9443 (gateway). La vista de componentes marca los conectores del borde como `HTTPS`.

## 4. Patrón y táctica

- **Patrón:** Secure Channel (TLS 1.2/1.3 con certificado X.509).
- **Táctica asociada:** *Authenticate actors* + *encrypt data*.
- **Identidad:** una CA local generada por `cert-service` firma un certificado de servidor cuyo SAN incluye `kanasta.local`, `localhost`, `web`, `api-gateway` y `127.0.0.1`.
- **Terminación:** TLS termina en Kanasta Web y en el API Gateway (no en un proxy externo), para que cada uno pueda seguir llamando a los servicios internos por HTTP.
- **Endurecimiento del navegador:** `Strict-Transport-Security: max-age=31536000; includeSubDomains` y cookies con `Secure`, `HttpOnly` y `SameSite=Lax`.
- **Qué NO hace:** no añade autenticación nueva, no cifra el tráfico interno entre el gateway y los servicios, y no gestiona rotación/revocación de certificados (ver limitaciones).

## 5. Implementación

### Componentes nuevos o modificados

| Archivo | Cambio |
|---|---|
| `codigo/cert-service/Dockerfile` + `generate.sh` | Nuevo contenedor one-shot que genera `ca.crt`, `ca.key`, `server.crt` y `server.key` con SANs. |
| `codigo/web/src/index.js` | Importa `http`/`https`/`fs`; añade HSTS; cookies `secure: true`; servidor HTTP que redirige 301 a HTTPS y servidor HTTPS en 8443. |
| `codigo/api-gateway/main.go` | `ListenAndServeTLS` en 8443 con `TLS_CERT`/`TLS_KEY`; middleware HSTS. |
| `codigo/admin-desktop/app/api.py` | `DEFAULT_URL` HTTPS; `VERIFY` apunta a `KANASTA_CA` (`/certs/ca.crt`) en lugar de desactivar la verificación. |
| `codigo/docker-compose.yml` | Servicio `cert-service`; volúmenes `./cert-service/out:/certs`; puertos 8443 (web) y 9443→8443 (gateway); `NODE_EXTRA_CA_CERTS`; `depends_on: service_completed_successfully`. |
| `codigo/web/Dockerfile`, `api-gateway/Dockerfile`, `admin-desktop/Dockerfile` | `EXPOSE` y variables de entorno actualizados. |
| `.gitignore` | Ignora `codigo/cert-service/out/` y `*.crt`. |
| `documentacion/arquitectura/*` | Vistas C&C y de despliegue con HTTPS y `cert-service`; descripción actualizada. |

### Comandos

```powershell
cd codigo
docker compose up -d --build
docker compose ps

# Positivo: HTTPS con la CA local
curl.exe --noproxy "*" --ssl-no-revoke --cacert cert-service/out/ca.crt https://localhost:8443/
curl.exe --noproxy "*" --ssl-no-revoke --cacert cert-service/out/ca.crt https://localhost:9443/api/catalog/products

# Negativo: sin CA (debe fallar)
curl.exe --noproxy "*" https://localhost:8443/
```

## 6. Pruebas

Se automatizan en `tests/verify.ps1` y se guardan en `evidence/verification.txt`.

### Positivas (12 casos, todos correctos)

1. Existe `ca.crt`.
2. Web HTTPS con CA devuelve 200.
3. Gateway HTTPS con CA devuelve 200.
4. Cabecera `Strict-Transport-Security` presente.
5. Cookie `kanasta_cart` con `Secure`.
6. Registro emite `kanasta_token` con `Secure`.
7. HTTP redirige a HTTPS con 301.
8. Kanasta Admin alcanza el gateway por HTTPS validando la CA.
9. HTTPS sin CA es rechazado (web).
10. HTTPS sin CA es rechazado (gateway).
11. Un nombre de host que no está en el certificado es rechazado.
12. HTTP plano al puerto TLS no sirve datos (no es 200).

### Denegadas (incluidas arriba)

- Petición HTTPS sin la CA local: fallo de verificación del certificado.
- Nombre de host no incluido en el SAN (`kanasta.evil`): fallo por identidad.
- Petición HTTP al puerto TLS (9443): no se sirve la API.

Resultado final: **12/12 PASS** (ver `evidence/verification.txt`).

## 7. Resultados

- El borde completo (web + gateway) sirve únicamente por HTTPS.
- Las cookies de sesión llevan `Secure` y `HttpOnly`.
- El navegador rechaza certificados no firmados por la CA local o con nombre no coincidente.
- Kanasta Web sigue renderizando la tienda y Kanasta Admin sigue operando, ahora sobre HTTPS.
- No se introdujeron regresiones funcionales visibles en el flujo de compra.

## 8. Limitaciones y recomendaciones

1. **CA local, no pública.** Cada equipo/cliente debe instalar `ca.crt` para confiar; en producción se usaría una CA pública o un certificado administrado.
2. **Sin revocación ni rotación.** No hay CRL/OCSP ni automatización de renovación; el certificado dura 825 días.
3. **Tráfico interno en HTTP.** La red `backend` sigue siendo HTTP; el patrón cubre el borde. En producción se podría añadir mTLS entre servicios.
4. **Un solo certificado compartido** entre web y gateway; en producción convendría un certificado por servicio.
5. **HSTS en localhost** puede cachearse en el navegador; para pruebas, usar un perfil limpio si se regenera la CA.

## Evidencias

- `evidence/verification.txt`: salida completa de `tests/verify.ps1`.
- `documentacion/arquitectura/vista-cc.png`, `vista-despliegue.png`: vistas actualizadas.