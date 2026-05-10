#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
servidor.py  –  Flask + SymPy para la Calculadora Física Raspberry Pi Pico W

Corre en Android/Termux o cualquier máquina con Python 3.
Expone API REST consumida por la interfaz web y el microcontrolador vía Wi-Fi.

Arranque:
    python3 servidor.py

Rutas:
    GET  /ping
    GET  /listar
    POST /predeterminado   {"id": "prob_A" | "prob_B"}
    POST /edo              {"ec": "y''+3*y'+2*y", "fg": "e^x", "ci": {...}}
    POST /wronskiano       {"ec": "x*y''+2*y'", "x0": 1, "W0": 2, "xf": 5}
    POST /laplace          {"ec": "y''+3*y'+2*y", "fg": "sin(x)", "ci": {...}}
    POST /ayuda            {"pregunta": "texto libre"}
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
from edo import resolver_edo, resolver_wronskiano, resolver_laplace, partir_texto

app = Flask(__name__)
CORS(app)   # Permite peticiones desde cualquier origen (interfaz web simuladora)

# ──────────────────────────────────────────────────────────────────────────────
# Problemas predeterminados cargados al arrancar

PROBLEMAS = {
    'prob_A': {
        'nombre':      'Wronskiano de Abel',
        'descripcion': 'x·y\'\' + 2y\' = 0, W(1)=2, hallar W(5)',
        'tipo':        'wronskiano',
        'datos':       {'ec': "x*y'' + 2*y'", 'x0': 1, 'W0': 2, 'xf': 5},
    },
    'prob_B': {
        'nombre':      'EDO orden 4',
        'descripcion': "y'''' - y = 0, solución general",
        'tipo':        'edo',
        'datos':       {'ec': "y'''' - y", 'fg': '0', 'ci': {}},
    },
}

# ──────────────────────────────────────────────────────────────────────────────
# Catálogo de módulos (usado por /listar)

MODULOS = [
    {
        'id':          'edo',
        'nombre':      'EDO lineal',
        'descripcion': (
            'Ecuaciones diferenciales ordinarias lineales con '
            'coeficientes constantes, orden 1-4. Soporta forzante '
            'arbitraria, detección de resonancia y condiciones iniciales.'
        ),
    },
    {
        'id':          'wronskiano',
        'nombre':      'Wronskiano (Abel)',
        'descripcion': (
            'Calcula W(x) mediante la fórmula de Abel. '
            'Extrae P(x) automáticamente de la ecuación normalizada '
            'a(x)y\'\'+b(x)y\'+c(x)y=0.'
        ),
    },
    {
        'id':          'laplace',
        'nombre':      'Transformada de Laplace',
        'descripcion': (
            'Resuelve EDO aplicando transformada de Laplace con '
            'condiciones iniciales incorporadas. '
            'La solución no contiene C1/C2 libres.'
        ),
    },
    {
        'id':          'ayuda',
        'nombre':      'Ayuda paso a paso',
        'descripcion': (
            'Explica cómo resolver un problema de ecuaciones '
            'diferenciales a partir de una pregunta en lenguaje natural.'
        ),
    },
]


# ──────────────────────────────────────────────────────────────────────────────
# Helpers internos

def _error(msg, code=400):
    """Respuesta de error con mensaje claro."""
    return jsonify({'error': msg, 'ok': False}), code


def _ok(data):
    """Respuesta exitosa."""
    data['ok'] = True
    return jsonify(data), 200


def _pantalla(pasos, max_chars=26):
    """
    Convierte lista de pasos a líneas de pantalla (máx. max_chars chars c/u).
    Listo para mostrar en ILI9341 o en la simulación web.
    """
    lineas = []
    for paso in pasos:
        lineas.extend(partir_texto(str(paso), max_chars))
    return lineas


def _resolver_por_tipo(tipo, datos):
    """Despacha la resolución al módulo correcto según tipo."""
    if tipo == 'wronskiano':
        return resolver_wronskiano(
            datos['ec'], datos['x0'], datos['W0'], datos['xf']
        )
    elif tipo == 'edo':
        return resolver_edo(
            datos['ec'], datos.get('fg', '0'), datos.get('ci', {})
        )
    elif tipo == 'laplace':
        return resolver_laplace(
            datos['ec'], datos.get('fg', '0'), datos.get('ci', {})
        )
    else:
        return {'error': f"Tipo desconocido: '{tipo}'"}


# ──────────────────────────────────────────────────────────────────────────────
# GET /ping  –  verificar que el servidor está activo

@app.route('/ping', methods=['GET'])
def ping():
    """
    Responde inmediatamente para confirmar que el servidor está en línea.
    Ejemplo: curl http://localhost:5000/ping
    """
    return _ok({'mensaje': 'Servidor activo', 'version': '2.0'})


# ──────────────────────────────────────────────────────────────────────────────
# GET /listar  –  lista de módulos disponibles

@app.route('/listar', methods=['GET'])
def listar():
    """
    Devuelve el catálogo de módulos matemáticos disponibles.
    Ejemplo: curl http://localhost:5000/listar
    """
    return _ok({'modulos': MODULOS, 'total': len(MODULOS)})


# ──────────────────────────────────────────────────────────────────────────────
# POST /predeterminado  –  resuelve uno de los problemas cargados

@app.route('/predeterminado', methods=['POST'])
def predeterminado():
    """
    Resuelve un problema predeterminado por su ID.
    Body: {"id": "prob_A"}
    Ejemplo: curl -X POST http://localhost:5000/predeterminado \\
                  -H 'Content-Type: application/json' \\
                  -d '{"id":"prob_A"}'
    """
    datos = request.get_json(silent=True) or {}
    pid   = str(datos.get('id', '')).strip()

    if not pid:
        return _error("Campo 'id' requerido")
    if pid not in PROBLEMAS:
        return _error(
            f"ID '{pid}' no reconocido. "
            f"Opciones disponibles: {list(PROBLEMAS.keys())}"
        )

    prob = PROBLEMAS[pid]
    res  = _resolver_por_tipo(prob['tipo'], prob['datos'])

    if 'error' in res:
        return _error(res['error'])

    res['pantalla']     = _pantalla(res.get('pasos', []))
    res['nombre']       = prob['nombre']
    res['descripcion']  = prob['descripcion']
    return _ok(res)


# ──────────────────────────────────────────────────────────────────────────────
# POST /edo  –  EDO lineal con forzante y condiciones iniciales opcionales

@app.route('/edo', methods=['POST'])
def ruta_edo():
    """
    Resuelve EDO lineal.
    Body: {
        "ec": "y'' + 3*y' + 2*y",
        "fg": "e^x",              (opcional, default "0")
        "ci": {"y(0)":"1","y'(0)":"0"}  (opcional)
    }
    Ejemplo:
        curl -X POST http://localhost:5000/edo \\
             -H 'Content-Type: application/json' \\
             -d '{"ec":"y'"'"''"'"'+3*y'"'"'+2*y","fg":"0"}'
    """
    datos = request.get_json(silent=True) or {}
    ec    = str(datos.get('ec', '')).strip()
    fg    = str(datos.get('fg', '0')).strip()
    ci    = datos.get('ci', {})

    if not ec:
        return _error("Campo 'ec' requerido (lado izquierdo de la EDO)")
    if not isinstance(ci, dict):
        return _error("Campo 'ci' debe ser un objeto {\"y(0)\":\"valor\",...}")

    res = resolver_edo(ec, fg, ci)

    if 'error' in res:
        return _error(res['error'])

    res['pantalla'] = _pantalla(res.get('pasos', []))
    return _ok(res)


# ──────────────────────────────────────────────────────────────────────────────
# POST /wronskiano  –  Wronskiano por fórmula de Abel

@app.route('/wronskiano', methods=['POST'])
def ruta_wronskiano():
    """
    Calcula el Wronskiano usando la fórmula de Abel.
    Body: {"ec": "x*y'' + 2*y'", "x0": 1, "W0": 2, "xf": 5}
    Ejemplo:
        curl -X POST http://localhost:5000/wronskiano \\
             -H 'Content-Type: application/json' \\
             -d '{"ec":"x*y'"'"''"'"'+2*y'"'"'","x0":1,"W0":2,"xf":5}'
    """
    datos = request.get_json(silent=True) or {}
    ec    = str(datos.get('ec', '')).strip()
    x0    = datos.get('x0')
    W0    = datos.get('W0')
    xf    = datos.get('xf')

    if not ec:
        return _error("Campo 'ec' requerido")
    for nombre, val in [('x0', x0), ('W0', W0), ('xf', xf)]:
        if val is None:
            return _error(f"Campo '{nombre}' requerido (número)")

    res = resolver_wronskiano(ec, x0, W0, xf)

    if 'error' in res:
        return _error(res['error'])

    res['pantalla'] = _pantalla(res.get('pasos', []))
    return _ok(res)


# ──────────────────────────────────────────────────────────────────────────────
# POST /laplace  –  Laplace con condiciones iniciales

@app.route('/laplace', methods=['POST'])
def ruta_laplace():
    """
    Resuelve EDO por transformada de Laplace con CI incorporadas.
    Body: {
        "ec": "y'' + 3*y' + 2*y",
        "fg": "sin(x)",
        "ci": {"y(0)": "0", "y'(0)": "1"}
    }
    Ejemplo:
        curl -X POST http://localhost:5000/laplace \\
             -H 'Content-Type: application/json' \\
             -d '{"ec":"y'"'"''"'"'+3*y'"'"'+2*y","fg":"sin(x)","ci":{"y(0)":"0","y'"'"'(0)":"1"}}'
    """
    datos = request.get_json(silent=True) or {}
    ec    = str(datos.get('ec', '')).strip()
    fg    = str(datos.get('fg', '0')).strip()
    ci    = datos.get('ci', {})

    if not ec:
        return _error("Campo 'ec' requerido")
    if not isinstance(ci, dict):
        return _error("Campo 'ci' debe ser un objeto")

    res = resolver_laplace(ec, fg, ci)

    if 'error' in res:
        return _error(res['error'])

    res['pantalla'] = _pantalla(res.get('pasos', []))
    return _ok(res)


# ──────────────────────────────────────────────────────────────────────────────
# POST /ayuda  –  asistente paso a paso (respuestas simuladas)

@app.route('/ayuda', methods=['POST'])
def ruta_ayuda():
    """
    Responde con pasos explicativos sobre un tema de EDO.
    Body: {"pregunta": "¿Cómo se calcula el Wronskiano?"}
    Ejemplo:
        curl -X POST http://localhost:5000/ayuda \\
             -H 'Content-Type: application/json' \\
             -d '{"pregunta":"como calcular wronskiano"}'
    """
    datos    = request.get_json(silent=True) or {}
    pregunta = str(datos.get('pregunta', '')).strip()

    if not pregunta:
        return _error("Campo 'pregunta' requerido")
    if len(pregunta) > 500:
        return _error("Pregunta demasiado larga (máx. 500 caracteres)")

    pasos = _generar_ayuda(pregunta)

    return _ok({
        'pregunta': pregunta,
        'pasos':    pasos,
        'pantalla': _pantalla(pasos),
    })


def _generar_ayuda(pregunta):
    """
    Genera pasos de ayuda según palabras clave de la pregunta.
    En producción conectar con LLM o base de conocimiento.
    """
    p = pregunta.lower()

    if 'wronskiano' in p or 'abel' in p:
        return [
            'Formula de Abel:',
            'W(x)=W(x0)*exp(-Integral_P)',
            '1. Normalizar: dividir por a(x)',
            '   y''+P(x)y''+Q(x)y=0',
            '2. P(x) = b(x)/a(x)',
            '3. Integrar P de x0 a x',
            '4. W(x)=W0*exp(-integral)',
            'Ejemplo: x*y\'\'+2y\'=0',
            '  P(x)=2/x, integral=2*ln(x)',
            '  W(x)=W0/x^2',
        ]
    elif 'laplace' in p:
        return [
            'Metodo de Laplace:',
            '1. Aplicar L{} a la EDO',
            '   L{y\'\'}=s^2*Y-s*y0-y\'0',
            '   L{y\'}=s*Y-y0',
            '   L{y}=Y(s)',
            '2. Sustituir CI',
            '3. Despejar Y(s)',
            '4. Fracciones parciales',
            '5. Inversa: y=L^-1{Y(s)}',
        ]
    elif 'resonancia' in p:
        return [
            'Resonancia en EDO:',
            'Ocurre cuando la forzante',
            'coincide con la solucion',
            'homogenea.',
            'Ejemplo: y\'\'+y=sin(x)',
            '  Homogenea: Acos(x)+Bsin(x)',
            '  forzante: sin(x) -- IGUAL',
            'Particular: y_p=x*(Acos+Bsin)',
            'Se multiplica por x^k',
            '(k=orden de la raiz)',
        ]
    elif 'orden 4' in p or 'cuarto' in p or 'orden4' in p:
        return [
            'EDO de orden 4:',
            '1. Ecuacion caracteristica:',
            '   r^4+ar^3+br^2+cr+d=0',
            '2. Raices reales r:',
            '   dan termino e^(rx)',
            '3. Raices complejas a+bi:',
            '   e^(ax)*(cos(bx)+sin(bx))',
            '4. Raiz repetida k veces:',
            '   (1+x+...+x^(k-1))*e^(rx)',
        ]
    elif 'condicion' in p or 'inicial' in p or ' ci ' in p:
        return [
            'Condiciones Iniciales:',
            '1. Resolver EDO completa',
            '   (con C1, C2, ...)',
            '2. Sustituir y(x0)=y0:',
            '   evaluar en x=x0',
            '3. Si hay y\'(0)=v0:',
            '   derivar y, evaluar',
            '4. Resolver sistema para',
            '   C1, C2, ...',
            '5. Sustituir valores',
        ]
    else:
        return [
            'Pasos generales para EDO:',
            '1. Identificar orden y tipo',
            '2. Resolver homogenea (fg=0)',
            '   r^n+...=0, hallar raices',
            '3. Hallar solucion particular',
            '   (variacion de parametros)',
            '4. y_total = y_h + y_p',
            '5. Aplicar CI si se dan',
            '   para hallar C1, C2...',
        ]


# ──────────────────────────────────────────────────────────────────────────────
# Manejo global de errores 404 y 500

@app.errorhandler(404)
def no_encontrado(e):
    rutas = ['/ping', '/listar', '/predeterminado', '/edo',
             '/wronskiano', '/laplace', '/ayuda']
    return jsonify({
        'error': f"Ruta no encontrada. Rutas disponibles: {rutas}",
        'ok': False,
    }), 404


@app.errorhandler(500)
def error_interno(e):
    return jsonify({
        'error': f"Error interno del servidor: {e}",
        'ok': False,
    }), 500


# ──────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    print("=" * 55)
    print("  Servidor Flask — Calculadora Física Pico W")
    print("=" * 55)
    print("Rutas disponibles:")
    print("  GET  /ping")
    print("  GET  /listar")
    print("  POST /predeterminado  {id: prob_A|prob_B}")
    print("  POST /edo             {ec, fg, ci}")
    print("  POST /wronskiano      {ec, x0, W0, xf}")
    print("  POST /laplace         {ec, fg, ci}")
    print("  POST /ayuda           {pregunta}")
    print("=" * 55)
    print("Escuchando en http://0.0.0.0:5000")
    app.run(host='0.0.0.0', port=5000, debug=True)
