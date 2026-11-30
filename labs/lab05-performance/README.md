# Laboratorio 5 — Performance & Scalability: Load Balancer

**Arquitectura de Software II — 2026-II**

| Campo | Detalle |
|---|---|
| Proyecto | Kanasta (tienda de barrio) |
| Equipo | 3-C |
| Integrantes | Rene Alejandro Barrero Gonzalez · Cristian Alejandro Sanabria Pinzon · Juan Mateo Rozo Torres · Daniel Esteban López Guaca |
| Patrón | **Load Balancer** (balanceo de carga entre réplicas del Catalog Service) |
| Repositorio | https://github.com/csanabriap07/swarch-3c-prototype-2--_-- |

> Este README se completa con los datos medidos en `evidence/summary.md` y las gráficas de `evidence/charts/`.

## 1. Equipo y alcance

Kanasta es un sistema distribuido de 13 contenedores. El flujo elegido para el experimento es el recorrido real del cliente:

```
Navegador → Kanasta Web (SSR) → API Gateway → Catalog Service → PostgreSQL
```

El Catalog Service es el candidato natural a cuello de botella: corre **un solo worker de Uvicorn**, abre **una conexión nueva a PostgreSQL por petición** (`app/database.py`) y la consulta del catálogo hace `JOIN` con `reviews` + `AVG` + `GROUP BY`. El patrón **Load Balancer** añade tres réplicas sin estado detrás de un Nginx con `least_conn`.

## 2. Vista arquitectónica (antes / después)

### Antes

```
web ──► api-gateway ──► catalog-service (1 instancia) ──► catalog-db
orders-service ───────► catalog-service
notifications-service ► catalog-service
```

### Después

```
web ──► api-gateway ──┬──► catalog-lb (Nginx, least_conn) ──┬──► catalog-service-1 ─┐
orders-service ───────┤                                     ├──► catalog-service-2 ─┼──► catalog-db
notifications-service ┘                                     └──► catalog-service-3 ─┘
```

Diagramas: `documentacion/arquitectura/vista-cc.png` y `vista-despliegue.png` (actualizados en este PR).

## 3. Patrón y táctica

- **Patrón:** Load Balancer (balanceador de carga de nivel 7).
- **Táctica asociada:** *Maintain multiple copies of computations* / *manage resources*.
- **Mecanismo:** Nginx recibe todas las peticiones a `/api/catalog/…`, elige la réplica con menos conexiones activas (`least_conn`), aplica `max_fails`/`fail_timeout` y reintenta en otra réplica ante error de conexión (`proxy_next_upstream`).
- **Qué NO hace:** no añade caché, no cambia la lógica de negocio y no elimina el techo de PostgreSQL. Si el cuello está en la base, las réplicas no escalan la escritura.

## 4. Escenario de calidad (6 partes)

| Elemento | Definición |
|---|---|
| **Fuente** | Clientes del barrio navegando el catálogo desde el navegador (carga generada con JMeter). |
| **Estímulo** | Ráfaga sostenida de peticiones `GET /` y `GET /producto/1` con 1, 50, 200 y 500 usuarios concurrentes. |
| **Artefacto** | `catalog-service`, su conexión a `catalog-db` y el conector `api-gateway → catalog-service`. |
| **Entorno** | Docker Compose local, 13 contenedores, una sola PostgreSQL, tráfico normal creciente hasta sobrecarga. |
| **Respuesta** | El balanceador reparte las peticiones entre las réplicas; si una falla, la retira temporalmente y usa otra. |
| **Medida de respuesta** | p95 < 500 ms y throughput sostenido > 50 req/s con 0 % de errores 5xx en el nivel medio (200 usuarios). Se reportan avg, p95, throughput y error % por nivel. |

## 5. Implementación

### Archivos cambiados

| Archivo | Cambio |
|---|---|
| `codigo/catalog-lb/nginx.conf` | Nuevo balanceador Nginx con `upstream` de 3 réplicas y `least_conn`. |
| `codigo/docker-compose.yml` | `catalog-service-1/2/3`, servicio `catalog-lb`, healthchecks y `CATALOG_URL` apuntando al LB. |
| `codigo/api-gateway` | Sin cambios de código: solo cambia la variable `CATALOG_URL`. |
| `codigo/orders-service` | Sin cambios de código: `CATALOG_URL` apunta al LB. |
| `codigo/notifications-service` | Sin cambios de código: `CATALOG_URL` apunta al LB. |

### Comandos

```powershell
cd codigo
docker compose up -d --build
docker compose ps
curl.exe -s http://localhost:8000/api/catalog/products | Select-Object -First 1
```

## 6. Configuración relevante

```nginx
upstream catalog_backend {
    least_conn;
    server catalog-service-1:8001 max_fails=3 fail_timeout=10s;
    server catalog-service-2:8001 max_fails=3 fail_timeout=10s;
    server catalog-service-3:8001 max_fails=3 fail_timeout=10s;
    keepalive 32;
}
```

```yaml
api-gateway:
  environment:
    CATALOG_URL: http://catalog-lb:8001
```

## 7. Método de pruebas de carga

- **Herramienta:** Apache JMeter 5.6.3 (Java 24).
- **Plan:** `tests/kanasta.jmx` (versionado).
- **Flujo:** `GET /` (catálogo SSR) y `GET /producto/1` (detalle SSR), con `HTTP Cookie Manager` y aserción de código 200.
- **Niveles:** 1, 50, 200 y 500 usuarios; rampa de 30 s; ventana de 120 s; *warm-up* de 30 s.
- **Repeticiones:** 1 corrida por nivel (limitación de tiempo declarada). El script `tests/run.ps1` permite `-Runs 3`.
- **Condiciones:** mismo host, misma base de datos, mismo plan y misma duración antes/después. JMeter corre en la misma máquina que Docker Desktop (limitación declarada).
- **Comando:**

```powershell
# antes (rama main)
powershell -ExecutionPolicy Bypass -File tests/run.ps1 -Phase before
# después (rama feature/lab05-load-balancer)
powershell -ExecutionPolicy Bypass -File tests/run.ps1 -Phase after
python tests/summary.py
```

## 8. Resultados

<!-- RESULTS:START -->
Pendiente de ejecutar las pruebas.
<!-- RESULTS:END -->

## 9. Discusión

<!-- DISCUSSION:START -->
Pendiente.
<!-- DISCUSSION:END -->

## 10. Recomendaciones

1. **Medir antes de escalar.** Si el cuello real está en PostgreSQL, añadir réplicas del servicio no mejora el throughput; conviene medir el tiempo de la consulta y el uso de conexiones antes de decidir.
2. **Reutilizar el balanceador como borde.** El mismo Nginx puede terminar TLS (Lab 4) y balancear; en producción se reemplaza por un Ingress/Load Balancer administrado con *health checks* activos.

## Limitaciones

- JMeter y la aplicación comparten la misma máquina; los resultados incluyen la contención de CPU/RAM de Docker Desktop.
- Una sola instancia de PostgreSQL y una sola de `api-gateway`/`web` permanecen como posibles cuellos.
- Nginx resuelve los nombres de las réplicas al arrancar; si un contenedor cambia de IP en caliente, se recupera con `max_fails`/`fail_timeout`, no con resolución DNS dinámica.
- Una corrida por nivel: se declara para no presentar como repetible lo que no se repitió.
