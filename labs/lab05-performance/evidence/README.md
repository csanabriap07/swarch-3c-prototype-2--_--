# Evidencia del Laboratorio 5

## `api/` — medición formal (antes / después)

Carga sobre el conector del laboratorio, `API Gateway → Catalog`:

- `before/` y `after/`: archivos `.jtl` de JMeter por nivel (1, 50, 200 y 500 usuarios).
- `summary.csv`, `summary.md`, `summary.json`: tabla consolidada, incluida la comparación after vs before.
- `charts/`: latencia p95, throughput y tasa de error por número de usuarios.
- `report-before-*/`, `report-after-*/`: paneles HTML que genera JMeter.

Se genera con:

```powershell
python labs/lab05-performance/tests/summary.py
```

## `journey/` — corrida exploratoria del recorrido web (no comparable)

Corresponde al plan `tests/kanasta.jmx` (`GET /` y `GET /producto/1`, pasando por
Kanasta Web y su renderizado SSR). Se conserva como evidencia del diagnóstico:

- El throughput se estanca alrededor de 24–30 req/s tanto con una como con tres
  réplicas del catálogo: el cuello está en la capa SSR, no en el catálogo.
- La corrida "after" de esta carpeta se hizo antes de ajustar
  `max_connections` y antes de introducir el pool de conexiones, por lo que
  presenta errores `too many clients already`. **No se usa para la comparación
  formal.**

La comparación oficial es la de `api/`, donde ambas fases usan el mismo pool y
el mismo límite de conexiones, y la única variable es el balanceador.
