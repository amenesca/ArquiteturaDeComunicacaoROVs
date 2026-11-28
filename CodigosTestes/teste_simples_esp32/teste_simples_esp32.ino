/*
 * ============================================================================
 * TESTE SIMPLES PARA ESP32 — HACKIES 2026 (CodigosTestes)
 * Arquivo: CodigosTestes/teste_simples_esp32/teste_simples_esp32.ino
 * ============================================================================
 * Objetivo:
 *   1) Verificar se o upload pela USB funcionou corretamente;
 *   2) Piscar o LED interno da placa (GPIO 2) sem travar o processador;
 *   3) Enviar informações da placa no Monitor Serial (115200 bps);
 *   4) Permitir testar comunicação PC <-> ESP32 digitando comandos no Serial:
 *        - '1' ou 'ON'   -> Acende o LED fixo
 *        - '0' ou 'OFF'  -> Apaga o LED fixo
 *        - 'AUTO'        -> Volta a piscar o LED automaticamente
 *        - 'PING'        -> Responde imediatamente com PONG + status
 * ============================================================================
 */

#include <Arduino.h>

// Na maioria das placas ESP32 DevKit (30 ou 38 pinos), o LED azul interno fica no GPIO 2.
// Se a sua placa não tiver LED no pino 2, você pode ligar um LED + resistor (220-330 ohm) no GPIO 2.
const int PINO_LED = 2;
const int PINO_BOTAO_BOOT = 0;  // Botão físico "BOOT" presente na placa ESP32

enum ModoLed {
  LED_AUTO_PISCAR,
  LED_MANUAL_LIGADO,
  LED_MANUAL_DESLIGADO
};

ModoLed modoAtual = LED_AUTO_PISCAR;
bool estadoLed = false;
unsigned long ultimoPiscaMs = 0;
unsigned long ultimoLogMs = 0;
unsigned long contadorCiclos = 0;

void imprimirAjuda() {
  Serial.println();
  Serial.println(F("=================================================="));
  Serial.println(F("  ESP32 PRONTO! TESTE DE COMUNICACAO & HARDWARE   "));
  Serial.println(F("=================================================="));
  Serial.print(F("Modelo do Chip : "));
  Serial.println(ESP.getChipModel());
  Serial.print(F("Revisao/Nucleos: Rev "));
  Serial.print(ESP.getChipRevision());
  Serial.print(F(" | "));
  Serial.print(ESP.getChipCores());
  Serial.println(F(" nucleos"));
  Serial.print(F("Clock CPU      : "));
  Serial.print(ESP.getCpuFreqMHz());
  Serial.println(F(" MHz"));
  Serial.print(F("RAM Livre      : "));
  Serial.print(ESP.getFreeHeap());
  Serial.println(F(" bytes"));
  Serial.println(F("Comandos aceitos (115200 bps):"));
  Serial.println(F("  1 / ON   -> Acende o LED interno (GPIO 2)"));
  Serial.println(F("  0 / OFF  -> Apaga o LED interno (GPIO 2)"));
  Serial.println(F("  AUTO     -> Volta para o pisca automatico"));
  Serial.println(F("  PING     -> Teste rapido de resposta"));
  Serial.println(F("=================================================="));
}

void processarSerial() {
  if (!Serial.available()) {
    return;
  }

  String cmd = Serial.readStringUntil('\n');
  cmd.trim();
  cmd.toUpperCase();

  if (cmd.length() == 0) {
    return;
  }

  if (cmd == "1" || cmd == "ON") {
    modoAtual = LED_MANUAL_LIGADO;
    estadoLed = true;
    digitalWrite(PINO_LED, HIGH);
    Serial.println(F("[CMD OK] LED LIGADO manualmente."));
  } else if (cmd == "0" || cmd == "OFF") {
    modoAtual = LED_MANUAL_DESLIGADO;
    estadoLed = false;
    digitalWrite(PINO_LED, LOW);
    Serial.println(F("[CMD OK] LED DESLIGADO manualmente."));
  } else if (cmd == "AUTO" || cmd == "P") {
    modoAtual = LED_AUTO_PISCAR;
    Serial.println(F("[CMD OK] LED em modo PISCA AUTOMATICO."));
  } else if (cmd == "PING" || cmd == "STATUS") {
    Serial.print(F("[PONG] ESP32 ativo ha "));
    Serial.print(millis() / 1000.0, 1);
    Serial.print(F(" s | RAM livre: "));
    Serial.print(ESP.getFreeHeap());
    Serial.println(F(" bytes"));
  } else if (cmd == "HELP" || cmd == "?") {
    imprimirAjuda();
  } else {
    Serial.print(F("[ECO] Recebido: '"));
    Serial.print(cmd);
    Serial.println(F("' (digite PING, 1, 0 ou AUTO)"));
  }
}

void setup() {
  pinMode(PINO_LED, OUTPUT);
  pinMode(PINO_BOTAO_BOOT, INPUT_PULLUP);
  digitalWrite(PINO_LED, LOW);

  Serial.begin(115200);
  delay(800);  // Tempo para o Monitor Serial conectar após o reset

  imprimirAjuda();
}

void loop() {
  unsigned long agora = millis();

  // 1. Lê comandos enviados pelo computador via USB
  processarSerial();

  // 2. Se o botão físico BOOT da placa for pressionado, acende o LED na hora
  bool botaoPressionado = (digitalRead(PINO_BOTAO_BOOT) == LOW);
  if (botaoPressionado) {
    digitalWrite(PINO_LED, HIGH);
  } else if (modoAtual == LED_AUTO_PISCAR) {
    // Pisca a cada 500 ms sem bloquear a execução
    if (agora - ultimoPiscaMs >= 500) {
      ultimoPiscaMs = agora;
      estadoLed = !estadoLed;
      digitalWrite(PINO_LED, estadoLed ? HIGH : LOW);
    }
  }

  // 3. Envia batimento cardíaco (telemetria simples) a cada 2 segundos
  if (agora - ultimoLogMs >= 2000) {
    ultimoLogMs = agora;
    contadorCiclos++;
    Serial.print(F("[HEARTBEAT #"));
    Serial.print(contadorCiclos);
    Serial.print(F("] tempo="));
    Serial.print(agora / 1000);
    Serial.print(F("s | led="));
    Serial.print((botaoPressionado || estadoLed) ? F("ON") : F("OFF"));
    Serial.print(F(" | botao_BOOT="));
    Serial.println(botaoPressionado ? F("PRESSIONADO") : F("solto"));
  }

  delay(10);
}
