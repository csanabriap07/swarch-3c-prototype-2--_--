# Laboratorio 5 — Performance & Scalability: Load Balancer

**Arquitectura de Software II — 2026-II**

| Campo | Detalle |
|---|---|
| Proyecto | Kanasta (tienda de barrio) |
| Equipo | 3-C |
| Integrantes | Rene Alejandro Barrero Gonzalez · Cristian Alejandro Sanabria Pinzon · Juan Mateo Rozo Torres · Daniel Esteban López Guaca |
| Patrón | **Load Balancer** (balanceo de carga entre réplicas del Catalog Service) |
| Repositorio | https://github.com/csanabriap07/swarch-3c-prototype-2--_-- |

> Resultados medidos en `evidence/api/summary.md`; gráficas en `evidence/api/charts/`. La corrida complementaria del recorrido web completo está en `evidence/journey/`.

## 1. Equipo y alcance

Kanasta es un sistema distribuido de 13 contenedores en su configuración base; con el patrón pasa a 15 (tres réplicas del catálogo y el balanceador). El **Catalog Service** es el candidato natural a cuello de botella: es el servicio que más se consulta (catálogo, detalle, opiniones, stock) y concentra las consultas más costosas (`JOIN` con `reviews`, `AVG`, `GROUP BY`).

El experimento mide el conector que estudia el laboratorio:

```
Cliente de carga (JMeter)
   → API Gateway
      → Catalog Load Balancer (Nginx, least_conn)
         → catalog-service-1 / -2 / -3
            → catalog-db (PostgreSQL)
```

Se eligió la ruta HTTP del gateway (`/api/catalog/...`) en lugar de la página SSR para **aislar el artefacto**: en el recorrido completo, Kanasta Web (Node) atiende primero y su costo de renderizado se mezcla con el del catálogo. Como evidencia complementaria se midió también el recorrido web (`GET /` y `GET /producto/1`): allí el cuello está en la capa SSR, no en el catálogo, y el balanceador no mejora el throughput (ver §9).

## 2. Vista arquitectónica (antes / después)

### Antes (una instancia)

```
api-gateway ──► catalog-service (1 worker Uvicorn) ──► catalog-db
orders-service ───────► catalog-service
notifications-service ► catalog-service
```

### Después (tres réplicas + balanceador)

```
api-gateway ──────────┐
orders-service ───────┼──► catalog-lb (Nginx, least_conn) ──┬──► catalog-service-1 ─┐
notifications-service ┘                                     ├──► catalog-service-2 ─┼──► catalog-db
                                                            └──► catalog-service-3 ─┘
```

Diagramas actualizados: `documentacion/arquitectura/vista-cc.png` y `vista-despliegue.png`.

## 3. Patrón y táctica

- **Patrón:** Load Balancer (nivel 7, balanceo entre réplicas sin estado).
- **Táctica asociada:** *Maintain multiple copies of computations* / *manage resources*.
- **Mecanismo:** Nginx recibe todas las peticiones del catálogo y elige la réplica con menos conexiones activas (`least_conn`). Aplica `max_fails=3` y `fail_timeout=10s`; si una réplica falla, la retira temporalmente y reintenta en otra (`proxy_next_upstream`). El header `X-Catalog-Upstream` permite ver qué réplica atendió cada petición.
- **Qué NO hace:** no añade caché, no cambia la lógica de negocio y no elimina los límites de PostgreSQL ni de la capa SSR.

## 4. Escenario de calidad (6 partes)

| Elemento | Definición |
|---|---|
| **Fuente** | Clientes del barrio navegando el catálogo (carga generada con JMeter sobre el API Gateway). |
| **Estímulo** | Ráfaga sostenida de `GET /api/catalog/products` y `GET /api/catalog/products/1` con 1, 50, 200 y 500 usuarios concurrentes. |
| **Artefacto** | `catalog-service`, su conexión a `catalog-db` y el conector `api-gateway → catalog`. |
| **Entorno** | Docker Compose local, PostgreSQL 16, tráfico normal creciente hasta sobrecarga; JMeter en el mismo equipo. |
| **Respuesta** | El balanceador reparte las peticiones entre las réplicas, retira temporalmente la que falla y reintenta en otra. |
| **Medida de respuesta** | p95 < 500 ms y throughput creciente al pasar de 1 a 3 réplicas, manteniendo 0 % de errores 5xx en los niveles bajos y medios. Se reportan avg, p50, p95, p99, throughput y error % por nivel. |

## 5. Implementación

### Cambios en la aplicación (prerrequisito, aplicado a **ambas** fases)

| Archivo | Cambio | Por qué |
|---|---|---|
| `codigo/catalog-service/app/database.py` | Pool de conexiones (`psycopg_pool`, máx. 20 por réplica) en lugar de abrir una conexión por petición. | Abrir una conexión por petición saturaba PostgreSQL y hacía que el número de réplicas no se tradujera en más throughput. Se aplicó a las dos fases para que la única variable medida sea el balanceador. |
| `codigo/catalog-service/requirements.txt` | `psycopg[binary,pool]`. | Dependencia del pool. |
| `codigo/docker-compose.yml` | `catalog-db` con `max_connections=200`. | Con el pool, tres réplicas necesitan más de las 100 conexiones por defecto. También se aplicó a la fase base (`docker-compose.base.yml`). |

### Cambios del patrón

| Archivo | Cambio |
|---|---|
| `codigo/catalog-lb/nginx.conf` | Nuevo balanceador Nginx con `upstream` de 3 réplicas, `least_conn`, reintentos y header de trazabilidad. |
| `codigo/docker-compose.yml` | `catalog-service-1/2/3`, servicio `catalog-lb`, healthchecks y `CATALOG_URL` apuntando al LB. |
| `codigo/api-gateway` | Sin cambios de código: solo cambia la variable `CATALOG_URL`. |
| `codigo/orders-service` | Sin cambios de código: `CATALOG_URL` apunta al LB. |
| `codigo/notifications-service` | Sin cambios de código: `CATALOG_URL` apunta al LB. |

### Comandos

```powershell
cd codigo
docker compose up -d --build --remove-orphans
docker compose ps

# Reparto entre réplicas (debe rotar entre las tres IPs)
1..12 | ForEach-Object { curl.exe -s -D - -o NUL http://localhost:8000/api/catalog/products } |
  Select-String "X-Catalog-Upstream"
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
catalog-lb:
  image: nginx:1.27-alpine
  volumes:
    - ./catalog-lb/nginx.conf:/etc/nginx/nginx.conf:ro
  depends_on:
    catalog-service-1: { condition: service_healthy }
    catalog-service-2: { condition: service_healthy }
    catalog-service-3: { condition: service_healthy }
```

```yaml
api-gateway:
  environment:
    CATALOG_URL: http://catalog-lb:8001
```

## 7. Método de pruebas de carga

- **Herramienta:** Apache JMeter 5.6.3 (Java 24).
- **Plan principal:** `tests/kanasta-api.jmx` (versionado), dos peticiones reales: lista de productos y detalle del producto 1, con aserción de código 200.
- **Plan complementario:** `tests/kanasta.jmx` (recorrido SSR `GET /` y `GET /producto/1`), usado para analizar el límite de la capa web.
- **Niveles:** 1, 50, 200 y 500 usuarios; rampa de 30 s; ventana total de 120 s por nivel; *warm-up* de 30 s.
- **Repeticiones:** 1 corrida por nivel (limitación de tiempo declarada). `tests/run.ps1` acepta `-Runs 3`.
- **Condiciones:** mismo equipo, misma base de datos, mismo plan y misma ventana antes/después. Entre fases solo cambian el número de réplicas y el balanceador.
- **Comando:**

```powershell
# Antes: compose base (1 réplica)
docker compose -f codigo/docker-compose.base.yml up -d
powershell -ExecutionPolicy Bypass -File labs/lab05-performance/tests/run.ps1 -Phase before

# Después: compose con balanceador (3 réplicas)
docker compose -f codigo/docker-compose.yml up -d --build --remove-orphans
powershell -ExecutionPolicy Bypass -File labs/lab05-performance/tests/run.ps1 -Phase after

python labs/lab05-performance/tests/summary.py
```

## 8. Resultados

<!-- RESULTS:START -->
### Tabla consolidada

Carga sobre `API Gateway → Catalog`, misma base de datos, mismo pool de conexiones y misma ventana en ambas fases. Fuente: `evidence/api/summary.csv`.

| Fase | Usuarios | Muestras | Avg (ms) | p95 (ms) | Throughput (req/s) | Errores |
|---|---:|---:|---:|---:|---:|---:|
| before | 1 | 19 012 | 6.2 | 12.0 | 158.6 | 0.00 % |
| before | 50 | 25 237 | 208.8 | 359.0 | 210.2 | 0.00 % |
| before | 200 | 25 393 | 830.7 | 1 205.0 | 210.6 | 0.00 % |
| before | 500 | 24 092 | 2 202.1 | 3 282.0 | 197.4 | 0.00 % |
| after | 1 | 18 167 | 6.5 | 12.0 | 151.6 | 0.00 % |
| after | 50 | 37 480 | 140.4 | 281.0 | 312.5 | 0.00 % |
| after | 200 | 38 030 | 553.9 | 880.0 | 316.2 | 0.00 % |
| after | 500 | 36 242 | 1 460.1 | 2 323.0 | 298.4 | 0.00 % |

### Comparación después vs antes

| Usuarios | p95 antes | p95 después | Δ p95 | Throughput antes | Throughput después | Δ throughput |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 12.0 ms | 12.0 ms | 0.0 % | 158.6 req/s | 151.6 req/s | −4.4 % |
| 50 | 359.0 ms | 281.0 ms | **−21.7 %** | 210.2 req/s | 312.5 req/s | **+48.7 %** |
| 200 | 1 205.0 ms | 880.0 ms | **−27.0 %** | 210.6 req/s | 316.2 req/s | **+50.1 %** |
| 500 | 3 282.0 ms | 2 323.0 ms | **−29.2 %** | 197.4 req/s | 298.4 req/s | **+51.1 %** |

### Gráficas

![Latencia p95 vs usuarios](evidence/api/charts/latency.svg)

![Throughput vs usuarios](evidence/api/charts/throughput.svg)

![Tasa de error vs usuarios](evidence/api/charts/errors.svg)

### Prueba de tolerancia a fallos

Con `catalog-service-2` detenido, las 20 peticiones posteriores respondieron `200` y se repartieron 10/10 entre las dos réplicas sanas (`tests/failover.ps1`). Nginx dejó de enviar tráfico a la réplica caída y no hubo errores para el cliente.
<!-- RESULTS:END -->

## 9. Discusión

<!-- DISCUSSION:START -->
**1. El patrón mejora el throughput ~50 %, no 3×.** Tres réplicas triplican la capacidad de cómputo del catálogo, pero el throughput solo pasa de ~210 a ~315 req/s. El resto del sistema (un `api-gateway`, una PostgreSQL y el propio JMeter compitiendo por CPU en el mismo equipo) queda como cuello. Es el comportamiento esperado de un *scale-out* parcial: se mejora el artefacto, no todo el sistema.

**2. El punto de rodilla está alrededor de 200 usuarios.** Con 3 réplicas, entre 50 y 200 usuarios el throughput sube de 312 a 316 req/s y el p95 pasa de 281 a 880 ms: a partir de ahí se satura. De 200 a 500 usuarios el throughput incluso baja (316 → 298 req/s) mientras el p95 se multiplica por 2.6 (880 → 2 323 ms). La latencia crece sin ganancia de throughput: señal clásica de saturación.

**3. Con un solo usuario no hay mejora (e incluso una leve pérdida).** 12 ms de p95 en ambas fases; el −4.4 % de throughput es ruido de medición. El balanceador solo aporta cuando hay concurrencia real que repartir.

**4. El anti-patrón de conexiones era el verdadero techo.** En una primera corrida, con tres réplicas y el código original (una conexión a PostgreSQL por petición), aparecieron errores `FATAL: sorry, too many clients already` y hasta 27 % de fallos a 200/500 usuarios: tres réplicas multiplicaban por tres las conexiones y agotaban las 100 del motor. Se corrigió con un pool (`máx. 20` por réplica) y `max_connections=200`, **aplicado a ambas fases**. Sin ese arreglo, el patrón no se podía medir y además empeoraba la disponibilidad.

**5. La ruta web completa no mejora con este patrón.** En la corrida exploratoria (`evidence/journey/`, `GET /` y `/producto/1`), el throughput se quedó en ~24–30 req/s con una y con tres réplicas: el cuello está en Kanasta Web (SSR) y en las llamadas secuenciales que hace por página. Balancear el catálogo no arregla un cuello aguas arriba; para eso habría que replicar `web` o cachear la página.

**6. El failover funciona.** Al detener una réplica, Nginx la retiró y el 100 % de las peticiones siguieron respondiendo por las otras dos, sin errores (20/20). El costo es que, durante la caída, la capacidad baja a dos tercios.
<!-- DISCUSSION:END -->

## 10. Recomendaciones

1. **Eliminar el anti-patrón antes de escalar.** Con una conexión nueva a PostgreSQL por petición, tres réplicas no mejoraban el throughput y además agotaban las 100 conexiones del motor. El pool fue condición necesaria para que el patrón rindiera.
2. **Escalar el componente correcto.** En el recorrido web completo, Kanasta Web (SSR) satura antes que el catálogo; balancear el catálogo no mejora la página si el cuello está en la capa de presentación.
3. **Usar el balanceador como borde.** El mismo Nginx puede terminar TLS (Lab 4) y balancear; en producción se reemplaza por un Ingress o Load Balancer administrado con *health checks* activos.

## Limitaciones

- JMeter y la aplicación comparten la misma máquina; los resultados incluyen la contención de CPU/RAM de Docker Desktop.
- Una sola instancia de PostgreSQL, de `api-gateway` y de `web` permanecen como posibles cuellos.
- Nginx resuelve los nombres de las réplicas al arrancar; si un contenedor cambia de IP en caliente, se recupera con `max_fails`/`fail_timeout`, no con resolución DNS dinámica.
- Una corrida por nivel: se declara para no presentar como repetible lo que no se repitió.
