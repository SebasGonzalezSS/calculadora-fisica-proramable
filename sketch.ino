// ============================================================
//  Calculadora Científica ESP32 — sketch.ino
//  Hardware: ESP32 DevKit C V4
//    Pantalla : ILI9341 320×240 landscape
//               DC=2  CS=15  RST=4  SCK=18  MISO=19  MOSI=23
//    Teclado  : 7× 74HC165 daisy-chain (50 teclas)
//               CLK=26  /PL=27  Q7(MISO)=25
//  Diagnóstico 74HC165: reposo=0xFF, pulsada→bit=0
//  Flanco: uint8_t flanco = (~curr[s]) & prev[s]
// ============================================================

#include <SPI.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>

// ─── Pines pantalla ──────────────────────────────────────────
#define TFT_DC   2
#define TFT_CS   15
#define TFT_RST  4

// ─── Pines teclado ───────────────────────────────────────────
#define KBD_CLK  26
#define KBD_PL   27   // /PL activo LOW
#define KBD_Q7   25   // salida serie Q7

// ─── Teclado ─────────────────────────────────────────────────
#define NUM_SR      7
#define DEBOUNCE_MS 60

// ─── Colores RGB565 ──────────────────────────────────────────
#define C_BG        0x0000   // negro
#define C_HEADER    0x2124   // gris oscuro
#define C_EXPR_BG   0x0260   // verde oscuro
#define C_EXPR_FG   0x07FF   // cyan
#define C_RES_FG    0x07E0   // verde brillante
#define C_CURSOR    0xFFE0   // amarillo
#define C_ERR       0xF800   // rojo
#define C_SHIFT_C   0xFFE0   // amarillo
#define C_ALPHA_C   0x07E0   // verde
#define C_BETA_C    0xF81F   // magenta
#define C_WHITE     0xFFFF
#define C_GRAY      0x39E7   // gris medio
#define C_BLUE_SEL  0x000F   // azul selección menú

// ─── Layout pantalla (landscape 320×240) ─────────────────────
#define SCREEN_W  320
#define SCREEN_H  240
#define HDR_Y     0
#define HDR_H     26
#define EXPR_Y    26
#define EXPR_H    40
#define SEP_Y     66
#define RES_Y     67
#define RES_H     51
#define INFO_Y    119
#define INFO_H    (SCREEN_H - INFO_Y)

// ─── Expresión ───────────────────────────────────────────────
#define EXPR_MAX 79

// ─── Mapa de teclas ──────────────────────────────────────────
// Índice = bit en la cadena (SR0 bit0=0 ... SR6 bit7=55)
// SR0 (bits 0-7) : SRCH UP HOME SHIFT ALPHA LEFT ENTER RIGHT
// SR1 (bits 8-15): ON BETA PI DOWN DELTA THETA NEG AB
// SR2 (bits 16-23): ROOTB XB LOGAB LN SIGMA QUOT X Y
// SR3 (bits 24-31): HDARR XINV SIN COS TAN INTG 7 8
// SR4 (bits 32-39): 9 DEL AC 4 5 6 MUL DIV
// SR5 (bits 40-47): 1 2 3 ADD SUB 0 COMMA EXP
// SR6 (bits 48-55): ANS EQ null×6
enum KeyID : uint8_t {
  // SR0
  K_SRCH=0, K_UP,    K_HOME,  K_SHIFT, K_ALPHA, K_LEFT,  K_ENTER, K_RIGHT,
  // SR1
  K_ON,     K_BETA,  K_PI,    K_DOWN,  K_DELTA, K_THETA, K_NEG,   K_AB,
  // SR2
  K_ROOTB,  K_XB,    K_LOGAB, K_LN,    K_SIGMA, K_QUOT,  K_X,     K_Y,
  // SR3
  K_HDARR,  K_XINV,  K_SIN,   K_COS,   K_TAN,   K_INTG,  K_7,     K_8,
  // SR4
  K_9,      K_DEL,   K_AC,    K_4,     K_5,     K_6,     K_MUL,   K_DIV,
  // SR5
  K_1,      K_2,     K_3,     K_ADD,   K_SUB,   K_0,     K_COMMA, K_EXP,
  // SR6
  K_ANS,    K_EQ,    K_N50,   K_N51,   K_N52,   K_N53,   K_N54,   K_N55,
  K_NONE = 255
};

static const char* KEY_NAMES[56] = {
  "SRCH","UP","HOME","SHIFT","ALPHA","LEFT","ENTER","RIGHT",
  "ON","BETA","PI","DOWN","DELTA","THETA","NEG","AB",
  "ROOTB","XB","LOGAB","LN","SIGMA","QUOT","X","Y",
  "HDARR","XINV","SIN","COS","TAN","INTG","7","8",
  "9","DEL","AC","4","5","6","MUL","DIV",
  "1","2","3","ADD","SUB","0","COMMA","EXP",
  "ANS","EQ","null","null","null","null","null","null"
};

// ─── Objeto pantalla ─────────────────────────────────────────
Adafruit_ILI9341 tft(TFT_CS, TFT_DC, TFT_RST);

// ─── Estado teclado ──────────────────────────────────────────
uint8_t kbdPrev[NUM_SR] = {0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF};
uint8_t kbdCurr[NUM_SR];
unsigned long lastScanMs = 0;

// ─── Estado calculadora ──────────────────────────────────────
char    expr[EXPR_MAX + 1] = "";
uint8_t exprLen = 0;
char    resStr[48]  = "";
bool    hasResult   = false;
bool    resIsError  = false;
double  lastAns     = 0.0;
double  memStore    = 0.0;
bool    modShift    = false;
bool    modAlpha    = false;
bool    modBeta     = false;

// ─── Estado menú ─────────────────────────────────────────────
bool    inMenu  = false;
uint8_t menuSel = 0;
static const char* MENU_OPTS[5] = {
  "1. Calculadora",
  "2. Ec. Diferenciales",
  "3. Wronskiano",
  "4. Laplace",
  "5. Ayuda IA"
};

// ─── Prototipos ──────────────────────────────────────────────
void   readKeyboard(uint8_t out[NUM_SR]);
void   handleKey(KeyID k);
void   exprAppend(const char* s);
void   exprDelete();
void   exprClear();
void   evaluate();
void   clearModifiers();
void   drawHeader();
void   drawExpression();
void   drawResult();
void   drawMenu();
void   drawAll();
double evalExpr(const char* s, bool& err);

// ╔═══════════════════════════════════════════════════════════╗
//  SETUP
// ╚═══════════════════════════════════════════════════════════╝
void setup() {
  Serial.begin(115200);
  Serial.println("[CALC] Iniciando calculadora ESP32...");

  pinMode(KBD_CLK, OUTPUT);
  pinMode(KBD_PL,  OUTPUT);
  pinMode(KBD_Q7,  INPUT);
  digitalWrite(KBD_CLK, LOW);
  digitalWrite(KBD_PL,  HIGH);

  tft.begin();
  tft.setRotation(1);   // landscape 320×240
  tft.fillScreen(C_BG);
  drawAll();

  Serial.println("[CALC] Listo. Esperando teclas...");
}

// ╔═══════════════════════════════════════════════════════════╗
//  LOOP
// ╚═══════════════════════════════════════════════════════════╝
void loop() {
  unsigned long now = millis();
  if (now - lastScanMs < DEBOUNCE_MS) return;
  lastScanMs = now;

  readKeyboard(kbdCurr);

  for (uint8_t s = 0; s < NUM_SR; s++) {
    // Flanco 1→0: bit estaba en HIGH (suelto) y pasó a LOW (presionado)
    uint8_t flank = (~kbdCurr[s]) & kbdPrev[s];
    if (flank) {
      for (uint8_t b = 0; b < 8; b++) {
        if (flank & (1u << b)) {
          uint8_t idx = s * 8 + b;
          if (idx < 50) {
            Serial.printf("[KEY] %s  bit=%d  SR=%d  D=%d\n",
                          KEY_NAMES[idx], idx, s, b);
            handleKey((KeyID)idx);
          }
        }
      }
    }
    kbdPrev[s] = kbdCurr[s];
  }
}

// ╔═══════════════════════════════════════════════════════════╗
//  LECTURA 74HC165
// ╚═══════════════════════════════════════════════════════════╝
// Protocolo: /PL=LOW 5µs → HIGH 5µs (captura paralela)
// Luego 7×8 clocks; el primer byte que sale es del SR más
// lejano al ESP32. Si tu SR0 es el más lejano, out[0]=SR0.
// Si el mapa de teclas no coincide con el físico, ver nota (*).
void readKeyboard(uint8_t out[NUM_SR]) {
  // Pulso de latch
  digitalWrite(KBD_PL, LOW);
  delayMicroseconds(5);
  digitalWrite(KBD_PL, HIGH);
  delayMicroseconds(5);

  // Leer 7 bytes, MSB primero dentro de cada byte
  for (int s = 0; s < NUM_SR; s++) {
    uint8_t val = 0;
    for (int b = 7; b >= 0; b--) {
      if (digitalRead(KBD_Q7)) val |= (1u << b);
      digitalWrite(KBD_CLK, HIGH);
      delayMicroseconds(1);
      digitalWrite(KBD_CLK, LOW);
      delayMicroseconds(1);
    }
    out[s] = val;
  }
  // (*) NOTA: si SR0 es el más CERCANO al ESP32 (sale último),
  //     cambiar el bucle a: for(int s=NUM_SR-1; s>=0; s--) out[NUM_SR-1-s]=val;
}

// ╔═══════════════════════════════════════════════════════════╗
//  MANEJO DE TECLAS
// ╚═══════════════════════════════════════════════════════════╝
void clearModifiers() {
  if (modShift || modAlpha || modBeta) {
    modShift = modAlpha = modBeta = false;
    drawHeader();
  }
}

void handleKey(KeyID k) {
  // ── Menú activo ─────────────────────────────────────────────
  if (inMenu) {
    switch (k) {
      case K_UP:
        if (menuSel > 0) { menuSel--; drawMenu(); }
        return;
      case K_DOWN:
        if (menuSel < 4) { menuSel++; drawMenu(); }
        return;
      case K_ENTER:
      case K_EQ:
        if (menuSel == 0) {
          inMenu = false;
          drawAll();
        } else {
          // Opciones 1-4: requieren servidor Flask
          tft.fillRect(0, INFO_Y, SCREEN_W, INFO_H, C_BG);
          tft.setTextColor(C_ERR);
          tft.setTextSize(2);
          tft.setCursor(10, INFO_Y + 30);
          tft.print("Requiere servidor");
          tft.setCursor(10, INFO_Y + 55);
          tft.print("Flask (WiFi)");
          tft.setTextSize(1);
          tft.setTextColor(C_GRAY);
          tft.setCursor(10, INFO_Y + 85);
          tft.print("Presiona AC o LEFT para volver");
        }
        return;
      case K_LEFT:
      case K_AC:
        inMenu = false;
        drawAll();
        return;
      default:
        return;
    }
  }

  // ── Teclas de control siempre disponibles ───────────────────
  switch (k) {
    case K_HOME:
      inMenu = true;
      menuSel = 0;
      clearModifiers();
      drawMenu();
      return;

    case K_SHIFT:
      modShift = !modShift;
      if (modShift) { modAlpha = false; modBeta = false; }
      drawHeader();
      return;

    case K_ALPHA:
      modAlpha = !modAlpha;
      if (modAlpha) { modShift = false; modBeta = false; }
      drawHeader();
      return;

    case K_BETA:
      modBeta = !modBeta;
      if (modBeta) { modShift = false; modAlpha = false; }
      drawHeader();
      return;

    case K_DEL:
      clearModifiers();
      exprDelete();
      return;

    case K_AC:
      clearModifiers();
      exprClear();
      hasResult = false;
      resStr[0] = '\0';
      drawExpression();
      drawResult();
      return;

    case K_NEG:
      clearModifiers();
      // Cambiar signo: toggle del '-' inicial
      if (exprLen > 0 && expr[0] == '-') {
        memmove(expr, expr + 1, exprLen); // exprLen+1 innecesario, ya hay \0
        exprLen--;
        expr[exprLen] = '\0';
      } else if (exprLen < EXPR_MAX) {
        memmove(expr + 1, expr, exprLen + 1);
        expr[0] = '-';
        exprLen++;
      }
      drawExpression();
      return;

    case K_ENTER:
      clearModifiers();
      evaluate();
      return;

    case K_ANS:
      if (modShift) {
        // STO: guardar resultado en memoria
        memStore = lastAns;
        tft.fillRect(0, INFO_Y, SCREEN_W, 22, C_BG);
        tft.setTextColor(C_ALPHA_C);
        tft.setTextSize(1);
        tft.setCursor(4, INFO_Y + 7);
        tft.printf("MEM = %.10g", memStore);
        clearModifiers();
      } else {
        clearModifiers();
        char buf[24];
        snprintf(buf, sizeof(buf), "%.10g", lastAns);
        exprAppend(buf);
      }
      return;

    case K_EQ:
      if (modShift) {
        // RCL: recuperar memoria a la expresión
        char buf[24];
        snprintf(buf, sizeof(buf), "%.10g", memStore);
        exprClear();
        exprAppend(buf);
        clearModifiers();
      } else {
        clearModifiers();
        evaluate();
      }
      return;

    // Teclas de navegación sin función en modo calc
    case K_UP: case K_DOWN: case K_LEFT: case K_RIGHT:
    case K_SRCH: case K_ON:
      clearModifiers();
      return;

    default:
      break;
  }

  // ── Determinar texto a insertar según modificador activo ────
  const char* ins = nullptr;
  char single[2] = {0, 0};

  if (modShift) {
    switch (k) {
      case K_SIN:   ins = "asin(";  break;
      case K_COS:   ins = "acos(";  break;
      case K_TAN:   ins = "atan(";  break;
      case K_LN:    ins = "log10("; break;
      case K_ROOTB: ins = "cbrt(";  break;
      case K_XB:    ins = "^(";     break;
      case K_EXP:   ins = "e^(";    break;
      default:      ins = nullptr;  break;
    }
    if (ins) { exprAppend(ins); clearModifiers(); return; }
    clearModifiers();  // modificador consumido sin coincidencia
  }

  if (modAlpha) {
    switch (k) {
      case K_X:    ins = "x"; break;
      case K_Y:    ins = "y"; break;
      case K_QUOT: ins = "t"; break;
      case K_SIGMA:ins = "s"; break;
      default:     ins = nullptr; break;
    }
    if (ins) { exprAppend(ins); clearModifiers(); return; }
    clearModifiers();
  }

  if (modBeta) {
    switch (k) {
      case K_PI:    ins = "pi";    break;
      case K_DELTA: ins = "delta"; break;
      case K_THETA: ins = "theta"; break;
      case K_SIGMA: ins = "sigma"; break;
      case K_HDARR: ins = "omega"; break;
      case K_Y:     ins = "gamma"; break;
      case K_LN:    ins = "eta";   break;
      case K_LOGAB: ins = "phi";   break;
      default:      ins = nullptr; break;
    }
    if (ins) { exprAppend(ins); clearModifiers(); return; }
    clearModifiers();
  }

  // ── Sin modificador: inserción normal ───────────────────────
  switch (k) {
    case K_0: single[0]='0'; ins=single; break;
    case K_1: single[0]='1'; ins=single; break;
    case K_2: single[0]='2'; ins=single; break;
    case K_3: single[0]='3'; ins=single; break;
    case K_4: single[0]='4'; ins=single; break;
    case K_5: single[0]='5'; ins=single; break;
    case K_6: single[0]='6'; ins=single; break;
    case K_7: single[0]='7'; ins=single; break;
    case K_8: single[0]='8'; ins=single; break;
    case K_9: single[0]='9'; ins=single; break;
    case K_ADD:   ins = "+";     break;
    case K_SUB:   ins = "-";     break;
    case K_MUL:   ins = "*";     break;
    case K_DIV:   ins = "/";     break;
    case K_COMMA: ins = ",";     break;
    case K_XB:    ins = "^";     break;
    case K_AB:    ins = "(";     break;
    case K_HDARR: ins = ")";     break;
    case K_SIN:   ins = "sin(";  break;
    case K_COS:   ins = "cos(";  break;
    case K_TAN:   ins = "tan(";  break;
    case K_LN:    ins = "ln(";   break;
    case K_LOGAB: ins = "log(";  break;
    case K_ROOTB: ins = "sqrt("; break;
    case K_XINV:  ins = "^(-1)"; break;
    case K_INTG:  ins = "intg("; break;
    case K_PI:    ins = "pi";    break;
    case K_EXP:   ins = "*10^";  break;
    case K_X:     ins = "x";     break;
    case K_Y:     ins = "y";     break;
    case K_QUOT:  ins = "'";     break;
    case K_SIGMA: ins = "Sigma"; break;
    case K_DELTA: ins = "delta"; break;
    case K_THETA: ins = "theta"; break;
    default:      ins = nullptr; break;
  }

  if (ins) {
    // Si había resultado previo, borrarlo al empezar a escribir
    if (hasResult) {
      hasResult = false;
      resStr[0] = '\0';
      drawResult();
    }
    exprAppend(ins);
  }
}

// ─── Manipulación de expresión ────────────────────────────────
void exprAppend(const char* s) {
  size_t len = strlen(s);
  if (exprLen + (uint8_t)len > EXPR_MAX) return;
  memcpy(expr + exprLen, s, len + 1);
  exprLen += (uint8_t)len;
  drawExpression();
}

void exprDelete() {
  if (exprLen == 0) return;
  expr[--exprLen] = '\0';
  drawExpression();
}

void exprClear() {
  expr[0] = '\0';
  exprLen = 0;
  drawExpression();
}

// ╔═══════════════════════════════════════════════════════════╗
//  EVALUADOR — Parser recursivo descendente
//  Gramática:
//    E      = Term (('+' | '-') Term)*
//    Term   = Factor (('*' | '/') Factor)*
//    Factor = ('-'|'+')? Atom ('^' Factor)?   ← derecha-asociativo
//    Atom   = number | '(' E ')' | ident ('(' E ')')?
//  Trig en GRADOS; pi=3.14159...; e=2.71828...
// ╚═══════════════════════════════════════════════════════════╝
static const char* pp;   // puntero de parseo
static bool        perr; // bandera de error

static void pSkip() {
  while (*pp == ' ' || *pp == '\t') pp++;
}

// Forward
static double pE();

static double pAtom() {
  pSkip();

  // Paréntesis
  if (*pp == '(') {
    pp++;
    double v = pE();
    pSkip();
    if (*pp == ')') pp++;
    return v;
  }

  // Número
  if (isdigit((unsigned char)*pp) || *pp == '.') {
    char* end;
    double v = strtod(pp, &end);
    if (end == pp) { perr = true; return 0; }
    pp = end;
    return v;
  }

  // Identificador (función o constante)
  if (isalpha((unsigned char)*pp)) {
    char name[16] = {};
    int i = 0;
    while (i < 15 && (isalnum((unsigned char)*pp) || *pp == '_'))
      name[i++] = *pp++;
    pSkip();

    // Constantes
    if (!strcmp(name,"pi") || !strcmp(name,"PI")) return M_PI;
    if (!strcmp(name,"e"))  return M_E;
    // Variables sin valor asignado → 0
    if (!strcmp(name,"x") || !strcmp(name,"y") || !strcmp(name,"t") ||
        !strcmp(name,"s")) return 0;
    // Letras griegas → 0
    if (!strcmp(name,"delta") || !strcmp(name,"theta") ||
        !strcmp(name,"sigma") || !strcmp(name,"omega") ||
        !strcmp(name,"gamma") || !strcmp(name,"eta")   ||
        !strcmp(name,"phi"))   return 0;

    // Función: leer argumento
    double arg = 0;
    if (*pp == '(') {
      pp++;
      arg = pE();
      pSkip();
      if (*pp == ')') pp++;
    } else {
      // Función sin paréntesis: tomar el siguiente átomo
      arg = pAtom();
    }

    const double D2R = M_PI / 180.0;
    const double R2D = 180.0 / M_PI;

    if (!strcmp(name,"sin"))              return sin(arg * D2R);
    if (!strcmp(name,"cos"))              return cos(arg * D2R);
    if (!strcmp(name,"tan"))              return tan(arg * D2R);
    if (!strcmp(name,"asin"))             return asin(arg) * R2D;
    if (!strcmp(name,"acos"))             return acos(arg) * R2D;
    if (!strcmp(name,"atan"))             return atan(arg) * R2D;
    if (!strcmp(name,"ln"))               return log(arg);
    if (!strcmp(name,"log") ||
        !strcmp(name,"log10"))            return log10(arg);
    if (!strcmp(name,"sqrt"))             return sqrt(arg);
    if (!strcmp(name,"cbrt"))             return cbrt(arg);
    if (!strcmp(name,"abs"))              return fabs(arg);
    if (!strcmp(name,"intg") ||
        !strcmp(name,"Sigma"))            return arg; // no evaluado

    perr = true;
    return 0;
  }

  perr = true;
  return 0;
}

static double pFactor() {
  pSkip();
  // Unario
  if (*pp == '-') { pp++; double v = pFactor(); return -v; }
  if (*pp == '+') { pp++; return pFactor(); }

  double base = pAtom();
  pSkip();
  if (*pp == '^') {
    pp++;
    double exp = pFactor(); // derecha-asociativo: llama pFactor recursivo
    return pow(base, exp);
  }
  return base;
}

static double pTerm() {
  double v = pFactor();
  while (true) {
    pSkip();
    if (*pp == '*') {
      pp++; v *= pFactor();
    } else if (*pp == '/') {
      pp++;
      double d = pFactor();
      if (d == 0.0) { perr = true; return 0; }
      v /= d;
    } else break;
  }
  return v;
}

static double pE() {
  double v = pTerm();
  while (true) {
    pSkip();
    if      (*pp == '+') { pp++; v += pTerm(); }
    else if (*pp == '-') { pp++; v -= pTerm(); }
    else break;
  }
  return v;
}

// Entrada pública del evaluador
double evalExpr(const char* s, bool& err) {
  pp   = s;
  perr = false;
  double result = pE();
  pSkip();
  if (*pp != '\0') perr = true; // caracteres sin consumir
  err = perr;
  return result;
}

void evaluate() {
  if (exprLen == 0) return;

  // Auto-cerrar paréntesis descubiertos
  char tmp[EXPR_MAX + 16];
  strncpy(tmp, expr, sizeof(tmp) - 1);
  tmp[sizeof(tmp)-1] = '\0';
  int open = 0;
  for (int i = 0; tmp[i]; i++) {
    if (tmp[i] == '(') open++;
    else if (tmp[i] == ')') open--;
  }
  size_t tlen = strlen(tmp);
  while (open > 0 && tlen < sizeof(tmp) - 2) {
    tmp[tlen++] = ')';
    tmp[tlen]   = '\0';
    open--;
  }

  bool err = false;
  double result = evalExpr(tmp, err);

  if (err || isnan(result) || isinf(result)) {
    resIsError = true;
    strcpy(resStr, "ERROR");
  } else {
    resIsError = false;
    lastAns    = result;
    // Entero exacto sin decimales
    if (result == (double)(long long)result &&
        fabs(result) < 1e12) {
      snprintf(resStr, sizeof(resStr), "%lld", (long long)result);
    } else {
      snprintf(resStr, sizeof(resStr), "%.10g", result);
    }
  }
  hasResult = true;

  Serial.printf("[EVAL] '%s' -> %s\n", expr, resStr);
  drawResult();
}

// ╔═══════════════════════════════════════════════════════════╗
//  DISPLAY
// ╚═══════════════════════════════════════════════════════════╝
void drawHeader() {
  tft.fillRect(0, HDR_Y, SCREEN_W, HDR_H, C_HEADER);
  tft.setTextSize(1);
  tft.setTextColor(C_WHITE);
  tft.setCursor(4, 9);
  tft.print("ESP32 CALC");

  // Indicador de memoria
  if (memStore != 0.0) {
    tft.setTextColor(C_GRAY);
    tft.setCursor(100, 9);
    tft.print("M");
  }

  // Indicadores de modificadores
  int x = 150;
  if (modShift) {
    tft.setTextColor(C_SHIFT_C);
    tft.setCursor(x, 9);
    tft.print("[SHIFT]");
    x += 48;
  }
  if (modAlpha) {
    tft.setTextColor(C_ALPHA_C);
    tft.setCursor(x, 9);
    tft.print("[ALPHA]");
    x += 48;
  }
  if (modBeta) {
    tft.setTextColor(C_BETA_C);
    tft.setCursor(x, 9);
    tft.print("[BETA]");
  }
}

void drawExpression() {
  tft.fillRect(0, EXPR_Y, SCREEN_W, EXPR_H, C_EXPR_BG);
  tft.setTextColor(C_EXPR_FG);
  tft.setTextSize(2);

  // Texto tamaño 2: cada carácter ~12×16 px
  const int CHAR_W    = 12;
  const int MAX_VIS   = (SCREEN_W - 6) / CHAR_W;  // ≈ 26 chars
  const char* display = expr;
  if ((int)exprLen > MAX_VIS)
    display = expr + exprLen - MAX_VIS; // mostrar final si el texto es largo

  tft.setCursor(3, EXPR_Y + 10);
  tft.print(display);

  // Cursor: barra amarilla de 2px al final del texto
  int visLen = strlen(display);
  int cx = 3 + visLen * CHAR_W;
  if (cx < SCREEN_W - 3)
    tft.fillRect(cx, EXPR_Y + 8, 2, 20, C_CURSOR);
}

void drawResult() {
  tft.fillRect(0, RES_Y, SCREEN_W, RES_H, C_BG);
  if (!hasResult) return;

  if (resIsError) {
    tft.setTextColor(C_ERR);
    tft.setTextSize(3);
    int w = 5 * 3 * 6; // "ERROR" 5 chars × tamaño 3 × 6px base = 90
    tft.setCursor((SCREEN_W - w) / 2, RES_Y + 12);
    tft.print("ERROR");
    return;
  }

  int len = strlen(resStr);
  // Elegir tamaño según longitud
  int ts, cw;
  if      (len <= 10) { ts = 3; cw = 18; }
  else if (len <= 18) { ts = 2; cw = 12; }
  else                { ts = 1; cw = 6;  }

  tft.setTextColor(C_RES_FG);
  tft.setTextSize(ts);
  int textPx = len * cw;
  int x = SCREEN_W - textPx - 6;
  if (x < 4) x = 4;
  int y = RES_Y + (RES_H - ts * 8) / 2;
  tft.setCursor(x, y);
  tft.print(resStr);
}

void drawMenu() {
  tft.fillScreen(C_BG);

  // Título
  tft.setTextColor(C_WHITE);
  tft.setTextSize(2);
  tft.setCursor((SCREEN_W - 4 * 12) / 2, 8);
  tft.print("MENU");

  // Línea separadora
  tft.fillRect(0, 30, SCREEN_W, 1, C_GRAY);

  // Opciones
  for (uint8_t i = 0; i < 5; i++) {
    int y = 36 + i * 37;
    if (i == menuSel) {
      tft.fillRect(0, y - 2, SCREEN_W, 33, C_BLUE_SEL);
      tft.setTextColor(C_CURSOR);
    } else {
      tft.setTextColor(C_WHITE);
    }
    tft.setTextSize(1);
    tft.setCursor(20, y + 10);
    tft.print(MENU_OPTS[i]);
  }

  // Ayuda al pie
  tft.setTextColor(C_GRAY);
  tft.setTextSize(1);
  tft.setCursor(4, SCREEN_H - 12);
  tft.print("UP/DOWN nav   ENTER ok   AC volver");
}

void drawAll() {
  if (inMenu) { drawMenu(); return; }

  tft.fillScreen(C_BG);
  drawHeader();

  // Línea separadora fina debajo de la expresión
  tft.fillRect(0, SEP_Y, SCREEN_W, 1, C_GRAY);

  drawExpression();
  drawResult();

  // Zona de ayuda rápida (debajo del resultado)
  tft.setTextColor(C_GRAY);
  tft.setTextSize(1);
  tft.setCursor(4, INFO_Y + 4);
  tft.print("sin( cos( tan( ln( log( sqrt( ^  pi");
  tft.setCursor(4, INFO_Y + 16);
  tft.print("asin/cos/tan=SHIFT+trig   HOME=menu");
  tft.setCursor(4, INFO_Y + 28);
  tft.print("DEL=borrar  AC=limpiar  ANS=ultimo res");
  tft.setCursor(4, INFO_Y + 40);
  tft.print("SHIFT+ANS=STO  SHIFT+EQ=RCL  NEG=+/-");
}
