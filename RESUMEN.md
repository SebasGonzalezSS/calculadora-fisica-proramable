# Calculadora Física – Raspberry Pi Pico W + ILI9341 + Flask/SymPy

## Descripción del sistema

Calculadora científica física basada en:
- **Hardware**: Raspberry Pi Pico W + pantalla ILI9341 240×320 + teclado matricial
- **Backend**: servidor Flask + SymPy corriendo en Android/Termux (o cualquier PC)
- **Simulador**: interfaz web `calculadora_v2.html` que replica la pantalla real

---

## Archivos entregados

| Archivo | Líneas | Descripción |
|---------|--------|-------------|
| `edo.py` | ~310 | Módulo matemático SymPy; parser, EDO, Wronskiano, Laplace, tests |
| `servidor.py` | ~280 | API Flask REST con CORS; 7 rutas |
| `calculadora_v2.html` | ~700 | Simulador web ILI9341 240×320 + teclado científico |
| `RESUMEN.md` | — | Este archivo |

---

## Qué cambió respecto a versiones anteriores

### `edo.py`
- **Parser universal** (`parsear_expresion`): acepta `y'`, `y''`, `y'''`, `y''''`
  y notación `e^x` / `e^(ax)`. Multiplicación implícita `2y → 2*y`.
- **`_coeficientes_lineales`**: extrae coeficientes usando símbolos auxiliares
  `__d0__`…`__d4__`; funciona con `a(x)·y'' + b(x)·y'` de coeficientes variables.
- **`resolver_edo`**: usa `dsolve`, detecta resonancia buscando `x*(exp|sin|cos)`
  en la solución, aplica CI con un solver de sistema lineal.
- **`resolver_wronskiano`**: implementa la fórmula de Abel completa.
  Extrae `P(x) = b(x)/a(x)` automáticamente, calcula `∫P dt` de `x0` a `xf`.
- **`resolver_laplace`**: usa `dsolve(ics=...)` para garantizar que no queden
  `C1`/`C2` libres. Muestra `L{f(x)} = F(s)` como información educativa.
- **`partir_texto`**: nuevo algoritmo que nunca corta `sin(`, `cos(`, `exp(`,
  `sqrt(`, `ln(`, `arc` entre líneas. Prefiere cortar en espacio o antes de `+`/`-`.
- **5 tests** que cubren: EDO libre, EDO orden 4, Wronskiano, Laplace con CI,
  EDO con CI.

### `servidor.py`
- **CORS** habilitado con `flask-cors` (peticiones desde cualquier origen).
- **7 rutas** completamente documentadas con ejemplos `curl`.
- `_pantalla()`: convierte pasos a líneas de ≤ 26 chars lista para ILI9341.
- Manejo de errores 400/404/500 con mensajes claros en JSON.
- `_generar_ayuda()`: respuestas educativas para Wronskiano, Laplace, resonancia,
  EDO orden 4, condiciones iniciales, y tema general.

### `calculadora_v2.html`
- **Pantalla simulada** ILI9341 exactamente 240×320 px, fondo negro, colores reales.
- **Menú principal** → Ec. Diferenciales → submenú (EDO / Wronskiano / Laplace / Ayuda).
- **Problemas predeterminados**: prob_A (Wronskiano) y prob_B (EDO orden 4).
- **Editor de ecuaciones**: teclado construye la ecuación carácter a carácter.
  El botón `'` acumula primas: `y` → `y'` → `y''` → `y'''` → `y''''`.
- **Teclado científico completo** (35 teclas): números, operadores, `sin/cos/tan/ln/exp/√`,
  `y`, `'`, `x`, `π`, navegación `▲▼◄►`, `ENT`, `AC`, `⌫`, `W[]`, `L{}`.
- **Fracciones resaltadas** en cyan mediante regex `a/b` → `<span class="frac">`.
- **Barra de scroll** visual proporcional.
- **Paginación**: resultados largos se dividen en páginas (30 líneas/página),
  se navega con `◄►`.
- **Panel de estado**: modo, página actual/total, estado servidor (OK/--).
- **Campo URL editable** del servidor + botón "Test" para verificar conexión.
- **Teclado PC**: `↑↓` para navegar, `←→` para páginas, `Enter`, `Escape`, `Backspace`.

---

## Instalación de dependencias

```bash
pip3 install sympy flask flask-cors
```

En Termux (Android):
```bash
pkg install python
pip install sympy flask flask-cors
```

---

## Cómo probar cada parte

### 1. Probar `edo.py` directamente

```bash
python3 edo.py
```

Salida esperada:
```
=======================================================
  TESTS  edo.py  –  Calculadora Física Pico W
=======================================================
=== Test 1: EDO libre (homogénea) ===
  PASS ✓
=== Test 2: EDO orden 4 ===
  PASS ✓
=== Test 3: Wronskiano (x·y'' + 2y' = 0) ===
  W(5) numérico : 0.080000
  PASS ✓
=== Test 4: Laplace con CI ===
  PASS ✓
=== Test 5: EDO con CI ===
  y(x) = cos(2*x)
  PASS ✓
  Resultado: 5/5 tests pasaron
```

### 2. Arrancar el servidor

```bash
python3 servidor.py
```

### 3. Probar rutas con curl

```bash
# Ping
curl http://localhost:5000/ping

# Listar módulos
curl http://localhost:5000/listar

# Problema predeterminado A (Wronskiano)
curl -X POST http://localhost:5000/predeterminado \
     -H 'Content-Type: application/json' \
     -d '{"id":"prob_A"}'

# Problema predeterminado B (EDO orden 4)
curl -X POST http://localhost:5000/predeterminado \
     -H 'Content-Type: application/json' \
     -d '{"id":"prob_B"}'

# EDO con forzante y CI
curl -X POST http://localhost:5000/edo \
     -H 'Content-Type: application/json' \
     -d '{"ec":"y'"'"''"'"'+4*y","fg":"0","ci":{"y(0)":"1","y'"'"'(0)":"0"}}'

# Wronskiano
curl -X POST http://localhost:5000/wronskiano \
     -H 'Content-Type: application/json' \
     -d '{"ec":"x*y'"'"''"'"'+2*y'"'"'","x0":1,"W0":2,"xf":5}'

# Laplace
curl -X POST http://localhost:5000/laplace \
     -H 'Content-Type: application/json' \
     -d '{"ec":"y'"'"''"'"'+3*y'"'"'+2*y","fg":"sin(x)","ci":{"y(0)":"0","y'"'"'(0)":"1"}}'

# Ayuda
curl -X POST http://localhost:5000/ayuda \
     -H 'Content-Type: application/json' \
     -d '{"pregunta":"como calcular wronskiano"}'
```

Respuestas esperadas:
- `/ping` → `{"mensaje":"Servidor activo","ok":true,"version":"2.0"}`
- `/predeterminado prob_A` → `{"W_xf":"2/25","W_xf_numerico":0.08,...}`
- `/laplace` → solución **sin** C1/C2

### 4. Abrir el simulador web

Abrir `calculadora_v2.html` directamente en el navegador (no requiere servidor web).
Si el servidor Flask está corriendo:
1. Escribir URL del servidor en el campo inferior: `http://localhost:5000`
2. Clic en "▶ Test" para verificar conexión (aparece "● Activo")
3. Navegar con las flechas del teclado o los botones en pantalla
4. Seleccionar "Predeterminados" → prob_A para ver resultado inmediato

---

## Estructura de la API

### Respuesta exitosa
```json
{
  "ok": true,
  "solucion": "...",
  "pasos": ["paso 1", "paso 2", ...],
  "pantalla": ["linea1 ≤26ch", "linea2 ≤26ch", ...]
}
```

### Respuesta de error
```json
{
  "ok": false,
  "error": "Descripción clara del problema"
}
```

---

## Notas técnicas

- `partir_texto` en Python y JavaScript implementan el **mismo algoritmo**,
  garantizando que la pantalla ILI9341 física y el simulador web muestren
  exactamente el mismo texto.
- El botón `'` (prima) en el teclado acumula primas sobre `y`:
  presionar 4 veces da `y''''`. Presionar en otro contexto inserta `y'`.
- El simulador **no requiere** servidor Flask para funcionar; si no hay conexión,
  muestra el error claramente y permite seguir navegando.
- Los resultados de `resolver_laplace` usan `dsolve(ics=...)` de SymPy 1.8+,
  que garantiza la solución sin constantes libres.
