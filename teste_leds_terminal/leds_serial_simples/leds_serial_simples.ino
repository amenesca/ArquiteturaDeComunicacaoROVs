/*
 * =============================================================================
 * TESTE DIRETO DE LEDS NA PROTOBOARD (SEM INTERFACE HTML / SEM FAILSAFE)
 * Pasta: teste_leds_terminal/leds_serial_simples/leds_serial_simples.ino
 * =============================================================================
 * Objetivo: descobrir imediatamente se o problema é nos LEDs/fios da protoboard.
 *
 * Envie pelo terminal (115200 bps):
 *   W -> Alterna/Acende LED D22 (GPIO 22)
 *   A -> Alterna/Acende LED D18 (GPIO 18)
 *   S -> Alterna/Acende LED D19 (GPIO 19)
 *   D -> Alterna/Acende LED D21 (GPIO 21)
 *   Q -> Alterna/Acende LED D5  (GPIO 5)
 *   E -> Alterna/Acende LED D4  (GPIO 4)  [substitui RX0]
 *   V -> Alterna/Acende LED Verde    D2  (GPIO 2)  [substitui TX0]
 *   R -> Alterna/Acende LED Vermelho D23 (GPIO 23)
 *   T -> Acende TODOS os 8 LEDs juntos
 *   0 -> Apaga TODOS os 8 LEDs
 *   B -> Pisca os 8 LEDs um por um (350 ms cada) avisando qual pino acendeu
 * =============================================================================
 */

#include <Arduino.h>

struct PinoLed {
  char tecla;
  int  gpio;
  const char* rotulo;
  bool estado;
};

PinoLed leds[] = {
  {'W', 22, "D22 (W)",        false},
  {'A', 18, "D18 (A)",        false},
  {'S', 19, "D19 (S)",        false},
  {'D', 21, "D21 (D)",        false},
  {'Q',  5, "D5  (Q)",        false},
  {'E',  4, "D4  (E)",        false},
  {'V',  2, "D2  (VERDE)",    false},
  {'R', 23, "D23 (VERMELHO)", false}
};
const int QTD_LEDS = sizeof(leds) / sizeof(leds[0]);

void aplicarTodos() {
  for (int i = 0; i < QTD_LEDS; i++) {
    digitalWrite(leds[i].gpio, leds[i].estado ? HIGH : LOW);
  }
}

void definirTodos(bool ligar) {
  for (int i = 0; i < QTD_LEDS; i++) {
    leds[i].estado = ligar;
  }
  aplicarTodos();
}

void rodarSequenciaLenta() {
  Serial.println(F("\n[SEQUENCIA] Testando um LED por vez..."));
  definirTodos(false);
  for (int i = 0; i < QTD_LEDS; i++) {
    digitalWrite(leds[i].gpio, HIGH);
    Serial.print(F("  -> Acendendo "));
    Serial.println(leds[i].rotulo);
    delay(350);
    digitalWrite(leds[i].gpio, LOW);
    delay(80);
  }
  Serial.println(F("[SEQUENCIA] Fim. Digite W, A, S, D, Q, E, V, R, T, 0 ou B.\n"));
}

void imprimirMenu() {
  Serial.println(F("\n=================================================="));
  Serial.println(F("  TESTE DIRETO DE LEDS NO ESP32 (115200 bps)"));
  Serial.println(F("=================================================="));
  Serial.println(F("  W -> D22 | A -> D18 | S -> D19 | D -> D21"));
  Serial.println(F("  Q -> D5  | E -> D4  | V -> D2 (Verde) | R -> D23 (Vermelho)"));
  Serial.println(F("  T -> Acender TODOS | 0 -> Apagar TODOS | B -> Pisca 1 por 1"));
  Serial.println(F("=================================================="));
}

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < QTD_LEDS; i++) {
    pinMode(leds[i].gpio, OUTPUT);
    digitalWrite(leds[i].gpio, LOW);
  }
  delay(400);
  imprimirMenu();
  rodarSequenciaLenta();
}

void loop() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r' || c == '\n' || c == ' ') continue;
    c = (char)toupper((unsigned char)c);

    if (c == 'T') {
      definirTodos(true);
      Serial.println(F("[OK] TODOS os 8 LEDs LIGADOS!"));
      continue;
    }
    if (c == '0' || c == 'X') {
      definirTodos(false);
      Serial.println(F("[OK] TODOS os 8 LEDs APAGADOS!"));
      continue;
    }
    if (c == 'B') {
      rodarSequenciaLenta();
      continue;
    }
    if (c == 'H' || c == '?') {
      imprimirMenu();
      continue;
    }

    bool achou = false;
    for (int i = 0; i < QTD_LEDS; i++) {
      if (leds[i].tecla == c) {
        leds[i].estado = !leds[i].estado;
        digitalWrite(leds[i].gpio, leds[i].estado ? HIGH : LOW);
        Serial.print(F("[LED] Tecla "));
        Serial.print(c);
        Serial.print(F(" -> Pino "));
        Serial.print(leds[i].rotulo);
        Serial.println(leds[i].estado ? F(" => LIGADO") : F(" => APAGADO"));
        achou = true;
        break;
      }
    }
    if (!achou) {
      Serial.print(F("[AVISO] Tecla desconhecida: "));
      Serial.println(c);
    }
  }
  delay(10);
}
