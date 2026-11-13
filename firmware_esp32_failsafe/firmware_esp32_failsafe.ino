/*
 * =============================================================================
 * HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA
 * Firmware Embarcado de Contingência (Edge / ROV Fail-Safe Controller) p/ ESP32
 * Plataforma: Arduino IDE (ESP32 Dev Module)
 * =============================================================================
 *
 * OBJETIVO:
 *   Implementar no microcontrolador ESP32 a Máquina de Estados Finitos (FSM)
 *   de Fail-Safe e Malha Fechada Local (Rota 8) para proteger o ROV quando
 *   houver degradação severa (RTT > 250 ms) ou queda total das rotas remotas
 *   (Rotas 1 a 7 entre o OCC Macaé e a Unidade de Superfície).
 *
 * ARQUITETURA SUPORTADA:
 *   1. Recepção de Comandos e Pulso de Heartbeat (10 Hz):
 *      - Via UDP (Wi-Fi / Ethernet W5500 no Topside/ROV) na porta 14550; OU
 *      - Via Barramento Serial RS-485 / UART (Cabo Umbilical) / USB Serial.
 *   2. Máquina de Estados Finitos (FSM) c/ Watchdog Determinístico:
 *      - ESTÁGIO 0 (Operação Remota Normal): Heartbeat < 500 ms e RTT <= 250 ms
 *        -> Aplica comandos do piloto remoto (OCC Macaé).
 *      - ESTÁGIO 1 (Hovering em Malha Fechada Local): Timeout >= 500 ms ou
 *        RTT > 250 ms -> Zera comandos manuais e trava profundidade (Auto-Depth)
 *        e proa (Auto-Heading) via controladores PID locais.
 *      - ESTÁGIO 2 (Recuo Autônomo de Segurança): Timeout >= 1800 ms (gatilho
 *        de 1,5 s a 2,0 s da Matriz de Hipóteses) -> Aciona vetor reverso
 *        temporizado para afastar o ROV de 2 a 3 metros do riser/casco, mantendo
 *        profundidade e proa estabilizadas.
 *      - ESTÁGIO 3 (Handover Local / Segurança Passiva): Timeout >= 15000 ms
 *        -> Transfere autoridade para o Console Local de Superfície (Rota 8 /
 *        Tether Tender) ou mantém propulsores em neutro seguro (subida passiva
 *        por flutuabilidade positiva) com sinalização luminosa de emergência.
 *
 * COMO TESTAR NO ARDUINO IDE (MESMO SEM SENSORES FÍSICOS CONECTADOS):
 *   1. Abra este arquivo no Arduino IDE, selecione "ESP32 Dev Module" e faça upload.
 *   2. Abra o Monitor Serial em 115200 baud (com "Newline" ativado).
 *   3. Comandos disponíveis no Monitor Serial para bancada/vídeo pitch:
 *      - HB                  : Envia pulso de Heartbeat manual (mantém Estágio 0)
 *      - AUTO_HB_ON          : Simula recepção contínua de Heartbeat do OCC Macaé
 *      - DROP                : Simula QUEDA TOTAL DE TODAS AS ROTAS (corta Heartbeat)
 *      - RTT:310             : Simula pico de latência acima do limite (> 250 ms)
 *      - CMD:40,0,-10,0      : Envia comando de pilotagem (Surge, Sway, Heave, Yaw)
 *      - LOCAL:25,0,0,0      : Comando direto do Console de Convés (Rota 8 no Estágio 3)
 * =============================================================================
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>

// =============================================================================
// 1. MAPEAMENTO DE PINOS DO ESP32 (PWM ESCs, RS-485 UMBILICAL E LEDS DE STATUS)
// =============================================================================
#define PIN_ESC_SURGE_L     18   // Propulsor Horizontal Esquerdo (Avanço/Recuo)
#define PIN_ESC_SURGE_R     19   // Propulsor Horizontal Direito  (Avanço/Recuo)
#define PIN_ESC_HEAVE_V1    25   // Propulsor Vertical 1 (Profundidade / Heave)
#define PIN_ESC_HEAVE_V2    26   // Propulsor Vertical 2 (Profundidade / Heave)
#define PIN_LED_STATUS      2    // LED onboard do ESP32 (Indicador do Fail-Safe)
#define PIN_STROBE_EMERG    4    // Flash LED externo do ROV (Alerta visual subaquático)
#define PIN_RS485_DE_RE     27   // Controle de direção do transceptor RS-485 (MAX485)

// Parâmetros de PWM para ESCs Brushless Subaquáticos (ex.: BlueRobotics Basic ESC)
// 1500 us = Neutro (Parado) | 1100 us = Máximo Reverso | 1900 us = Máximo Avante
#define ESC_PWM_NEUTRO_US   1500
#define ESC_PWM_MIN_US      1100
#define ESC_PWM_MAX_US      1900

// =============================================================================
// 2. LIMIARES TEMPORAIS DAS HIPÓTESES DE PROJETO (DESAFIO 1 — BRS)
// =============================================================================
#define SLA_RTT_MAX_MS              250UL    // H1: Latência máxima tolerável <= 250 ms
#define TIMEOUT_STAGE1_HOVER_MS     500UL    // > 0,5 s sem heartbeat -> Hovering Local
#define TIMEOUT_STAGE2_BACKOFF_MS   1800UL   // > 1,8 s (1,5 a 2,0 s) -> Recuo Autônomo
#define DURACAO_RECUO_SEGURANCA_MS  4500UL   // Tempo de propulsão reversa p/ recuar 2-3 m
#define TIMEOUT_STAGE3_HANDOVER_MS  15000UL  // > 15,0 s -> Handover Console Local (Rota 8)
#define TEMPO_HISTERESE_RECUP_MS    3000UL   // 3,0 s de link saudável p/ devolver ao OCC

// =============================================================================
// 3. DEFINIÇÃO DA MÁQUINA DE ESTADOS FINITOS (FSM) DO FAIL-SAFE
// =============================================================================
enum FailSafeState {
  STAGE_0_NORMAL_OCC = 0,     // Controle remoto normal pelo OCC Macaé (Rotas 1 a 7)
  STAGE_1_HOVER_HOLD = 1,     // Auto-Depth + Auto-Heading (Congela comandos manuais)
  STAGE_2_SAFETY_BACKOFF = 2, // Recuo autônomo de 2 a 3 m da estrutura submarina
  STAGE_3_LOCAL_HANDOVER = 3  // Autoridade transferida p/ Console de Superfície (Rota 8)
};

// =============================================================================
// 4. ESTRUTURAS DE COMANDO, SENSORES E CONTROLADOR PID LOCAL
// =============================================================================
struct PilotCommand {
  float surge; // -100% a +100% (Frente / Ré)
  float sway;  // -100% a +100% (Lateral)
  float heave; // -100% a +100% (Subir / Descer)
  float yaw;   // -100% a +100% (Giro de Proa)
};

struct SubseaSensors {
  float depth_m;       // Profundidade atual lida pelo sensor de pressão (m)
  float heading_deg;   // Proa magnética/giroscópica atual lida pela IMU (0-360 graus)
  float voltage_v;     // Tensão do barramento umbilical/eletrônica (V)
};

struct PIDController {
  float kp;
  float ki;
  float kd;
  float integral;
  float prevError;
  float outMin;
  float outMax;

  float calcular(float setpoint, float medicao, float dt_s) {
    if (dt_s <= 0.0001f) return 0.0f;
    float erro = setpoint - medicao;
    integral += erro * dt_s;
    integral = constrain(integral, outMin, outMax);
    float derivativo = (erro - prevError) / dt_s;
    prevError = erro;
    return constrain(kp * erro + ki * integral + kd * derivativo, outMin, outMax);
  }

  void resetar() {
    integral = 0.0f;
    prevError = 0.0f;
  }
};

// =============================================================================
// 5. VARIÁVEIS GLOBAIS DE OPERAÇÃO
// =============================================================================
FailSafeState estadoAtual = STAGE_0_NORMAL_OCC;
PilotCommand cmdRemotoOCC = {0.0f, 0.0f, 0.0f, 0.0f};
PilotCommand cmdConsoleLocal = {0.0f, 0.0f, 0.0f, 0.0f};
SubseaSensors sensores = {18.50f, 142.0f, 15.1f}; // ROV a 18,5m de profundidade e proa 142°

// Setpoints travados quando o ROV entra em Malha Fechada (Auto-Depth / Auto-Heading)
float setpointProfundidade_m = 18.50f;
float setpointProa_deg = 142.0f;

// Controladores PID para estabilidade hidrodinâmica em malha fechada local (< 5 ms)
PIDController pidDepth   = {35.0f, 4.0f, 12.0f, 0.0f, 0.0f, -60.0f, 60.0f};
PIDController pidHeading = {1.8f,  0.1f,  0.6f, 0.0f, 0.0f, -45.0f, 45.0f};

// Temporizadores de Watchdog e Histerese
unsigned long ultimoHeartbeatMs = 0;
unsigned long inicioLinkSaudavelMs = 0;
unsigned long inicioRecuoStage2Ms = 0;
unsigned long rttAtualMedidoMs = 52; // Começa em 52 ms (Rota 1 nominal: Fibra + 4G)
bool recuoConcluido = false;
bool simuladorHeartbeatAutomatico = true; // Facilita teste imediato na bancada USB

// Rede UDP (Opcional para teste via Wi-Fi / W5500)
WiFiUDP udp;
const uint16_t PORTA_UDP_CONTROLE = 14550;

// =============================================================================
// 6. FUNÇÕES AUXILIARES DE HARDWARE (CONVERSÃO PWM E LEITURA DE SENSORES)
// =============================================================================

uint16_t percentualParaPulsoUs(float percentual) {
  percentual = constrain(percentual, -100.0f, 100.0f);
  return (uint16_t)(ESC_PWM_NEUTRO_US + (percentual * 4.0f)); // +/-100% -> 1100 a 1900 us
}

void aplicarPropulsores(float surgePct, float yawPct, float heavePct) {
  // Mixagem diferencial horizontal (Surge + Yaw) e vertical (Heave)
  float escEsqPct = constrain(surgePct + yawPct, -100.0f, 100.0f);
  float escDirPct = constrain(surgePct - yawPct, -100.0f, 100.0f);
  float escVertPct = constrain(heavePct, -100.0f, 100.0f);

  uint16_t usEsq  = percentualParaPulsoUs(escEsqPct);
  uint16_t usDir  = percentualParaPulsoUs(escDirPct);
  uint16_t usVert = percentualParaPulsoUs(escVertPct);

  // Nota: Em implementação física com ESP32 Arduino Core 3.x, utiliza-se ledcWrite
  // para gerar o pulso de 50 Hz (20.000 us de período) nos pinos dos ESCs:
  uint32_t dutyEsq  = (uint32_t)((usEsq  / 20000.0f) * 65535.0f);
  uint32_t dutyDir  = (uint32_t)((usDir  / 20000.0f) * 65535.0f);
  uint32_t dutyVert = (uint32_t)((usVert / 20000.0f) * 65535.0f);

  ledcWrite(PIN_ESC_SURGE_L, dutyEsq);
  ledcWrite(PIN_ESC_SURGE_R, dutyDir);
  ledcWrite(PIN_ESC_HEAVE_V1, dutyVert);
  ledcWrite(PIN_ESC_HEAVE_V2, dutyVert);
}

void atualizarSensoresSubmarinos(float dt_s, float heaveAplicadoPct, float yawAplicadoPct) {
  // Em campo: substituir por leitura I2C do Bar30 (MS5837) e BNO055/MPU6050.
  // Na bancada: modelo físico de empuxo + correnteza marinha leve + flutuabilidade positiva:
  float flutuabilidadePositiva = -0.04f; // ROV tende a subir lentamente se propulsores = 0
  float disturbioCorrenteza = 0.02f * sin(millis() / 1200.0f);
  sensores.depth_m += (heaveAplicadoPct * 0.008f + flutuabilidadePositiva + disturbioCorrenteza) * dt_s;
  if (sensores.depth_m < 0.0f) sensores.depth_m = 0.0f;

  sensores.heading_deg += (yawAplicadoPct * 0.25f + 0.4f * cos(millis() / 1500.0f)) * dt_s;
  if (sensores.heading_deg >= 360.0f) sensores.heading_deg -= 360.0f;
  if (sensores.heading_deg < 0.0f) sensores.heading_deg += 360.0f;
}

// =============================================================================
// 7. PROCESSAMENTO DE PACOTES (SERIAL / RS-485 / UDP)
// =============================================================================

void registrarHeartbeatRecebido(unsigned long rttMs) {
  unsigned long agora = millis();
  ultimoHeartbeatMs = agora;
  rttAtualMedidoMs = rttMs;
  if (inicioLinkSaudavelMs == 0) {
    inicioLinkSaudavelMs = agora;
  }
}

void processarLinhaComando(String linha) {
  linha.trim();
  if (linha.length() == 0) return;

  if (linha.equalsIgnoreCase("HB")) {
    registrarHeartbeatRecebido(52);
  } else if (linha.equalsIgnoreCase("AUTO_HB_ON")) {
    simuladorHeartbeatAutomatico = true;
    registrarHeartbeatRecebido(52);
    Serial.println("[EVENTO] Gerador automatico de Heartbeat OCC Macae ATIVADO (Rota 1: 52 ms).");
  } else if (linha.equalsIgnoreCase("DROP")) {
    simuladorHeartbeatAutomatico = false;
    inicioLinkSaudavelMs = 0;
    Serial.println("[ALERTA CRITICO] QUEDA TOTAL DE TODAS AS ROTAS WAN SIMULADA! Watchdog em contagem...");
  } else if (linha.startsWith("RTT:")) {
    unsigned long novoRtt = (unsigned long)linha.substring(4).toInt();
    registrarHeartbeatRecebido(novoRtt);
    Serial.printf("[EVENTO] RTT atualizado para %lu ms (Limite SLA: <= 250 ms)\n", novoRtt);
  } else if (linha.startsWith("CMD:")) {
    // Formato: CMD:surge,sway,heave,yaw
    float s = 0, sw = 0, h = 0, y = 0;
    if (sscanf(linha.c_str() + 4, "%f,%f,%f,%f", &s, &sw, &h, &y) == 4) {
      cmdRemotoOCC = {s, sw, h, y};
      registrarHeartbeatRecebido(rttAtualMedidoMs);
    }
  } else if (linha.startsWith("LOCAL:")) {
    // Comando vindo do Console de Superfície no Navio/FPSO (Rota 8 via cabo umbilical)
    float s = 0, sw = 0, h = 0, y = 0;
    if (sscanf(linha.c_str() + 6, "%f,%f,%f,%f", &s, &sw, &h, &y) == 4) {
      cmdConsoleLocal = {s, sw, h, y};
      Serial.println("[ROTA 8 LOCAL] Comando recebido diretamente do Console de Superficie!");
    }
  }
}

// =============================================================================
// 8. MÁQUINA DE ESTADOS FINITOS (FSM) DO FAIL-SAFE
// =============================================================================

void atualizarMaquinaEstadosFailSafe(unsigned long agoraMs) {
  unsigned long tempoSemHeartbeatMs = agoraMs - ultimoHeartbeatMs;
  bool linkDegradado = (tempoSemHeartbeatMs >= TIMEOUT_STAGE1_HOVER_MS) || (rttAtualMedidoMs > SLA_RTT_MAX_MS);

  if (linkDegradado) {
    inicioLinkSaudavelMs = 0; // Zera temporizador de histerese de recuperação
  }

  FailSafeState estadoAnterior = estadoAtual;

  // Regra de transição progressiva de segurança sob falha das rotas
  if (tempoSemHeartbeatMs >= TIMEOUT_STAGE3_HANDOVER_MS) {
    estadoAtual = STAGE_3_LOCAL_HANDOVER;
  } else if (tempoSemHeartbeatMs >= TIMEOUT_STAGE2_BACKOFF_MS) {
    if (estadoAtual < STAGE_2_SAFETY_BACKOFF) {
      estadoAtual = STAGE_2_SAFETY_BACKOFF;
      inicioRecuoStage2Ms = agoraMs;
      recuoConcluido = false;
    }
  } else if (linkDegradado) {
    if (estadoAtual == STAGE_0_NORMAL_OCC) {
      // Captura a profundidade e proa exatas no instante da falha para travar o ROV
      setpointProfundidade_m = sensores.depth_m;
      setpointProa_deg = sensores.heading_deg;
      pidDepth.resetar();
      pidHeading.resetar();
      estadoAtual = STAGE_1_HOVER_HOLD;
    }
  } else {
    // Link voltou ao normal: aplica histerese de 3 segundos antes de devolver ao OCC
    if (estadoAtual != STAGE_0_NORMAL_OCC) {
      if (inicioLinkSaudavelMs > 0 && (agoraMs - inicioLinkSaudavelMs >= TEMPO_HISTERESE_RECUP_MS)) {
        estadoAtual = STAGE_0_NORMAL_OCC;
        recuoConcluido = false;
        Serial.println("[RECUPERACAO] Link estavel por 3s -> Controle devolvido ao OCC Macae (Estagio 0).");
      }
    }
  }

  if (estadoAtual != estadoAnterior) {
    Serial.println("----------------------------------------------------------------------------");
    switch (estadoAtual) {
      case STAGE_0_NORMAL_OCC:
        Serial.println(">>> [FSM -> ESTAGIO 0] OPERACAO REMOTA NORMAL (OCC MACAE ATIVO)");
        break;
      case STAGE_1_HOVER_HOLD:
        Serial.printf(
          ">>> [FSM -> ESTAGIO 1] HOVERING LOCAL ATIVO! Travando Depth=%.2fm e Heading=%.1f deg\n",
          setpointProfundidade_m, setpointProa_deg
        );
        break;
      case STAGE_2_SAFETY_BACKOFF:
        Serial.println(">>> [FSM -> ESTAGIO 2] FAIL-SAFE ATIVO: INICIANDO RECUO AUTONOMO DE 2 A 3 METROS!");
        break;
      case STAGE_3_LOCAL_HANDOVER:
        Serial.println(">>> [FSM -> ESTAGIO 3] QUEDA > 15s: HANDOVER PARA CONSOLE LOCAL DE CONVES (ROTA 8)!");
        break;
    }
    Serial.println("----------------------------------------------------------------------------");
  }
}

// =============================================================================
// 9. SETUP E LOOP PRINCIPAL (TEMPO REAL A 50 HZ / CICLO DE 20 MS)
// =============================================================================

void setup() {
  Serial.begin(115200);
  delay(400);

  pinMode(PIN_LED_STATUS, OUTPUT);
  pinMode(PIN_STROBE_EMERG, OUTPUT);
  pinMode(PIN_RS485_DE_RE, OUTPUT);
  digitalWrite(PIN_RS485_DE_RE, LOW); // Modo recepção RS-485

  // Configura canais PWM de 50 Hz (16 bits de resolução) para os 4 ESCs no ESP32
  ledcAttach(PIN_ESC_SURGE_L,  50, 16);
  ledcAttach(PIN_ESC_SURGE_R,  50, 16);
  ledcAttach(PIN_ESC_HEAVE_V1, 50, 16);
  ledcAttach(PIN_ESC_HEAVE_V2, 50, 16);

  // Inicializa todos os propulsores em Neutro (1500 us) para armar os ESCs com segurança
  aplicarPropulsores(0.0f, 0.0f, 0.0f);

  ultimoHeartbeatMs = millis();
  inicioLinkSaudavelMs = millis();

  Serial.println("============================================================================");
  Serial.println("HACKIES 2026 - DESAFIO 1 (D01) - BRS ROBOTICA SUBMARINA");
  Serial.println("Controlador Embarcado ESP32 de Fail-Safe & Malha Fechada Local (Rota 8)");
  Serial.println("Comandos Serial: DROP (Simular Queda Total) | AUTO_HB_ON (Restaurar) | RTT:300");
  Serial.println("============================================================================");
}

unsigned long ultimoCicloControleMs = 0;
unsigned long ultimoLogTelemetriaMs = 0;

void loop() {
  unsigned long agoraMs = millis();

  // 1. Leitura de comandos via Serial / Cabo Umbilical RS-485
  while (Serial.available() > 0) {
    String linha = Serial.readStringUntil('\n');
    processarLinhaComando(linha);
  }

  // 2. Simulador interno de Heartbeat 10 Hz (quando AUTO_HB_ON está ativo na bancada)
  if (simuladorHeartbeatAutomatico && (agoraMs - ultimoHeartbeatMs >= 100)) {
    registrarHeartbeatRecebido(52);
  }

  // 3. Malha de Controle em Tempo Real a 50 Hz (dt = 20 ms -> RTT interno < 5 ms)
  if (agoraMs - ultimoCicloControleMs >= 20) {
    float dt_s = (agoraMs - ultimoCicloControleMs) / 1000.0f;
    ultimoCicloControleMs = agoraMs;

    atualizarMaquinaEstadosFailSafe(agoraMs);

    float surgeSaida = 0.0f;
    float yawSaida   = 0.0f;
    float heaveSaida = 0.0f;

    // Seleção da Lei de Controle conforme o Estágio da FSM
    switch (estadoAtual) {
      case STAGE_0_NORMAL_OCC:
        // Operação Normal: repassa comandos do piloto em Macaé
        surgeSaida = cmdRemotoOCC.surge;
        yawSaida   = cmdRemotoOCC.yaw;
        heaveSaida = cmdRemotoOCC.heave;
        digitalWrite(PIN_LED_STATUS, HIGH);
        digitalWrite(PIN_STROBE_EMERG, LOW);
        break;

      case STAGE_1_HOVER_HOLD:
        // Estágio 1 (> 0,5s sem HB ou RTT > 250ms): Zera avanço e ativa Auto-Depth + Auto-Heading
        surgeSaida = 0.0f;
        heaveSaida = pidDepth.calcular(setpointProfundidade_m, sensores.depth_m, dt_s);
        yawSaida   = pidHeading.calcular(setpointProa_deg, sensores.heading_deg, dt_s);
        digitalWrite(PIN_LED_STATUS, (agoraMs / 250) % 2); // Pisca rápido (Alerta Amarelo)
        break;

      case STAGE_2_SAFETY_BACKOFF:
        // Estágio 2 (> 1,8s sem HB): Recua de 2 a 3 metros com reverso controlado por 4,5s
        if (!recuoConcluido && (agoraMs - inicioRecuoStage2Ms <= DURACAO_RECUO_SEGURANCA_MS)) {
          surgeSaida = -35.0f; // 35% de propulsão reversa p/ afastar da estrutura submarina
        } else {
          recuoConcluido = true;
          surgeSaida = 0.0f;   // Após afastar 2-3 m, estaciona em segurança
        }
        heaveSaida = pidDepth.calcular(setpointProfundidade_m, sensores.depth_m, dt_s);
        yawSaida   = pidHeading.calcular(setpointProa_deg, sensores.heading_deg, dt_s);
        digitalWrite(PIN_LED_STATUS, (agoraMs / 120) % 2);
        digitalWrite(PIN_STROBE_EMERG, (agoraMs / 300) % 2); // Ativa strobe subaquático
        break;

      case STAGE_3_LOCAL_HANDOVER:
        // Estágio 3 (> 15s sem HB): Assume comandos locais de convés (Rota 8) ou mantém posição segura
        surgeSaida = cmdConsoleLocal.surge;
        yawSaida   = (abs(cmdConsoleLocal.yaw) > 1.0f)
                     ? cmdConsoleLocal.yaw
                     : pidHeading.calcular(setpointProa_deg, sensores.heading_deg, dt_s);
        heaveSaida = (abs(cmdConsoleLocal.heave) > 1.0f)
                     ? cmdConsoleLocal.heave
                     : pidDepth.calcular(setpointProfundidade_m, sensores.depth_m, dt_s);
        digitalWrite(PIN_LED_STATUS, (agoraMs / 80) % 2);
        digitalWrite(PIN_STROBE_EMERG, HIGH); // Strobe contínuo indicando modo Handover Local
        break;
    }

    aplicarPropulsores(surgeSaida, yawSaida, heaveSaida);
    atualizarSensoresSubmarinos(dt_s, heaveSaida, yawSaida);

    // 4. Telemetria de Diagnóstico a cada 500 ms no Monitor Serial / Console de Superfície
    if (agoraMs - ultimoLogTelemetriaMs >= 500) {
      ultimoLogTelemetriaMs = agoraMs;
      unsigned long semHbMs = agoraMs - ultimoHeartbeatMs;
      Serial.printf(
        "[TELEMETRIA ROV] FSM_Estagio=%d | Sem_HB=%4lums | RTT=%3lums | Depth=%.2fm (SP=%.2fm) | "
        "Heading=%.1f° | Thrusters(S=%.0f%%, H=%.0f%%, Y=%.0f%%)\n",
        (int)estadoAtual, semHbMs, rttAtualMedidoMs,
        sensores.depth_m, setpointProfundidade_m, sensores.heading_deg,
        surgeSaida, heaveSaida, yawSaida
      );
    }
  }
}
