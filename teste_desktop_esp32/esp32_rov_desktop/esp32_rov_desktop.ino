/*
 * =============================================================================
 * HACKIES 2026 · DESAFIO 1 (D01) — TESTE DIRETO NO DESKTOP UBUNTU C/ PROTOBOARD DE LEDS
 * Sketch: teste_desktop_esp32/esp32_rov_desktop/esp32_rov_desktop.ino
 * =============================================================================
 *
 * ESQUEMA DE PINOS NA PROTOBOARD:
 *   Comandos Direcionais (acendem conforme a tecla / botão pressionado):
 *     - D18 (GPIO 18) -> Letra A  (Girar para Esquerda / Yaw -)
 *     - D19 (GPIO 19) -> Letra S  (Recuar / Ré — também acende na ré do Failsafe!)
 *     - D21 (GPIO 21) -> Letra D  (Girar para Direita / Yaw +)
 *     - D22 (GPIO 22) -> Letra W  (Avançar / Frente)
 *     - D5  (GPIO 5)  -> Letra Q  (Subir / Heave -)
 *     - D4  (GPIO 4)  -> Letra E  (Descer / Heave +)  [*Movido de RX0 -> D4]
 *
 *   LEDs Indicadores de Segurança (Semáforo Oficial da Máquina de Estados):
 *     - D2  (GPIO 2)  -> LED VERDE    [*Movido de TX0 -> D2; espelha LED azul onboard]
 *     - D23 (GPIO 23) -> LED VERMELHO [Alerta, Failsafe e Trava de Segurança]
 *
 *   ⚠️ AVISO DE HARDWARE IMPORTANTE SOBRE RX0 (GPIO 3) E TX0 (GPIO 1):
 *     Os pinos RX0 e TX0 são ligados diretamente ao chip USB da placa ESP32
 *     (UART0 a 115200 bps). Se o código configurasse RX0/TX0 como saídas GPIO
 *     enquanto você usa o cabo USB, a comunicação com o computador pararia!
 *     Por isso, passe o jumper da letra E para D4 e o do LED Verde para D2.
 * =============================================================================
 */

#include <Arduino.h>

// =============================================================================
// 1. PINOS DA PROTOBOARD E TEMPOS DE SEGURANÇA (TABELA 5 DO RELATÓRIO)
// =============================================================================
const int PIN_LED_A_ESQ    = 18;  // D18 -> Letra A (Esquerda)
const int PIN_LED_S_BAIXO  = 19;  // D19 -> Letra S (Ré / Failsafe recuo)
const int PIN_LED_D_DIR    = 21;  // D21 -> Letra D (Direita)
const int PIN_LED_W_CIMA   = 22;  // D22 -> Letra W (Frente)
const int PIN_LED_Q_SUBIR  = 5;   // D5  -> Letra Q (Subir)
const int PIN_LED_E_DESCER = 4;   // D4  -> Letra E (Descer) [evita conflito com RX0]
const int PIN_LED_VERDE    = 2;   // D2  -> Indicador Verde  [evita conflito com TX0]
const int PIN_LED_VERMELHO = 23;  // D23 -> Indicador Vermelho

const unsigned long BAUD_SERIAL             = 115200;
const unsigned long CICLO_CONTROLE_MS       = 20;     // 50 Hz
const unsigned long INTERVALO_TELEMETRIA_MS = 100;    // 10 Hz

const unsigned long SLA_RTT_MAX_MS          = 250;
const unsigned long TIMEOUT_DEGRADACAO_MS   = 500;    // 0,50 s -> Estado 1
const unsigned long TIMEOUT_WATCHDOG_MS     = 1500;   // 1,50 s -> Estado 2 (Rota 8)
const unsigned long DURACAO_RECUO_SEG_MS    = 4500;   // 4,50 s recuo autônomo seguro
const unsigned long TIMEOUT_LOCAL_MS        = 15000;  // 15,0 s -> Estado 3
const unsigned long TEMPO_LINK_ESTAVEL_MS   = 3000;   // 3,00 s íntegro -> Estado 4

// =============================================================================
// 2. ESTRUTURAS DE ESTADO, COMANDO, SENSORES FICTÍCIOS, MOTORES E LEDS
// =============================================================================
enum EstadoProtecao {
  ESTADO_0_NOMINAL_OCC      = 0,
  ESTADO_1_DEGRADACAO       = 1,
  ESTADO_2_FAILSAFE_ROTA8   = 2,
  ESTADO_3_AUTONOMO_LOCAL   = 3,
  ESTADO_4_AGUARDA_OPERADOR = 4
};

struct ComandoRemoto {
  long  seq;
  float surge;
  float sway;
  float heave;
  float yaw;
  char  botao[24];
};

struct SensoresFicticios {
  float profundidade_m;
  float sp_profundidade_m;
  float rumo_graus;
  float pitch_graus;
  float temp_agua_c;
  float bateria_v;
  float corrente_a;
};

struct MotoresVirtuais {
  int  pwm_esq_us;
  int  pwm_dir_us;
  int  pwm_vert_us;
  char output_acao[64];
};

struct LedsProtoboard {
  bool w;
  bool a;
  bool s;
  bool d;
  bool q;
  bool e;
  bool verde;
  bool vermelho;
};

EstadoProtecao    estadoAtual = ESTADO_0_NOMINAL_OCC;
ComandoRemoto     cmdAtivo    = {0, 0.0f, 0.0f, 0.0f, 0.0f, "NENHUM"};
SensoresFicticios sensores    = {18.50f, 18.50f, 142.0f, 0.0f, 16.4f, 15.2f, 1.8f};
MotoresVirtuais   motores     = {1500, 1500, 1500, "PAIRANDO (NEUTRO 1500us)"};
LedsProtoboard    leds        = {false, false, false, false, false, false, true, false};

unsigned long ultimoSinalValidoMs      = 0;
unsigned long inicioLinkEstavelMs      = 0;
unsigned long inicioRecuoFailsafeMs    = 0;
unsigned long rttWanInformadoMs        = 20;
unsigned long idadeVideoInformadaMs    = 40;

long          ultimoSeqAceito          = 0;
unsigned long pacotesDescartadosSeq    = 0;
bool          autoridadeRevogada       = false;
bool          videoCongelado           = false;
bool          corteUmbilicalSimulado   = false;
bool          recuoConcluido           = false;
bool          autoHeartbeatInterno     = true;

// =============================================================================
// 3. SIMULADOR DE MOTORES/SENSORES FICTÍCIOS E CONTROLE DOS LEDS DA PROTOBOARD
// =============================================================================
const char* nomeDoEstado(EstadoProtecao st) {
  switch (st) {
    case ESTADO_0_NOMINAL_OCC:      return "OCC_MACAE_NOMINAL";
    case ESTADO_1_DEGRADACAO:       return "DEGRADACAO_HOVER";
    case ESTADO_2_FAILSAFE_ROTA8:   return "FAILSAFE_ROTA8_RECUO";
    case ESTADO_3_AUTONOMO_LOCAL:   return "ESP32_AUTONOMO_LOCAL";
    case ESTADO_4_AGUARDA_OPERADOR: return "AGUARDANDO_CONFIRMACAO";
    default:                        return "DESCONHECIDO";
  }
}

int percentualParaPwm(float pct) {
  pct = constrain(pct, -100.0f, 100.0f);
  return 1500 + (int)(pct * 4.0f);
}

void simularMotoresESensores(float dt_s, float surgeCmd, float yawCmd, float heaveCmd) {
  float outEsq  = constrain(surgeCmd + yawCmd, -100.0f, 100.0f);
  float outDir  = constrain(surgeCmd - yawCmd, -100.0f, 100.0f);
  float outVert = constrain(heaveCmd, -100.0f, 100.0f);

  motores.pwm_esq_us  = percentualParaPwm(outEsq);
  motores.pwm_dir_us  = percentualParaPwm(outDir);
  motores.pwm_vert_us = percentualParaPwm(outVert);

  if (estadoAtual == ESTADO_2_FAILSAFE_ROTA8) {
    snprintf(
      motores.output_acao,
      sizeof(motores.output_acao),
      recuoConcluido ? "FAILSAFE ROTA 8: HOVER TRAVADO" : "FAILSAFE ROTA 8: RECUO SEGURO (-35%%)"
    );
  } else if (estadoAtual == ESTADO_3_AUTONOMO_LOCAL) {
    snprintf(motores.output_acao, sizeof(motores.output_acao), "CONTINGENCIA AUTONOMA NO ESP32 (NEUTRO)");
  } else if (estadoAtual == ESTADO_4_AGUARDA_OPERADOR) {
    snprintf(motores.output_acao, sizeof(motores.output_acao), "LINK OK - TRAVADO ATE CONFIRMACAO HUMANA");
  } else if (estadoAtual == ESTADO_1_DEGRADACAO) {
    snprintf(motores.output_acao, sizeof(motores.output_acao), "DEGRADADO: AVANCO BLOQUEADO (HOVER)");
  } else {
    if (abs(surgeCmd) < 1.0f && abs(yawCmd) < 1.0f && abs(heaveCmd) < 1.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "PARADO EM PAIRAGEM (NEUTRO 1500us)");
    } else if (surgeCmd > 5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "AVANCANDO PARA FRENTE (+%.0f%%)", surgeCmd);
    } else if (surgeCmd < -5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "RECUANDO PARA TRAS (%.0f%%)", surgeCmd);
    } else if (yawCmd > 5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "GIRANDO PARA DIREITA (+%.0f%%)", yawCmd);
    } else if (yawCmd < -5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "GIRANDO PARA ESQUERDA (%.0f%%)", yawCmd);
    } else if (heaveCmd < -5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "SUBINDO A SUPERFICIE (%.0f%%)", heaveCmd);
    } else if (heaveCmd > 5.0f) {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "MERGULHANDO (+%.0f%%)", heaveCmd);
    } else {
      snprintf(motores.output_acao, sizeof(motores.output_acao), "MANOBRA COMBINADA ATIVA");
    }
  }

  float ondaSuave = 0.015f * sin(millis() / 1300.0f);
  float flutuacao = (estadoAtual == ESTADO_0_NOMINAL_OCC) ? 0.0f : (sensores.sp_profundidade_m - sensores.profundidade_m) * 0.45f;
  sensores.profundidade_m = constrain(sensores.profundidade_m + (heaveCmd * 0.025f + flutuacao + ondaSuave) * dt_s, 0.0f, 300.0f);
  if (estadoAtual == ESTADO_0_NOMINAL_OCC) {
    sensores.sp_profundidade_m = sensores.profundidade_m;
  }

  float correnteMar = 0.25f * cos(millis() / 1700.0f);
  sensores.rumo_graus += (yawCmd * 0.85f + correnteMar) * dt_s;
  while (sensores.rumo_graus >= 360.0f) sensores.rumo_graus -= 360.0f;
  while (sensores.rumo_graus < 0.0f)    sensores.rumo_graus += 360.0f;

  float pitchAlvo = -surgeCmd * 0.08f + 0.3f * sin(millis() / 1100.0f);
  sensores.pitch_graus += (pitchAlvo - sensores.pitch_graus) * min(1.0f, dt_s * 6.0f);
  sensores.temp_agua_c = constrain(18.0f - (sensores.profundidade_m * 0.04f) + 0.1f * sin(millis() / 4000.0f), 4.0f, 28.0f);

  float cargaTotalPct = (abs(outEsq) + abs(outDir) + abs(outVert)) / 3.0f;
  sensores.corrente_a = 1.8f + (cargaTotalPct * 0.18f);
  sensores.bateria_v  = 15.3f - (sensores.corrente_a * 0.03f);
}

void atualizarLedsProtoboard(unsigned long agoraMs) {
  // 1. LEDs dos comandos direcionais (W, A, S, D, Q, E)
  if (estadoAtual == ESTADO_0_NOMINAL_OCC) {
    leds.w = (cmdAtivo.surge >  1.0f);
    leds.s = (cmdAtivo.surge < -1.0f);
    leds.a = (cmdAtivo.yaw   < -1.0f);
    leds.d = (cmdAtivo.yaw   >  1.0f);
    leds.q = (cmdAtivo.heave < -1.0f);
    leds.e = (cmdAtivo.heave >  1.0f);
  } else if (estadoAtual == ESTADO_2_FAILSAFE_ROTA8) {
    // Em Failsafe Rota 8, acende o LED S (ré automática de 4,50 s) e apaga os demais!
    leds.w = false;
    leds.a = false;
    leds.s = !recuoConcluido;
    leds.d = false;
    leds.q = false;
    leds.e = false;
  } else {
    // Estados 1, 3 e 4: nenhum comando direcional é energizado
    leds.w = leds.a = leds.s = leds.d = leds.q = leds.e = false;
  }

  // 2. Semáforo Verde (D2) e Vermelho (D23) representando a segurança da missão:
  switch (estadoAtual) {
    case ESTADO_0_NOMINAL_OCC:
      leds.verde    = true;   // Verde FIXO: Link OK + autoridade remota no OCC
      leds.vermelho = false;  // Vermelho APAGADO: sem alertas
      break;

    case ESTADO_1_DEGRADACAO: {
      // Verde e Vermelho piscam devagar juntos: atenção! (vídeo congelado / latência > 250 ms)
      bool pulso = ((agoraMs / 300) % 2) == 0;
      leds.verde    = pulso;
      leds.vermelho = pulso;
      break;
    }

    case ESTADO_2_FAILSAFE_ROTA8:
      // Verde APAGADO (autoridade revogada) + Vermelho PISCA RÁPIDO (Alarme Rota 8!)
      leds.verde    = false;
      leds.vermelho = ((agoraMs / 120) % 2) == 0;
      break;

    case ESTADO_3_AUTONOMO_LOCAL:
      // Verde APAGADO + Vermelho FIXO: contingência local / corte de cabo
      leds.verde    = false;
      leds.vermelho = true;
      break;

    case ESTADO_4_AGUARDA_OPERADOR:
      // Verde PISCA ("link voltou, pode confirmar!") + Vermelho FIXO ("ainda travado!")
      leds.verde    = ((agoraMs / 400) % 2) == 0;
      leds.vermelho = true;
      break;
  }

  // Escreve fisicamente nos 8 pinos da protoboard
  digitalWrite(PIN_LED_W_CIMA,   leds.w ? HIGH : LOW);
  digitalWrite(PIN_LED_A_ESQ,    leds.a ? HIGH : LOW);
  digitalWrite(PIN_LED_S_BAIXO,  leds.s ? HIGH : LOW);
  digitalWrite(PIN_LED_D_DIR,    leds.d ? HIGH : LOW);
  digitalWrite(PIN_LED_Q_SUBIR,  leds.q ? HIGH : LOW);
  digitalWrite(PIN_LED_E_DESCER, leds.e ? HIGH : LOW);
  digitalWrite(PIN_LED_VERDE,    leds.verde ? HIGH : LOW);
  digitalWrite(PIN_LED_VERMELHO, leds.vermelho ? HIGH : LOW);
}

unsigned long deltaMsSeguro(unsigned long agoraMs, unsigned long refMs) {
  return (agoraMs >= refMs) ? (agoraMs - refMs) : 0UL;
}

void enviarTelemetriaJson(const char* tipoMsg, long seqEcho, unsigned long espProcUs) {
  unsigned long semSinalMs = deltaMsSeguro(millis(), ultimoSinalValidoMs);
  Serial.printf(
    "{\"tipo\":\"%s\",\"seq_echo\":%ld,\"esp_proc_us\":%lu,\"botao\":\"%s\","
    "\"output_acao\":\"%s\",\"estado\":%d,\"estado_nome\":\"%s\","
    "\"auth_revoked\":%s,\"pwm\":[%d,%d,%d],\"depth_m\":%.2f,\"sp_depth_m\":%.2f,"
    "\"heading_deg\":%.1f,\"pitch_deg\":%.1f,\"temp_agua_c\":%.1f,"
    "\"bateria_v\":%.2f,\"corrente_a\":%.1f,\"cmd_age_ms\":%lu,"
    "\"seq_drop\":%lu,\"hb_mode\":\"%s\","
    "\"leds\":{\"W\":%d,\"A\":%d,\"S\":%d,\"D\":%d,\"Q\":%d,\"E\":%d,\"verde\":%d,\"vermelho\":%d}}\n",
    tipoMsg, seqEcho, espProcUs, cmdAtivo.botao, motores.output_acao,
    (int)estadoAtual, nomeDoEstado(estadoAtual), autoridadeRevogada ? "true" : "false",
    motores.pwm_esq_us, motores.pwm_dir_us, motores.pwm_vert_us,
    sensores.profundidade_m, sensores.sp_profundidade_m, sensores.rumo_graus,
    sensores.pitch_graus, sensores.temp_agua_c, sensores.bateria_v, sensores.corrente_a,
    semSinalMs, pacotesDescartadosSeq, autoHeartbeatInterno ? "AUTO_INTERNO" : "REAL_EXTERNO",
    leds.w ? 1 : 0, leds.a ? 1 : 0, leds.s ? 1 : 0, leds.d ? 1 : 0,
    leds.q ? 1 : 0, leds.e ? 1 : 0, leds.verde ? 1 : 0, leds.vermelho ? 1 : 0
  );
}

// =============================================================================
// 4. MÁQUINA DE ESTADOS DE PROTEÇÃO (5 ESTÁGIOS)
// =============================================================================
void atualizarMaquinaEstados(unsigned long agoraMs) {
  unsigned long semSinalMs = deltaMsSeguro(agoraMs, ultimoSinalValidoMs);
  bool canalDegradado = corteUmbilicalSimulado || (semSinalMs >= TIMEOUT_DEGRADACAO_MS) ||
                        (rttWanInformadoMs > SLA_RTT_MAX_MS) || videoCongelado;

  if (canalDegradado) inicioLinkEstavelMs = 0;

  if (corteUmbilicalSimulado || semSinalMs >= TIMEOUT_LOCAL_MS) {
    autoridadeRevogada = true;
    estadoAtual = ESTADO_3_AUTONOMO_LOCAL;
    cmdAtivo.surge = 0.0f; cmdAtivo.yaw = 0.0f; cmdAtivo.heave = 0.0f;
  } else if (semSinalMs >= TIMEOUT_WATCHDOG_MS) {
    if (!autoridadeRevogada) {
      autoridadeRevogada = true;
      cmdAtivo.surge = 0.0f; cmdAtivo.sway = 0.0f; cmdAtivo.heave = 0.0f; cmdAtivo.yaw = 0.0f;
    }
    if (estadoAtual < ESTADO_2_FAILSAFE_ROTA8 || estadoAtual == ESTADO_4_AGUARDA_OPERADOR) {
      estadoAtual = ESTADO_2_FAILSAFE_ROTA8;
      inicioRecuoFailsafeMs = agoraMs;
      recuoConcluido = false;
    }
  } else if (canalDegradado) {
    if (estadoAtual == ESTADO_0_NOMINAL_OCC) {
      sensores.sp_profundidade_m = sensores.profundidade_m;
      estadoAtual = ESTADO_1_DEGRADACAO;
    }
  } else {
    if (autoridadeRevogada) {
      if (inicioLinkEstavelMs > 0 && (deltaMsSeguro(agoraMs, inicioLinkEstavelMs) >= TEMPO_LINK_ESTAVEL_MS)) {
        estadoAtual = ESTADO_4_AGUARDA_OPERADOR;
      }
    } else if (estadoAtual == ESTADO_1_DEGRADACAO) {
      if (inicioLinkEstavelMs > 0 && (deltaMsSeguro(agoraMs, inicioLinkEstavelMs) >= TEMPO_LINK_ESTAVEL_MS)) {
        estadoAtual = ESTADO_0_NOMINAL_OCC;
      }
    }
  }
}

void calcularSaidaAtiva(unsigned long agoraMs, float &surgeOut, float &yawOut, float &heaveOut) {
  switch (estadoAtual) {
    case ESTADO_0_NOMINAL_OCC:
      surgeOut = cmdAtivo.surge;
      yawOut   = cmdAtivo.yaw;
      heaveOut = cmdAtivo.heave;
      break;

    case ESTADO_2_FAILSAFE_ROTA8:
      if (!recuoConcluido && (agoraMs - inicioRecuoFailsafeMs <= DURACAO_RECUO_SEG_MS)) {
        surgeOut = -35.0f;
      } else {
        recuoConcluido = true;
        surgeOut = 0.0f;
      }
      yawOut   = 0.0f;
      heaveOut = constrain((sensores.sp_profundidade_m - sensores.profundidade_m) * 20.0f, -40.0f, 40.0f);
      break;

    default:
      surgeOut = 0.0f;
      yawOut   = 0.0f;
      heaveOut = constrain((sensores.sp_profundidade_m - sensores.profundidade_m) * 20.0f, -40.0f, 40.0f);
      break;
  }
}

// =============================================================================
// 5. RECEPÇÃO SERIAL NÃO-BLOQUEANTE E RESPOSTA INSTANTÂNEA (`CMD_ACK`)
// =============================================================================
void limparTexto(const char* origem, char* destino, size_t maxLen) {
  size_t j = 0;
  for (size_t i = 0; origem[i] != '\0' && j < maxLen - 1; i++) {
    char c = origem[i];
    if (isalnum((unsigned char)c) || c == '_' || c == '-') destino[j++] = (char)toupper((unsigned char)c);
  }
  destino[j] = '\0';
  if (j == 0) strncpy(destino, "CMD", maxLen - 1);
}

void processarComando(long seq, const char* btnRaw, float s, float sw, float h, float y, unsigned long rtt, unsigned long vid, unsigned long tInicioUs) {
  unsigned long agoraMs = millis();

  if (seq > 0 && seq <= ultimoSeqAceito) {
    pacotesDescartadosSeq++;
    enviarTelemetriaJson("SEQ_DROP", seq, micros() - tInicioUs);
    return;
  }

  ultimoSeqAceito = (seq > 0) ? seq : (ultimoSeqAceito + 1);
  if (seq <= 0) seq = ultimoSeqAceito;

  ultimoSinalValidoMs    = agoraMs;
  rttWanInformadoMs      = rtt;
  idadeVideoInformadaMs  = vid;
  videoCongelado         = (vid > 350);
  corteUmbilicalSimulado = false;
  if (inicioLinkEstavelMs == 0) inicioLinkEstavelMs = agoraMs;

  atualizarMaquinaEstados(agoraMs);
  limparTexto(btnRaw, cmdAtivo.botao, sizeof(cmdAtivo.botao));
  cmdAtivo.seq = seq;

  if (!autoridadeRevogada && !videoCongelado && estadoAtual == ESTADO_0_NOMINAL_OCC) {
    cmdAtivo.surge = constrain(s, -100.0f, 100.0f);
    cmdAtivo.sway  = constrain(sw, -100.0f, 100.0f);
    cmdAtivo.heave = constrain(h, -100.0f, 100.0f);
    cmdAtivo.yaw   = constrain(y, -100.0f, 100.0f);
  }

  float sO = 0, yO = 0, hO = 0;
  calcularSaidaAtiva(agoraMs, sO, yO, hO);
  simularMotoresESensores(0.020f, sO, yO, hO);
  atualizarLedsProtoboard(agoraMs);
  enviarTelemetriaJson("CMD_ACK", seq, micros() - tInicioUs);
}

void processarLinha(const char* linha) {
  unsigned long t0 = micros();
  unsigned long agora = millis();

  if (strncmp(linha, "CMD:", 4) == 0) {
    long seq = 0;
    char btn[24] = "CMD";
    float s = 0, sw = 0, h = 0, y = 0;
    unsigned long rtt = rttWanInformadoMs, vid = idadeVideoInformadaMs;
    if (sscanf(linha + 4, "SEQ=%ld,BTN=%23[^,],S=%f,W=%f,H=%f,Y=%f,RTT=%lu,VID=%lu", &seq, btn, &s, &sw, &h, &y, &rtt, &vid) >= 6) {
      processarComando(seq, btn, s, sw, h, y, rtt, vid, t0);
    }
    return;
  }

  if (strncmp(linha, "HB:", 3) == 0) {
    long seq = 0;
    unsigned long rtt = rttWanInformadoMs, vid = idadeVideoInformadaMs;
    if (sscanf(linha + 3, "SEQ=%ld,RTT=%lu,VID=%lu", &seq, &rtt, &vid) >= 1) {
      if (seq > ultimoSeqAceito) {
        ultimoSeqAceito = seq;
        ultimoSinalValidoMs = agora;
        rttWanInformadoMs = rtt;
        idadeVideoInformadaMs = vid;
        videoCongelado = (vid > 350);
        corteUmbilicalSimulado = false;
        if (inicioLinkEstavelMs == 0) inicioLinkEstavelMs = agora;
      }
      // Não envia JSON gigante a cada HB (TELEMETRIA já sai a 10 Hz), mantendo a USB livre e rápida!
    }
    return;
  }

  if (strcmp(linha, "AUTO_HB:0") == 0 || strcmp(linha, "SESSION_INIT") == 0) {
    // Nova sessão iniciada pela ponte Python no Desktop: limpa eventual Failsafe antigo e destrava Estado 0!
    autoHeartbeatInterno   = false;
    ultimoSeqAceito        = 0;
    ultimoSinalValidoMs    = agora;
    inicioLinkEstavelMs    = agora;
    videoCongelado         = false;
    corteUmbilicalSimulado = false;
    autoridadeRevogada     = false;
    recuoConcluido         = false;
    estadoAtual            = ESTADO_0_NOMINAL_OCC;
    cmdAtivo               = {0, 0.0f, 0.0f, 0.0f, 0.0f, "PRONTO"};
    float sO = 0, yO = 0, hO = 0;
    calcularSaidaAtiva(agora, sO, yO, hO);
    simularMotoresESensores(0.020f, sO, yO, hO);
    atualizarLedsProtoboard(agora);
    enviarTelemetriaJson("SESSION_OK", 0, micros() - t0);
    return;
  }
  if (strcmp(linha, "AUTO_HB:1") == 0) {
    autoHeartbeatInterno = true;
    ultimoSinalValidoMs = agora;
    return;
  }

  if (strcasecmp(linha, "DROP") == 0 || strcasecmp(linha, "FAULT_CMD_ONLY") == 0) {
    autoHeartbeatInterno = false;
    inicioLinkEstavelMs = 0;
    snprintf(cmdAtivo.botao, sizeof(cmdAtivo.botao), "FALHA_CMD");
    enviarTelemetriaJson("EVENTO_FALHA", ultimoSeqAceito, micros() - t0);
    return;
  }
  if (strcasecmp(linha, "FAULT_VIDEO_FREEZE") == 0) {
    videoCongelado = true; idadeVideoInformadaMs = 1850; inicioLinkEstavelMs = 0;
    atualizarMaquinaEstados(agora);
    float sO, yO, hO; calcularSaidaAtiva(agora, sO, yO, hO);
    simularMotoresESensores(0.020f, sO, yO, hO);
    atualizarLedsProtoboard(agora);
    enviarTelemetriaJson("EVENTO_VIDEO_FREEZE", ultimoSeqAceito, micros() - t0);
    return;
  }
  if (strcasecmp(linha, "VIDEO_OK") == 0 || strcasecmp(linha, "LINK_OK") == 0) {
    videoCongelado = false; corteUmbilicalSimulado = false; idadeVideoInformadaMs = 40;
    ultimoSinalValidoMs = agora;
    if (inicioLinkEstavelMs == 0) inicioLinkEstavelMs = agora;
    enviarTelemetriaJson("LINK_OK", ultimoSeqAceito, micros() - t0);
    return;
  }
  if (strcasecmp(linha, "FAULT_UMBILICAL_CUT") == 0) {
    corteUmbilicalSimulado = true; autoHeartbeatInterno = false;
    atualizarMaquinaEstados(agora);
    float sO, yO, hO; calcularSaidaAtiva(agora, sO, yO, hO);
    simularMotoresESensores(0.020f, sO, yO, hO);
    atualizarLedsProtoboard(agora);
    enviarTelemetriaJson("EVENTO_UMBILICAL", ultimoSeqAceito, micros() - t0);
    return;
  }
  if (strcasecmp(linha, "CONFIRM_RESUME") == 0 || strcasecmp(linha, "RETOMAR") == 0) {
    if (!corteUmbilicalSimulado && !videoCongelado && (agora - ultimoSinalValidoMs < TIMEOUT_DEGRADACAO_MS)) {
      autoridadeRevogada = false; recuoConcluido = false; estadoAtual = ESTADO_0_NOMINAL_OCC;
      cmdAtivo = {ultimoSeqAceito, 0.0f, 0.0f, 0.0f, 0.0f, "RETOMADO"};
      float sO, yO, hO; calcularSaidaAtiva(agora, sO, yO, hO);
      simularMotoresESensores(0.020f, sO, yO, hO);
      atualizarLedsProtoboard(agora);
      enviarTelemetriaJson("RETOMADA_OK", ultimoSeqAceito, micros() - t0);
    } else {
      enviarTelemetriaJson("RETOMADA_NEGADA", ultimoSeqAceito, micros() - t0);
    }
    return;
  }
  if (strncmp(linha, "INJECT_OLD_SEQ:", 15) == 0) {
    processarComando(atol(linha + 15), "ANTIGO", 30.0f, 0, 0, 0, rttWanInformadoMs, idadeVideoInformadaMs, t0);
    return;
  }

  // Atalhos rápidos caso queira testar digitando direto no Monitor Serial da Arduino IDE
  long pSeq = ultimoSeqAceito + 1;
  if      (strcasecmp(linha, "CIMA") == 0 || strcasecmp(linha, "W") == 0) processarComando(pSeq, "CIMA", 45, 0, 0, 0, rttWanInformadoMs, idadeVideoInformadaMs, t0);
  else if (strcasecmp(linha, "BAIXO") == 0 || strcasecmp(linha, "S") == 0) processarComando(pSeq, "BAIXO", -35, 0, 0, 0, rttWanInformadoMs, idadeVideoInformadaMs, t0);
  else if (strcasecmp(linha, "ESQ") == 0 || strcasecmp(linha, "A") == 0) processarComando(pSeq, "ESQUERDA", 0, 0, 0, -30, rttWanInformadoMs, idadeVideoInformadaMs, t0);
  else if (strcasecmp(linha, "DIR") == 0 || strcasecmp(linha, "D") == 0) processarComando(pSeq, "DIREITA", 0, 0, 0, 30, rttWanInformadoMs, idadeVideoInformadaMs, t0);
  else if (strcasecmp(linha, "SUBIR") == 0 || strcasecmp(linha, "Q") == 0) processarComando(pSeq, "SUBIR", 0, 0, -35, 0, rttWanInformadoMs, idadeVideoInformadaMs, t0);
  else if (strcasecmp(linha, "DESCER") == 0 || strcasecmp(linha, "E") == 0) processarComando(pSeq, "DESCER", 0, 0, 35, 0, rttWanInformadoMs, idadeVideoInformadaMs, t0);
  else if (strcasecmp(linha, "PARAR") == 0 || strcasecmp(linha, "PING") == 0) processarComando(pSeq, "PARAR", 0, 0, 0, 0, rttWanInformadoMs, idadeVideoInformadaMs, t0);
}

void lerSerialNaoBloqueante() {
  static char rxBuf[200];
  static size_t idx = 0;
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      rxBuf[idx] = '\0';
      if (idx > 0) processarLinha(rxBuf);
      idx = 0;
    } else if (idx < sizeof(rxBuf) - 1) {
      rxBuf[idx++] = c;
    } else {
      idx = 0;
    }
  }
}

// =============================================================================
// 6. SETUP (TESTE VISUAL RÁPIDO DOS 8 LEDS NO BOOT) E LOOP DE 50 HZ
// =============================================================================
unsigned long ultimoCiclo20ms  = 0;
unsigned long ultimoEnvio100ms = 0;

void testarSequenciaBootLeds() {
  const int pinos[] = {
    PIN_LED_A_ESQ, PIN_LED_S_BAIXO, PIN_LED_D_DIR, PIN_LED_W_CIMA,
    PIN_LED_Q_SUBIR, PIN_LED_E_DESCER, PIN_LED_VERDE, PIN_LED_VERMELHO
  };
  for (int i = 0; i < 8; i++) {
    pinMode(pinos[i], OUTPUT);
    digitalWrite(pinos[i], LOW);
  }
  for (int i = 0; i < 8; i++) {
    digitalWrite(pinos[i], HIGH);
    delay(35);
    digitalWrite(pinos[i], LOW);
  }
}

void setup() {
  // Inicia a Serial ANTES do teste de LEDs para não perder comandos na abertura da USB
  Serial.begin(BAUD_SERIAL);
  Serial.setTimeout(10);

  testarSequenciaBootLeds();

  unsigned long agora = millis();
  ultimoSinalValidoMs = agora;
  inicioLinkEstavelMs = agora;
  atualizarLedsProtoboard(agora);
  enviarTelemetriaJson("BOOT_OK", 0, 0);
}

void loop() {
  lerSerialNaoBloqueante();
  // Lê millis() DEPOIS da Serial para nunca ter agora < ultimoSinalValidoMs (underflow)!
  unsigned long agora = millis();

  if (autoHeartbeatInterno && !corteUmbilicalSimulado && (deltaMsSeguro(agora, ultimoSinalValidoMs) >= 100)) {
    ultimoSinalValidoMs = agora;
    if (inicioLinkEstavelMs == 0) inicioLinkEstavelMs = agora;
  }

  if (agora - ultimoCiclo20ms >= CICLO_CONTROLE_MS) {
    float dt_s = (agora - ultimoCiclo20ms) / 1000.0f;
    if (dt_s <= 0.0f || dt_s > 0.2f) dt_s = 0.020f;
    ultimoCiclo20ms = agora;

    atualizarMaquinaEstados(agora);
    float sO = 0, yO = 0, hO = 0;
    calcularSaidaAtiva(agora, sO, yO, hO);
    simularMotoresESensores(dt_s, sO, yO, hO);
    atualizarLedsProtoboard(agora);

    if (agora - ultimoEnvio100ms >= INTERVALO_TELEMETRIA_MS) {
      ultimoEnvio100ms = agora;
      if (Serial.availableForWrite() >= 128) {
        enviarTelemetriaJson("TELEMETRIA", ultimoSeqAceito, 0);
      }
    }
  }
}
