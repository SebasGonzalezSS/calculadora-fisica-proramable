#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
edo.py  –  Módulo matemático con SymPy para la Calculadora Física Raspberry Pi Pico W
Resuelve EDOs lineales, Wronskiano (fórmula de Abel) y Laplace con condiciones iniciales.

Uso:
    python3 edo.py          → ejecuta los 5 tests
    import edo; edo.resolver_edo("y'' + 3*y' + 2*y", "e^x")
"""

import re
import sympy as sp
from sympy import (
    symbols, Function, dsolve, Eq, exp, sin, cos, tan, sqrt, pi,
    integrate, diff, simplify, latex, solve,
    laplace_transform, apart, ln,
)
from sympy.parsing.sympy_parser import (
    parse_expr,
    standard_transformations,
    implicit_multiplication_application,
)

# ──────────────────────────────────────────────────────────────────────────────
# Símbolos y configuración global

x = symbols('x')
y = Function('y')

_TRANSFORMS = standard_transformations + (implicit_multiplication_application,)

_LOCAL_BASE = {
    'y': y, 'x': x,
    'exp': exp, 'sin': sin, 'cos': cos, 'tan': tan,
    'sqrt': sqrt, 'ln': ln, 'log': ln, 'pi': pi,
    'Derivative': sp.Derivative, 'E': sp.E,
}


# ──────────────────────────────────────────────────────────────────────────────
# PARSER UNIVERSAL

def parsear_expresion(texto):
    """
    Preprocesa texto con notación física de derivadas y exponencial natural.

    Conversiones aplicadas:
      y''''  →  Derivative(y(x),x,4)
      y'''   →  Derivative(y(x),x,3)
      y''    →  Derivative(y(x),x,2)
      y'     →  Derivative(y(x),x,1)
      y      →  y(x)   (solo cuando aparece sola)
      e^(ax) →  exp(ax)
      2y(x)  →  2*y(x)   (multiplicación implícita numérica)

    Devuelve str listo para parse_expr().
    """
    t = texto.strip()

    # Exponencial: e^(expr) y e^var/número
    t = re.sub(r'\be\^(\([^)]+\))', r'exp\1', t)
    t = re.sub(r'\be\^(-?\w+)', r'exp(\1)', t)

    # Derivadas: del orden más alto al más bajo (evita doble sustitución)
    t = re.sub(r"y''''", 'Derivative(y(x),x,4)', t)
    t = re.sub(r"y'''",  'Derivative(y(x),x,3)', t)
    t = re.sub(r"y''",   'Derivative(y(x),x,2)', t)
    t = re.sub(r"y'",    'Derivative(y(x),x,1)', t)

    # y sola (no seguida de paréntesis: evitar y(x) → y(x)(x))
    t = re.sub(r'\by\b(?!\()', 'y(x)', t)

    # Multiplicación implícita numérica antes de funciones/derivadas
    t = re.sub(r'(\d)(y\(|Derivative|exp|sin|cos|tan|sqrt|ln|log)', r'\1*\2', t)

    return t


def _parse(texto_raw):
    """
    Parsea string preprocesado con parsear_expresion().
    Devuelve expresión SymPy.
    """
    return parse_expr(
        parsear_expresion(texto_raw),
        local_dict=_LOCAL_BASE,
        transformations=_TRANSFORMS,
    )


# ──────────────────────────────────────────────────────────────────────────────
# EXTRACTOR DE COEFICIENTES LINEALES

def _coeficientes_lineales(lhs_str):
    """
    Para a(x)·y^(n) + b(x)·y^(n-1) + ... dado como string del lado izquierdo,
    extrae el coeficiente de cada derivada usando símbolos auxiliares.

    Devuelve dict {orden_int: coeficiente_sympy}, e.g. {2: x, 1: 2, 0: 0}.
    """
    # Preprocesar con el parser universal
    ec = parsear_expresion(lhs_str)

    # Sustituir cada token de derivada por símbolo auxiliar único
    ec = ec.replace('Derivative(y(x),x,4)', '__d4__')
    ec = ec.replace('Derivative(y(x),x,3)', '__d3__')
    ec = ec.replace('Derivative(y(x),x,2)', '__d2__')
    ec = ec.replace('Derivative(y(x),x,1)', '__d1__')
    ec = ec.replace('y(x)', '__d0__')

    d0, d1, d2, d3, d4 = symbols('__d0__ __d1__ __d2__ __d3__ __d4__')
    ld = {**_LOCAL_BASE, '__d0__': d0, '__d1__': d1, '__d2__': d2,
          '__d3__': d3, '__d4__': d4}

    expr = parse_expr(ec, local_dict=ld, transformations=_TRANSFORMS)

    coefs = {}
    for orden, sym in [(4, d4), (3, d3), (2, d2), (1, d1), (0, d0)]:
        c = expr.coeff(sym)
        if c != 0:
            coefs[orden] = simplify(c)

    return coefs


# ──────────────────────────────────────────────────────────────────────────────
# RESOLVER EDO

def resolver_edo(ec, fg='0', ci=None):
    """
    Resuelve cualquier EDO lineal con coeficientes constantes.

    Parámetros
    ----------
    ec  : str  –  lado izquierdo, e.g. "y'' + 3*y' + 2*y"
    fg  : str  –  función forzante, e.g. "e^x", "sin(x)", "0"
    ci  : dict –  condiciones iniciales, e.g. {"y(0)":"1", "y'(0)":"0"}

    Devuelve dict
    -------------
    solucion   : str (representación plana de y(x), legible en pantalla)
    tipo       : "homogénea" | "particular" | "con CI"
    resonancia : bool
    pasos      : lista de str (descripción paso a paso, max ~50 chars c/u)
    """
    ci = ci or {}
    pasos = []

    try:
        lhs  = _parse(ec)
        rhs  = _parse(fg) if fg.strip() not in ('', '0') else sp.Integer(0)
        ecu  = Eq(lhs, rhs)
        pasos.append(f"EDO: {ec} = {fg}")

        # Solución general con dsolve
        sol_gen = dsolve(ecu, y(x))
        pasos.append(f"Sol. general: {sol_gen.rhs}")

        # Detectar resonancia (término xn·exp/sin/cos en la particular)
        sol_str    = str(sol_gen.rhs)
        resonancia = bool(re.search(r'x\s*\*\s*(exp|sin|cos)', sol_str))
        if resonancia:
            pasos.append("Resonancia detectada (forzante = homogenea)")

        # Aplicar condiciones iniciales
        if ci:
            sol_final = _aplicar_ci(sol_gen, ci, pasos)
            tipo = 'con CI'
        else:
            sol_final = sol_gen
            tipo = 'homogénea' if fg.strip() in ('', '0') else 'particular'

        sol_rhs = sol_final.rhs if hasattr(sol_final, 'rhs') else sol_final

        return {
            'solucion':   str(sol_rhs),
            'ecuacion':   str(ecu),
            'tipo':       tipo,
            'resonancia': resonancia,
            'pasos':      pasos,
        }

    except Exception as e:
        return {'error': str(e), 'pasos': pasos}


def _aplicar_ci(sol_gen, ci, pasos):
    """
    Aplica condiciones iniciales a la solución general.
    Resuelve el sistema para C1, C2, … y devuelve solución particular.
    """
    consts = sorted(
        [c for c in sol_gen.free_symbols if str(c).startswith('C')],
        key=str,
    )
    if not consts:
        return sol_gen

    eqs_ci = []
    for cond, val_str in ci.items():
        val    = sp.sympify(val_str)
        primas = cond.count("'")
        m      = re.search(r'\((.+?)\)', cond)
        x0     = sp.sympify(m.group(1)) if m else sp.Integer(0)
        expr   = diff(sol_gen.rhs, x, primas).subs(x, x0)
        eqs_ci.append(Eq(expr, val))
        pasos.append(f"CI {cond}={val_str}: {expr} = {val}")

    vals = solve(eqs_ci, consts)

    if isinstance(vals, dict):
        result = sol_gen.subs(vals)
    elif isinstance(vals, list) and vals:
        result = sol_gen.subs(dict(zip(consts, vals[0])))
    else:
        result = sol_gen

    pasos.append(f"Sol. con CI: {result.rhs}")
    return result


# ──────────────────────────────────────────────────────────────────────────────
# WRONSKIANO (FÓRMULA DE ABEL)

def resolver_wronskiano(ec, x0, W0, xf):
    """
    Calcula W(xf) usando la fórmula de Abel:
        W(x) = W(x0) · exp(−∫_{x0}^{x} P(t) dt)

    Para  a(x)·y'' + b(x)·y' + c(x)·y = 0  →  P(x) = b(x) / a(x).
    El orden más alto detectado determina qué coeficiente es a(x).

    Parámetros
    ----------
    ec  : str           – ecuación homogénea (e.g. "x*y'' + 2*y'")
    x0  : int/float/str – punto inicial donde se conoce W0
    W0  : int/float/str – W(x0) dado
    xf  : int/float/str – punto donde se evalúa W

    Devuelve dict
    -------------
    W_xf           : str  (expresión exacta)
    W_xf_numerico  : float
    P_x            : str
    integral_P     : str  (valor de ∫_{x0}^{xf} P(t)dt)
    W_general      : str  (W(x) simbólico)
    pasos          : lista de str
    """
    pasos = []
    try:
        x0v = sp.sympify(str(x0))
        W0v = sp.sympify(str(W0))
        xfv = sp.sympify(str(xf))

        coefs      = _coeficientes_lineales(ec)
        pasos.append(f"Ecuacion: {ec}")
        pasos.append(f"Coeficientes: {coefs}")

        if len(coefs) < 1:
            raise ValueError("No se detectaron coeficientes en la ecuación")

        orden_max = max(coefs)                        # orden de la derivada más alta
        a = coefs[orden_max]                          # coef de y^(n)
        b = coefs.get(orden_max - 1, sp.Integer(0))   # coef de y^(n-1)

        P = simplify(b / a)
        pasos.append(f"a(x) = {a}")
        pasos.append(f"b(x) = {b}")
        pasos.append(f"P(x) = b/a = {P}")

        # ∫_{x0}^{xf} P(t) dt
        t_sym      = symbols('t')
        P_t        = P.subs(x, t_sym)
        integ_def  = simplify(integrate(P_t, (t_sym, x0v, xfv)))
        pasos.append(f"Integral P: {x0v} a {xfv} = {integ_def}")

        # W(xf) por fórmula de Abel
        W_xf = simplify(W0v * exp(-integ_def))
        pasos.append(f"W({xfv}) = {W0v}*exp(-{integ_def}) = {W_xf}")

        W_num = float(W_xf.evalf())

        # Fórmula general W(x) con variable xg para evitar conflicto
        xg        = symbols('xg')
        integ_gen = integrate(P_t, (t_sym, x0v, xg))
        W_gen_raw = simplify(W0v * exp(-integ_gen))
        W_gen     = str(W_gen_raw.subs(xg, symbols('x')))
        pasos.append(f"W(x) = {W_gen}")

        return {
            'W_xf':          str(W_xf),
            'W_xf_numerico': W_num,
            'P_x':           str(P),
            'integral_P':    str(integ_def),
            'W_general':     W_gen,
            'pasos':         pasos,
        }

    except Exception as e:
        return {'error': str(e), 'pasos': pasos}


# ──────────────────────────────────────────────────────────────────────────────
# TRANSFORMADA DE LAPLACE CON CONDICIONES INICIALES

def resolver_laplace(ec, fg='0', ci=None):
    """
    Resuelve EDO usando transformada de Laplace con CI incorporadas.
    Usa dsolve(ics=...) para garantizar que no queden C1/C2 libres.

    Parámetros
    ----------
    ec  : str  – lado izquierdo, e.g. "y'' + 3*y' + 2*y"
    fg  : str  – forzante, e.g. "sin(x)", "e^x", "0"
    ci  : dict – {"y(0)":"0", "y'(0)":"1"}

    Devuelve dict
    -------------
    solucion : str (y(x) sin constantes libres)
    Y_s      : str (descripción de Y(s))
    pasos    : lista de str
    """
    ci = ci or {'y(0)': '0', "y'(0)": '0'}
    pasos = []

    try:
        # Parsear valores de CI
        y0   = sp.sympify(ci.get('y(0)',   '0'))
        dy0  = sp.sympify(ci.get("y'(0)",  '0'))
        d2y0 = sp.sympify(ci.get("y''(0)", '0'))
        pasos.append(f"CI: y(0)={y0}, y'(0)={dy0}")

        lhs = _parse(ec)
        rhs = _parse(fg) if fg.strip() not in ('', '0') else sp.Integer(0)
        ecu = Eq(lhs, rhs)
        pasos.append(f"EDO: {ecu}")

        # Construir dict ics para dsolve
        ics = {y(0): y0, y(x).diff(x).subs(x, 0): dy0}
        coefs = _coeficientes_lineales(ec)
        if coefs and max(coefs) >= 3:
            ics[y(x).diff(x, 2).subs(x, 0)] = d2y0

        # Resolver con condiciones iniciales integradas
        pasos.append("Aplicando Laplace + CI mediante dsolve(ics=...)")
        sol = dsolve(ecu, y(x), ics=ics)
        pasos.append(f"Solucion: {sol.rhs}")

        # Verificar que no quedaron constantes libres
        libres = [c for c in sol.rhs.free_symbols if str(c).startswith('C')]
        if libres:
            pasos.append(f"Ajustando CI residuales: {libres}")
            sol = _aplicar_ci(sol, ci, pasos)

        # Mostrar transformada de la forzante como información educativa
        s_var = symbols('s')
        try:
            F_s, *_ = laplace_transform(rhs, x, s_var, noconds=True)
            pasos.append(f"L{{f(x)}} = F(s) = {F_s}")
            Y_s_desc = str(F_s)
        except Exception:
            Y_s_desc = "ver pasos"

        sol_rhs = sol.rhs if hasattr(sol, 'rhs') else sol

        return {
            'solucion': str(simplify(sol_rhs)),
            'Y_s':      Y_s_desc,
            'pasos':    pasos,
        }

    except Exception as e:
        return {'error': str(e), 'pasos': pasos}


# ──────────────────────────────────────────────────────────────────────────────
# PARTIR TEXTO PARA PANTALLA

def partir_texto(texto, max_chars=26):
    """
    Parte 'texto' en líneas de máximo max_chars caracteres para la pantalla.

    Reglas de corte:
      1. Busca espacio o inicio de operador (+, -) hacia atrás desde max_chars
      2. Nunca corta en medio de función: sin(, cos(, tan(, exp(, sqrt(, ln(
      3. Devuelve lista de strings (cada uno ≤ max_chars chars)
    """
    PROTEGIDAS = ('sin(', 'cos(', 'tan(', 'exp(', 'sqrt(', 'ln(', 'log(', 'arc')

    if len(texto) <= max_chars:
        return [texto]

    lineas = []
    resto  = texto

    while len(resto) > max_chars:
        corte = max_chars

        # Buscar punto de corte ideal hacia atrás
        for i in range(min(max_chars, len(resto) - 1), 0, -1):
            c    = resto[i]
            prev = resto[i - 1] if i > 0 else ''
            if c == ' ':
                corte = i
                break
            # Cortar ANTES de + o - binarios (no después de e/E o paréntesis)
            if c in ('+', '-') and prev not in ('e', 'E', '(', '^'):
                corte = i
                break

        # Verificar que no cortamos dentro de una función protegida
        fragmento = resto[:corte]
        for prot in PROTEGIDAS:
            for k in range(1, len(prot)):
                if fragmento.endswith(prot[:k]):
                    # Retroceder hasta antes del inicio de la función
                    pos = len(fragmento) - k
                    for j in range(pos - 1, 0, -1):
                        if resto[j] in (' ', '+', '-', '*', '/'):
                            corte = j
                            break
                    else:
                        corte = max(1, pos)
                    break

        lineas.append(resto[:corte].rstrip())
        resto = resto[corte:].lstrip()

    if resto:
        lineas.append(resto)

    return lineas


# ──────────────────────────────────────────────────────────────────────────────
# TESTS (5 casos)

def _test_edo_libre():
    """Test 1: EDO homogénea y'' + 3y' + 2y = 0"""
    print("\n=== Test 1: EDO libre (homogénea) ===")
    res = resolver_edo("y'' + 3*y' + 2*y", "0")
    assert 'error' not in res, f"ERROR: {res.get('error')}"
    print(f"  solución  : {res['solucion']}")
    print(f"  tipo      : {res['tipo']}")
    assert res['tipo'] == 'homogénea', f"Se esperaba 'homogénea', got '{res['tipo']}'"
    assert not res['resonancia'],       "No debe haber resonancia en homogénea pura"
    # La solución debe contener exponenciales
    assert 'exp' in res['solucion'] or 'C1' in res['solucion'], \
        "La solución debe contener exp o constantes"
    print("  PASS ✓")
    return True


def _test_edo_orden4():
    """Test 2: EDO de orden 4: y'''' - y = 0"""
    print("\n=== Test 2: EDO orden 4 (y'''' - y = 0) ===")
    res = resolver_edo("y'''' - y", "0")
    assert 'error' not in res, f"ERROR: {res.get('error')}"
    print(f"  solución  : {res['solucion']}")
    assert res['tipo'] == 'homogénea'
    # Raíces: r=1, r=-1, r=i, r=-i → e^x, e^(-x), cos(x), sin(x)
    sol = res['solucion']
    assert any(tok in sol for tok in ('exp', 'sin', 'cos', 'cosh', 'sinh')), \
        "La solución de y''''=y debe tener exp o trig/hiperbólicas"
    print("  PASS ✓")
    return True


def _test_wronskiano():
    """Test 3: Wronskiano de x*y'' + 2y' = 0, W(1)=2, evaluar en x=5"""
    print("\n=== Test 3: Wronskiano (x·y'' + 2y' = 0) ===")
    res = resolver_wronskiano("x*y'' + 2*y'", 1, 2, 5)
    assert 'error' not in res, f"ERROR: {res.get('error')}"
    print(f"  P(x)          : {res['P_x']}")
    print(f"  ∫P dt (1→5)   : {res['integral_P']}")
    print(f"  W(5) exacto   : {res['W_xf']}")
    print(f"  W(5) numérico : {res['W_xf_numerico']:.6f}")
    # W(x) = 2·exp(-2·ln x) = 2/x²  →  W(5) = 2/25 = 0.08
    esperado = 2 / 25
    assert abs(res['W_xf_numerico'] - esperado) < 1e-4, \
        f"Esperado {esperado:.6f}, obtenido {res['W_xf_numerico']:.6f}"
    print("  PASS ✓")
    return True


def _test_laplace_con_ci():
    """Test 4: Laplace de y'' + 3y' + 2y = sin(x) con y(0)=0, y'(0)=1"""
    print("\n=== Test 4: Laplace con CI (y''+3y'+2y=sin(x)) ===")
    res = resolver_laplace(
        "y'' + 3*y' + 2*y",
        "sin(x)",
        {"y(0)": "0", "y'(0)": "1"},
    )
    assert 'error' not in res, f"ERROR: {res.get('error')}"
    print(f"  y(x) = {res['solucion']}")
    # No deben quedar constantes libres
    assert 'C1' not in res['solucion'] and 'C_1' not in res['solucion'], \
        "La solución no debe tener C1/C2 sueltos"
    print("  PASS ✓")
    return True


def _test_edo_con_ci():
    """Test 5: EDO con CI: y'' + 4y = 0, y(0)=1, y'(0)=0 → cos(2x)"""
    print("\n=== Test 5: EDO con CI (y''+4y=0, y(0)=1, y'(0)=0) ===")
    res = resolver_edo(
        "y'' + 4*y", "0",
        {"y(0)": "1", "y'(0)": "0"},
    )
    assert 'error' not in res, f"ERROR: {res.get('error')}"
    print(f"  y(x) = {res['solucion']}")
    assert res['tipo'] == 'con CI'
    assert 'C1' not in res['solucion'] and 'C_1' not in res['solucion'], \
        "No debe haber constantes libres"
    assert 'cos' in res['solucion'], "Solución de y''+4y=0 con y(0)=1 debe ser cos(2x)"
    print("  PASS ✓")
    return True


def ejecutar_tests():
    """Ejecuta los 5 tests y reporta resultado global."""
    print("=" * 55)
    print("  TESTS  edo.py  –  Calculadora Física Pico W")
    print("=" * 55)

    tests = [
        _test_edo_libre,
        _test_edo_orden4,
        _test_wronskiano,
        _test_laplace_con_ci,
        _test_edo_con_ci,
    ]

    ok = 0
    for t in tests:
        try:
            if t():
                ok += 1
        except AssertionError as e:
            print(f"  FAIL ✗   {e}")
        except Exception as e:
            print(f"  ERROR ✗  {type(e).__name__}: {e}")

    print(f"\n{'=' * 55}")
    print(f"  Resultado: {ok}/{len(tests)} tests pasaron")
    print("=" * 55)
    return ok == len(tests)


# ──────────────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    ejecutar_tests()
