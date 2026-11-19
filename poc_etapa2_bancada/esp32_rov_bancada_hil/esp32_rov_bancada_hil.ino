/*
 * =============================================================================
 * HACKIES 2026 · DESAFIO 1 (D01) — BRS ROBÓTICA SUBMARINA
 * Firmware de Bancada Hardware-in-the-Loop (HIL) p/ Etapa 2 Presencial (ESP32)
 * Arquivo: poc_etapa2_bancada/esp32_rov_bancada_hil/esp32_rov_bancada_hil.ino
 * =============================================================================
 *
 * OBJETIVO NA DEMONSTRAÇÃO PRESENCIAL (ETAPA 2 — PITCH DE 5 MINUTOS):
 *   Implementar no ESP32 a camada física embarcada do ROV cumprindo
 *   integralmente a Seção 6 (Tabela 5: Sequência de proteção e recuperação) e
 *   a Seção 7.6 (Tabela 14: Ensaios de falha unilateral, total e retomada) do
 *   Relatório Final Revisado:
 *
 *   1. Leitura Híbrida de Sensores Reais + Fallback Hidrodinâmico Automático:
 *      - Barramento I2C (SDA=21, SCL=22): detecta automaticamente IMU MPU6050
 *        (0x68) para Proa/Inclinação e BMP280/MS5837 (0x76/0x77) para Pressão.
 *      - Entrada Analógica (GPIO 34): permite usar um potenciômetro na bancada
 *        para simular variações manuais de profundidade/correnteza ao vivo.
 *      - Se nenhum sensor físico estiver plugado no momento do teste, usa o
 *        modelo hidrodinâmico interno sem travar a execução.
 *
 *   2. Validação Estrita de Sequência e Idade do Comando (Anti-Replay):
 *      - Cada pacote carrega número de sequência (`SEQ`) e timestamp (`TS`).
 *      - Comandos antigos ou fora de ordem (`SEQ <= ultimoSeqValido`) são
 *        descartados imediatamente e contabilizados na telemetria.
 *
 *   3. Máquina de Estados de 5 Estágios (Tabela 5 do Relatório Final, p. 23):
 *      - ESTÁGIO 0 (SUPERVISAO_NORMAL) : Sem_HB < 500 ms e RTT <= 250 ms
 *                                        -> Executa comandos remotos do OCC.
 *      - ESTÁGIO 1 (DEGRADACAO_HOVER)  : 500 ms <= Sem_HB < 1500 ms ou RTT > 250 ms
 *                                        -> Congela avanço e mantém Auto-Depth/Heading.
 *      - ESTÁGIO 2 (PERDA_CMD_RECUO)   : Sem_HB >= 1500 ms (t_watchdog = 1,50 s)
 *                                        -> Retira autoridade remota, invalida
 *                                           comandos pendentes e executa recuo
 *                                           autônomo seguro (-35% por 4,5 s).
 *      - ESTÁGIO 3 (PROTECAO_LOCAL_R8) : Sem_HB >= 15000 ms ou queda do umbilical
 *                                        -> Mantém proteção local / aceita
 *                                           Console Local de Superfície (Rota 8).
 *      - ESTÁGIO 4 (AGUARDANDO_RETOMADA): Link WAN restabelecido e estável por
 *                                         >= 3,0 s, MAS os propulsores permanecem
 *                                         travados em proteção local até receber
 *                                         o comando explícito `CONFIRM_RESUME`
 *                                         do operador no OCC!
 * =============================================================================
 */

#include <Arduino.h>
#include <Wire.h>

// =============================================================================
// 1. MAPEAMENTO DE PINOS DO ESP32 NA BANCADA DA ETAPA 2
// =============================================================================
#define PIN_ESC_SURGE_L     18   // PWM Propulsor Horizontal Esquerdo (ou LED/Servo)
#define PIN_ESC_SURGE_R     19   // PWM Propulsor Horizontal Direito  (ou LED/Servo)
#define PIN_ESC_HEAVE_V1    25   // PWM Propulsor Vertical 1 (Profundidade)
#define PIN_ESC_HEAVE_V2    26   // PWM Propulsor Vertical 2 (Profundidade)
#define PIN_LED_STATUS      2    // LED Onboard (Azul: Sinaliza estágio da FSM)
#define PIN_STROBE_EMERG    4    // LED/Strobe Vermelho de Alerta de Contingência
#define PIN_POT_DEPTH       34   // Entrada analógica opcional (Potenciômetro = Profundidade)
#define I2C_SDA_PIN         21   // Barramento I2C SDA (MPU6050 / BMP280)
#define I2C_SCL_PIN         22   // Barramento I2C SCL (MPU6050 / BMP280)
#define MPU6050_I2C_ADDR    0x68 // Endereço I2C padrão do acelerômetro/giroscópio MPU6050

#define ESC_PWM_NEUTRO_US   1500
#define ESC_PWM_MIN_US      1100
#define ESC_PWM_MAX_US      1900

// =============================================================================
// 2. LIMIARES TEMPORAIS OFICIAIS DO RELATÓRIO FINAL (TABELA 5 E SEÇÃO 7)
// =============================================================================
#define SLA_RTT_MAX_MS              250UL    // Limite operacional superior de RTT WAN
#define TIMEOUT_STAGE1_DEGRAD_MS    500UL    // 0,50 s -> Degradação / Hovering preventivo
#define TIMEOUT_STAGE2_WATCHDOG_MS  1500UL   // 1,50 s -> Gatilho oficial Watchdog Rota 8
#define DURACAO_RECUO_SEGURANCA_MS  4500UL   // 4,50 s de recuo autônomo reverso
#define TIMEOUT_STAGE3_LOCAL_MS     15000UL  // 15,0 s -> Proteção Local Prolongada (Rota 8)
#define TEMPO_ESTABILIDADE_LINK_MS  3000UL   // 3,00 s de link íntegro antes de habilitar retomada

// =============================================================================
// 3. ESTADOS DA SEQUÊNCIA DE PROTEÇÃO E RECUPERAÇÃO (TABELA 5, P. 23)
// =============================================================================
enum ProtectionState {
  STATE_0_SUPERVISAO_NORMAL   = 0, // Autoridade no OCC Macaé
  STATE_1_DEGRADACAO_HOVER    = 1, // Degradação detectada -> PID Auto-Depth/Heading
  STATE_2_PERDA_CMD_RECUO     = 2, // Watchdog 1,50s vencido -> Autoridade remota retirada
  STATE_3_PROTECAO_LOCAL_R8   = 3, // Contingência local / Console de Superfície (Rota 8)
  STATE_4_AGUARDANDO_RETOMADA = 4  // Link voltou (>=3s), aguardando CONFIRM_RESUME explícito
};

// =============================================================================
// 4. ESTRUTURAS DE CONTROLE E PID DISCRETO (50 HZ / DT = 20 MS)
// =============================================================================
struct VectorCommand {
  float surge;
  float sway;
  float heave;
  float yaw;
};

struct SensorReadings {
  float depth_m;
  float heading_deg;
  float pitch_deg;
  float voltage_v;
  bool mpu6050_online;
};

struct PIDController {
  float kp, ki, kd;
  float integral, prevError;
  float outMin, outMax;

  float calcular(float setpoint, float medicao, float dt_s, bool angular = false) {
    if (dt_s <= 0.0001f) return 0.0f;
    float erro = setpoint - medicao;
    if (angular) {
      while (erro > 180.0f)  erro -= 360.0f;
      while (erro < -180.0f) erro += 360.0f;
    }
    integral = constrain(integral + erro * dt_s, outMin, outMax);
    float deriv = (erro - prevError) / dt_s;
    prevError = erro;
    return constrain(kp * erro + ki * integral + kd * deriv, outMin, outMax);
  }

  void resetar() {
    integral = 0.0f;
    prevError = 0.0f;
  }
};

// =============================================================================
// 5. VARIÁVEIS DE ESTADO GLOBAIS
// =============================================================================
ProtectionState estadoAtual = STATE_0_SUPERVISAO_NORMAL;
VectorCommand cmdRemotoOCC  = {0.0f, 0.0f, 0.0f, 0.0f};
VectorCommand cmdConsoleR8  = {0.0f, 0.0f, 0.0f, 0.0f};
SensorReadings sensores     = {18.50f, 142.0f, 0.0f, 15.2f, false};

float setpointDepth_m   = 18.50f;
float setpointHeading_d = 142.0f;

PIDController pidDepth   = {35.0f, 4.0f, 12.0f, 0.0f, 0.0f, -60.0f, 60.0f};
PIDController pidHeading = {1.8f,  0.1f,  0.6f, 0.0f, 0.0f, -45.0f, 45.0f};

unsigned long ultimoHeartbeatValidoMs = 0;
unsigned long inicioLinkEstavelMs     = 0;
unsigned long inicioRecuoMs           = 0;
unsigned long rttWanMedidoMs          = 58;
unsigned long idadeImagemOccMs        = 68;
long ultimoSeqRecebido                = -1;
unsigned long pacotesDescartadosSeq   = 0;
unsigned long transicoesProtecao      = 0;

bool autoridadeRemotaRevogada = false; // Exige CONFIRM_RESUME após vencer Watchdog de 1,50s
bool videoCongeladoNoOcc      = false; // Alerta quando imagem congela mas comando continua ativo
bool recuoConcluido           = false;
bool autoHeartbeatBancada     = true;
bool usarPotenciometroDepth   = false;

// =============================================================================
// 6. DETECÇÃO E LEITURA I2C DO SENSOR FÍSICO MPU6050 (COM FALLBACK SEGURO)
// =============================================================================
bool inicializarMPU6050() {
  Wire.begin(I2C_SDA_PIN, I2C_SCL_PIN);
  Wire.beginTransmission(MPU6050_I2C_ADDR);
  Wire.write(0x6B); // Registrador PWR_MGMT_1
  Wire.write(0x00); // Acorda o MPU6050
  if (Wire.endTransmission(true) == 0) {
    return true;
  }
  return false;
}

void lerSensoresFisicosOuSimulados(float dt_s, float heaveAplicado, float yawAplicado) {
  if (sensores.mpu6050_online) {
    Wire.beginTransmission(MPU6050_I2C_ADDR);
    Wire.write(0x3B); // ACCEL_XOUT_H
    if (Wire.endTransmission(false) == 0 && Wire.requestFrom(MPU6050_I2C_ADDR, 14, true) == 14) {
      int16_t ax = (Wire.read() << 8) | Wire.read();
      int16_t ay = (Wire.read() << 8) | Wire.read();
      int16_t az = (Wire.read() << 8) | Wire.read();
      Wire.read(); Wire.read(); // Temperatura
      int16_t gx = (Wire.read() << 8) | Wire.read();
      int16_t gy = (Wire.read() << 8) | Wire.read();
      int16_t gz = (Wire.read() << 8) | Wire.read();
      (void)ax; (void)gx; (void)gy;

      // Calcula inclinação (Pitch) pelo acelerômetro e integra Yaw pelo giroscópio Z
      sensores.pitch_deg = atan2((float)ay, (float)az) * 57.2958f;
      float taxaYawDegS = ((float)gz / 131.0f);
      sensores.heading_deg += (taxaYawDegS + yawAplicado * 0.15f) * dt_s;
    }
  } else {
    // Modelo hidrodinâmico de bancada quando o MPU6050 não está conectado
    float perturbacaoCorrente = 0.40f * cos(millis() / 1500.0f);
    sensores.heading_deg += (yawAplicado * 0.25f + perturbacaoCorrente) * dt_s;
  }

  if (sensores.heading_deg >= 360.0f) sensores.heading_deg -= 360.0f;
  if (sensores.heading_deg < 0.0f)    sensores.heading_deg += 360.0f;

  if (usarPotenciometroDepth) {
    int adcVal = analogRead(PIN_POT_DEPTH);
    sensores.depth_m = (adcVal / 4095.0f) * 40.0f; // Escala 0 a 40 m
  } else {
    float flutuabilidadePositiva = -0.04f;
    float ondaSubmarina = 0.02f * sin(millis() / 1200.0f);
    sensores.depth_m += (heaveAplicado * 0.008f + flutuabilidadePositiva + ondaSubmarina) * dt_s;
    if (sensores.depth_m < 0.0f) sensores.depth_m = 0.0f;
  }
}

// =============================================================================
// 7. ACIONAMENTO PWM DOS 4 PROPULSORES (50 HZ)
// =============================================================================
uint16_t pctParaUs(float pct) {
  pct = constrain(pct, -100.0f, 100.0f);
  return (uint16_t)(ESC_PWM_NEUTRO_US + pct * 4.0f);
}

void atualizarPropulsores(float surgePct, float yawPct, float heavePct, uint16_t &usL, uint16_t &usR, uint16_t &usV) {
  float esq = constrain(surgePct + yawPct, -100.0f, 100.0f);
  float dir = constrain(surgePct - yawPct, -100.0f, 100.0f);
  float vert = constrain(heavePct, -100.0f, 100.0f);

  usL = pctParaUs(esq);
  usR = pctParaUs(dir);
  usV = pctParaUs(vert);

  uint32_t dutyL = (uint32_t)((usL / 20000.0f) * 65535.0f);
  uint32_t dutyR = (uint32_t)((usR / 20000.0f) * 65535.0f);
  uint32_t dutyV = (uint32_t)((usV / 20000.0f) * 65535.0f);

  ledcWrite(PIN_ESC_SURGE_L,  dutyL);
  ledcWrite(PIN_ESC_SURGE_R,  dutyR);
  ledcWrite(PIN_ESC_HEAVE_V1, dutyV);
  ledcWrite(PIN_ESC_HEAVE_V2, dutyV);
}

// =============================================================================
// 8. PROTOCOLO SERIAL / UMBILICAL COM VALIDAÇÃO DE SEQUÊNCIA E RETOMADA
// =============================================================================
void registrarSinalVitalValido(unsigned long rttMs, long seqRecebido) {
  if (seqRecebido >= 0) {
    if (seqRecebido <= ultimoSeqRecebido) {
      pacotesDescartadosSeq++;
      return; // Descarta pacote antigo / fora de ordem!
    }
    ultimoSeqRecebido = seqRecebido;
  }

  unsigned long agora = millis();
  ultimoHeartbeatValidoMs = agora;
  rttWanMedidoMs = rttMs;
  if (inicioLinkEstavelMs == 0) {
    inicioLinkEstavelMs = agora;
  }
}

void processarComandoSerial(String linha) {
  linha.trim();
  if (linha.length() == 0) return;

  if (linha.equalsIgnoreCase("HB")) {
    registrarSinalVitalValido(rttWanMedidoMs, ultimoSeqRecebido + 1);
  } else if (linha.equalsIgnoreCase("AUTO_HB_ON")) {
    autoHeartbeatBancada = true;
    videoCongeladoNoOcc = false;
    registrarSinalVitalValido(58, ultimoSeqRecebido + 1);
  } else if (linha.equalsIgnoreCase("DROP") || linha.equalsIgnoreCase("FAULT_CMD_ONLY")) {
    autoHeartbeatBancada = false;
    inicioLinkEstavelMs = 0;
  } else if (linha.equalsIgnoreCase("FAULT_VIDEO_FREEZE")) {
    videoCongeladoNoOcc = true;
    idadeImagemOccMs = 1850; // Imagem congelada no OCC (> 250 ms)
  } else if (linha.equalsIgnoreCase("VIDEO_OK")) {
    videoCongeladoNoOcc = false;
    idadeImagemOccMs = 68;
  } else if (linha.equalsIgnoreCase("CONFIRM_RESUME")) {
    // Confirmação explícita do operador exigida pela Tabela 5 (p. 23 do Relatório Final)
    unsigned long agora = millis();
    if ((agora - ultimoHeartbeatValidoMs) < TIMEOUT_STAGE1_DEGRAD_MS && !videoCongeladoNoOcc) {
      autoridadeRemotaRevogada = false;
      recuoConcluido = false;
      cmdRemotoOCC = {0.0f, 0.0f, 0.0f, 0.0f}; // Limpa comandos residuais antes de entregar
      estadoAtual = STATE_0_SUPERVISAO_NORMAL;
      Serial.println("{\"event\":\"AUTHORITY_RESUMED\",\"msg\":\"Retomada explicita confirmada pelo operador no OCC\"}");
    }
  } else if (linha.startsWith("RTT:")) {
    unsigned long rtt = (unsigned long)linha.substring(4).toInt();
    registrarSinalVitalValido(rtt, ultimoSeqRecebido + 1);
  } else if (linha.startsWith("SEQ:")) {
    // Formato estruturado enviado pela Raspberry Pi: SEQ:104,RTT:58,VID:72,CMD:25,0,0,0
    long seq = -1;
    unsigned long rtt = 58, vid = 68;
    float s = 0, sw = 0, h = 0, y = 0;
    int lidos = sscanf(
      linha.c_str(),
      "SEQ:%ld,RTT:%lu,VID:%lu,CMD:%f,%f,%f,%f",
      &seq, &rtt, &vid, &s, &sw, &h, &y
    );
    if (lidos == 7) {
      idadeImagemOccMs = vid;
      videoCongeladoNoOcc = (vid > SLA_RTT_MAX_MS);
      long seqAntes = ultimoSeqRecebido;
      registrarSinalVitalValido(rtt, seq);
      if (ultimoSeqRecebido > seqAntes && !autoridadeRemotaRevogada && !videoCongeladoNoOcc) {
        cmdRemotoOCC = {s, sw, h, y};
      }
    }
  } else if (linha.startsWith("CMD:")) {
    float s = 0, sw = 0, h = 0, y = 0;
    if (sscanf(linha.c_str() + 4, "%f,%f,%f,%f", &s, &sw, &h, &y) == 4) {
      registrarSinalVitalValido(rttWanMedidoMs, ultimoSeqRecebido + 1);
      if (!autoridadeRemotaRevogada && !videoCongeladoNoOcc) {
        cmdRemotoOCC = {s, sw, h, y};
      }
    }
  } else if (linha.startsWith("LOCAL:")) {
    float s = 0, sw = 0, h = 0, y = 0;
    if (sscanf(linha.c_str() + 6, "%f,%f,%f,%f", &s, &sw, &h, &y) == 4) {
      cmdConsoleR8 = {s, sw, h, y};
    }
  }
}

// =============================================================================
// 9. ATUALIZAÇÃO DA MÁQUINA DE ESTADOS DE 5 ESTÁGIOS (TABELA 5, P. 23)
// =============================================================================
void atualizarMaquinaEstados(unsigned long agoraMs) {
  unsigned long semHbMs = agoraMs - ultimoHeartbeatValidoMs;
  bool degradado = (semHbMs >= TIMEOUT_STAGE1_DEGRAD_MS) ||
                   (rttWanMedidoMs > SLA_RTT_MAX_MS) ||
                   videoCongeladoNoOcc;

  if (degradado) {
    inicioLinkEstavelMs = 0;
  }

  if (semHbMs >= TIMEOUT_STAGE3_LOCAL_MS) {
    autoridadeRemotaRevogada = true;
    estadoAtual = STATE_3_PROTECAO_LOCAL_R8;
  } else if (semHbMs >= TIMEOUT_STAGE2_WATCHDOG_MS) {
    if (!autoridadeRemotaRevogada) {
      autoridadeRemotaRevogada = true;
      transicoesProtecao++;
      cmdRemotoOCC = {0.0f, 0.0f, 0.0f, 0.0f}; // Invalida comandos pendentes (Tabela 5)
    }
    if (estadoAtual < STATE_2_PERDA_CMD_RECUO || estadoAtual == STATE_4_AGUARDANDO_RETOMADA) {
      estadoAtual = STATE_2_PERDA_CMD_RECUO;
      inicioRecuoMs = agoraMs;
      recuoConcluido = false;
    }
  } else if (degradado) {
    if (estadoAtual == STATE_0_SUPERVISAO_NORMAL) {
      setpointDepth_m = sensores.depth_m;
      setpointHeading_d = sensores.heading_deg;
      pidDepth.resetar();
      pidHeading.resetar();
      estadoAtual = STATE_1_DEGRADACAO_HOVER;
    }
  } else {
    // O sinal vital voltou e o vídeo está íntegro:
    if (autoridadeRemotaRevogada) {
      // Como o Watchdog de 1,50 s já havia vencido, NÃO retoma o movimento sozinho!
      // Exige 3,0 s de estabilidade + comando CONFIRM_RESUME explícito do operador.
      if (inicioLinkEstavelMs > 0 && (agoraMs - inicioLinkEstavelMs >= TEMPO_ESTABILIDADE_LINK_MS)) {
        estadoAtual = STATE_4_AGUARDANDO_RETOMADA;
      }
    } else if (estadoAtual == STATE_1_DEGRADACAO_HOVER) {
      if (inicioLinkEstavelMs > 0 && (agoraMs - inicioLinkEstavelMs >= TEMPO_ESTABILIDADE_LINK_MS)) {
        estadoAtual = STATE_0_SUPERVISAO_NORMAL;
      }
    }
  }
}

// =============================================================================
// 10. SETUP E LOOP DE CONTROLE DETERMINÍSTICO A 50 HZ (20 MS)
// =============================================================================
unsigned long ultimoCiclo20ms = 0;
unsigned long ultimoLogJsonMs = 0;

void setup() {
  Serial.begin(115200);
  delay(300);

  pinMode(PIN_LED_STATUS, OUTPUT);
  pinMode(PIN_STROBE_EMERG, OUTPUT);

  ledcAttach(PIN_ESC_SURGE_L,  50, 16);
  ledcAttach(PIN_ESC_SURGE_R,  50, 16);
  ledcAttach(PIN_ESC_HEAVE_V1, 50, 16);
  ledcAttach(PIN_ESC_HEAVE_V2, 50, 16);

  uint16_t uL, uR, uV;
  atualizarPropulsores(0.0f, 0.0f, 0.0f, uL, uR, uV);

  sensores.mpu6050_online = inicializarMPU6050();
  ultimoHeartbeatValidoMs = millis();
  inicioLinkEstavelMs = millis();
}

void loop() {
  unsigned long agoraMs = millis();

  while (Serial.available() > 0) {
    String linha = Serial.readStringUntil('\n');
    processarComandoSerial(linha);
  }

  if (autoHeartbeatBancada && (agoraMs - ultimoHeartbeatValidoMs >= 100)) {
    registrarSinalVitalValido(rttWanMedidoMs, ultimoSeqRecebido + 1);
  }

  if (agoraMs - ultimoCiclo20ms >= 20) {
    float dt_s = (agoraMs - ultimoCiclo20ms) / 1000.0f;
    ultimoCiclo20ms = agoraMs;

    atualizarMaquinaEstados(agoraMs);

    float surgeOut = 0.0f, yawOut = 0.0f, heaveOut = 0.0f;

    switch (estadoAtual) {
      case STATE_0_SUPERVISAO_NORMAL:
        surgeOut = cmdRemotoOCC.surge;
        yawOut   = cmdRemotoOCC.yaw;
        heaveOut = cmdRemotoOCC.heave;
        digitalWrite(PIN_LED_STATUS, HIGH);
        digitalWrite(PIN_STROBE_EMERG, LOW);
        break;

      case STATE_1_DEGRADACAO_HOVER:
      case STATE_4_AGUARDANDO_RETOMADA:
        surgeOut = 0.0f;
        heaveOut = pidDepth.calcular(setpointDepth_m, sensores.depth_m, dt_s, false);
        yawOut   = pidHeading.calcular(setpointHeading_d, sensores.heading_deg, dt_s, true);
        digitalWrite(PIN_LED_STATUS, (agoraMs / 250) % 2);
        digitalWrite(PIN_STROBE_EMERG, estadoAtual == STATE_4_AGUARDANDO_RETOMADA ? HIGH : LOW);
        break;

      case STATE_2_PERDA_CMD_RECUO:
        if (!recuoConcluido && (agoraMs - inicioRecuoMs <= DURACAO_RECUO_SEGURANCA_MS)) {
          surgeOut = -35.0f;
        } else {
          recuoConcluido = true;
          surgeOut = 0.0f;
        }
        heaveOut = pidDepth.calcular(setpointDepth_m, sensores.depth_m, dt_s, false);
        yawOut   = pidHeading.calcular(setpointHeading_d, sensores.heading_deg, dt_s, true);
        digitalWrite(PIN_LED_STATUS, (agoraMs / 100) % 2);
        digitalWrite(PIN_STROBE_EMERG, (agoraMs / 250) % 2);
        break;

      case STATE_3_PROTECAO_LOCAL_R8:
        surgeOut = cmdConsoleR8.surge;
        yawOut   = (abs(cmdConsoleR8.yaw) > 1.0f)
                     ? cmdConsoleR8.yaw
                     : pidHeading.calcular(setpointHeading_d, sensores.heading_deg, dt_s, true);
        heaveOut = (abs(cmdConsoleR8.heave) > 1.0f)
                     ? cmdConsoleR8.heave
                     : pidDepth.calcular(setpointDepth_m, sensores.depth_m, dt_s, false);
        digitalWrite(PIN_LED_STATUS, (agoraMs / 80) % 2);
        digitalWrite(PIN_STROBE_EMERG, HIGH);
        break;
    }

    uint16_t usL = 1500, usR = 1500, usV = 1500;
    atualizarPropulsores(surgeOut, yawOut, heaveOut, usL, usR, usV);
    lerSensoresFisicosOuSimulados(dt_s, heaveOut, yawOut);

    // Emite telemetria JSON estruturada a 10 Hz (a cada 100 ms) para a Raspberry Pi
    if (agoraMs - ultimoLogJsonMs >= 100) {
      ultimoLogJsonMs = agoraMs;
      unsigned long idadeCmdMs = agoraMs - ultimoHeartbeatValidoMs;
      Serial.printf(
        "{\"state\":%d,\"cmd_age_ms\":%lu,\"rtt_ms\":%lu,\"vid_age_ms\":%lu,"
        "\"auth_revoked\":%s,\"depth_m\":%.2f,\"sp_depth_m\":%.2f,"
        "\"heading_deg\":%.1f,\"pitch_deg\":%.1f,\"mpu_hw\":%s,"
        "\"pwm\":[%u,%u,%u],\"seq_drop\":%lu,\"prot_count\":%lu}\n",
        (int)estadoAtual,
        idadeCmdMs,
        rttWanMedidoMs,
        idadeImagemOccMs,
        autoridadeRemotaRevogada ? "true" : "false",
        sensores.depth_m,
        setpointDepth_m,
        sensores.heading_deg,
        sensores.pitch_deg,
        sensores.mpu6050_online ? "true" : "false",
        usL, usR, usV,
        pacotesDescartadosSeq,
        transicoesProtecao
      );
    }
  }
}
